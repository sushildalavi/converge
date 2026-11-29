"""Large replay with batch ingestion, optionally killing a worker partway through.

Results are read from PostgreSQL, so measuring does not load the API. Throughput is
accepted events divided by the time from the first event being stored to the last one
reaching a final state.

    WORKER_REPLICAS=6 UVICORN_WORKERS=4 docker compose up -d --build
    python scripts/throughput_replay.py --events 100000 --kill-after 25
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
FINAL = "('succeeded', 'dead_lettered', 'failed', 'cancelled')"


def compose(*args: str) -> str:
    result = subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, text=True, capture_output=True)
    return result.stdout.strip()


def sql(query: str) -> list[str]:
    out = compose("exec", "-T", "postgres", "psql", "-U", "converge_cp", "-d", "converge", "-tAF", "|", "-c", query)
    return out.split("|")


def pending_entries() -> int:
    total = 0
    for stream in ("events:incoming", "events:retry"):
        out = compose("exec", "-T", "redis", "redis-cli", "XPENDING", stream, "converge-workers")
        total += int(out.splitlines()[0] or 0)
    return total


async def ingest(base_url: str, run: str, total: int, batch: int, concurrency: int) -> float:
    gate = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(base_url=base_url, timeout=60) as client:
        async def send(start: int) -> None:
            events = [
                {
                    "application_name": run,
                    "workflow_id": f"{run}-{i // 10}",
                    "event_type": "benchmark.event",
                    "service_name": f"service-{i % 4}",
                    "idempotency_key": f"{run}-{i}",
                    "payload": {"sequence": i},
                }
                for i in range(start, min(start + batch, total))
            ]
            async with gate:
                for attempt in range(5):
                    try:
                        response = await client.post("/api/events/batch", json={"events": events})
                        response.raise_for_status()
                        return
                    except httpx.HTTPError:
                        if attempt == 4:
                            raise
                        await asyncio.sleep(0.5 * (attempt + 1))

        began = time.monotonic()
        await asyncio.gather(*(send(start) for start in range(0, total, batch)))
        return time.monotonic() - began


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=100_000)
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--kill-after", type=float, default=0, help="seconds before killing one worker (0: no kill)")
    parser.add_argument("--restart-after", type=float, default=5, help="seconds the killed worker stays down")
    parser.add_argument("--base-url", default="http://127.0.0.1:8101")
    parser.add_argument("--timeout", type=float, default=1200)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    run = f"replay-{uuid4().hex[:8]}"
    app = f"(select id from applications where name = '{run}')"
    workers = compose("ps", "-q", "go-worker").split()
    chaos: dict[str, object] = {"killed_worker": None}

    async def kill_one() -> None:
        await asyncio.sleep(args.kill_after)
        victim = workers[0]
        done_before = sql(f"select count(*) from events where application_id = {app} and status in {FINAL}")[0]
        await asyncio.to_thread(subprocess.run, ["docker", "kill", victim], check=True, capture_output=True)
        chaos.update(killed_worker=victim[:12], killed_after_seconds=args.kill_after,
                     events_final_at_kill=int(done_before))
        await asyncio.sleep(args.restart_after)
        await asyncio.to_thread(subprocess.run, ["docker", "start", victim], check=True, capture_output=True)
        chaos["restarted_after_seconds"] = args.restart_after

    started = time.monotonic()
    killer = asyncio.create_task(kill_one()) if args.kill_after > 0 else None
    ingest_seconds = await ingest(args.base_url, run, args.events, args.batch_size, args.concurrency)
    print(f"ingested {args.events} events in {ingest_seconds:.1f}s", file=sys.stderr, flush=True)

    last_report = 0.0
    while True:
        stored, final = map(int, sql(
            f"select count(*), count(*) filter (where status in {FINAL}) from events where application_id = {app}"))
        if final >= args.events:
            break
        elapsed = time.monotonic() - started
        if elapsed > args.timeout:
            print(f"timed out with {final}/{args.events} final", file=sys.stderr)
            break
        if elapsed - last_report > 15:
            last_report = elapsed
            print(f"  {elapsed:5.0f}s  {final}/{stored} final", file=sys.stderr, flush=True)
        await asyncio.sleep(1)
    if killer:
        await killer
    await asyncio.sleep(2)

    stored, succeeded, dead, unfinished, seconds, p50, p95, p99 = sql(f"""
        select count(*),
               count(*) filter (where status = 'succeeded'),
               count(*) filter (where status = 'dead_lettered'),
               count(*) filter (where status not in {FINAL}),
               extract(epoch from max(updated_at) - min(created_at)),
               percentile_cont(0.50) within group (order by extract(epoch from updated_at - created_at)),
               percentile_cont(0.95) within group (order by extract(epoch from updated_at - created_at)),
               percentile_cont(0.99) within group (order by extract(epoch from updated_at - created_at))
        from events where application_id = {app}""")
    duplicated = sql(f"""
        select count(*) from (
          select a.event_id from event_attempts a join events e on e.id = a.event_id
          where e.application_id = {app} and a.status = 'succeeded'
          group by a.event_id having count(*) > 1) d""")[0]
    final_count = int(succeeded) + int(dead)
    # The events a killed worker was holding finish only after its claim goes stale,
    # so report the bulk of the run separately from that recovery tail.
    seconds_99 = float(sql(f"""
        select percentile_disc(0.99) within group (order by extract(epoch from updated_at - first.at))
        from events, (select min(created_at) as at from events where application_id = {app}) first
        where application_id = {app} and status in {FINAL}""")[0])
    reclaimed = sum(
        int(line.split("reclaimed ")[1].split()[0])
        for line in compose("logs", "--since", f"{int(time.monotonic() - started) + 5}s", "go-worker").splitlines()
        if "reclaimed " in line
    )

    report = {
        "run": run,
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": f"{platform.system()} {platform.machine()}",
        "events_requested": args.events,
        "events_stored": int(stored),
        "succeeded": int(succeeded),
        "dead_lettered": int(dead),
        "unfinished": int(unfinished),
        "events_with_more_than_one_success": int(duplicated),
        "pending_stream_entries": pending_entries(),
        "worker_replicas": len(workers),
        "worker_settings": {name: compose("exec", "-T", "go-worker", "printenv", name)
                            for name in ("WORKER_CONCURRENCY", "WORKER_DB_MAX_CONNS", "PROCESSING_STALE_SECONDS")},
        "batch_size": args.batch_size,
        "ingest_concurrency": args.concurrency,
        "ingest_seconds": round(ingest_seconds, 2),
        "ingest_events_per_second": round(args.events / ingest_seconds, 1),
        "total_seconds": round(float(seconds), 2),
        "end_to_end_events_per_second": round(final_count / float(seconds), 1),
        "seconds_to_99_percent": round(seconds_99, 2),
        "events_per_second_to_99_percent": round(0.99 * final_count / seconds_99, 1),
        "stream_messages_reclaimed": reclaimed,
        "latency_seconds": {"p50": round(float(p50), 2), "p95": round(float(p95), 2), "p99": round(float(p99), 2)},
        "chaos": chaos,
        "processing": "simulated (8 to 31 ms sleep per event)",
    }
    text = json.dumps(report, indent=2) + "\n"
    print(text)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
