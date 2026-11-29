# Converge

Converge ingests workflow events over HTTP, processes them through Redis Streams with Go workers, retries and
dead-letters failures, and reports whether the system has drained ("converged"). It also stores trace and evaluation
records for AI agent runs and ships a React console for inspecting all of this.

Worker processing is simulated. Each event sleeps for a short time and some event types fail at fixed pseudo-random
rates, so the retry, dead-letter and recovery paths can be exercised without real downstream services.

## How it works

```mermaid
flowchart LR
  client[Client] --> api[FastAPI control plane]
  api --> pg[(PostgreSQL)]
  api -->|XADD| incoming[Redis stream: events:incoming]
  incoming --> workers[Go workers]
  workers --> pg
  workers -->|delayed retry| zset[Redis sorted set]
  zset -->|due| retry[Redis stream: events:retry]
  retry --> workers
  console[React console] --> api
```

1. `POST /api/events` deduplicates on `(application_name, idempotency_key)` and writes the event and an outbox row in
   one transaction.
2. After the commit, the API publishes the event ID to `events:incoming`. If publishing fails the request still
   succeeds; the event can be republished by submitting it again or by calling `POST /api/events/outbox/recover`.
3. A worker locks the row (`SELECT ... FOR UPDATE`), marks it `processing`, runs the simulated work, writes the
   attempt and new status in a transaction, and only then acknowledges the stream message.
4. A failed attempt is retried after 0, 10 and 30 seconds. When `max_attempts` (default 4) is reached the event is
   written to `dead_letters`.
5. Every five seconds workers reclaim idle pending messages with `XAUTOCLAIM`. A message whose event is still marked
   `processing` stays pending until that claim is 60 seconds old, then another worker takes it over.
6. `POST /api/deadletters/{id}/replay` requeues a dead-lettered event. The attempt count is kept.
7. `GET /api/convergence` reports `converged` when there are no pending stream entries, no events that are received,
   queued, processing or retrying, no worker pointing at a missing event, and no event with two successful attempts.
   Dead letters do not block convergence.

## Running locally

Requires Docker with Compose.

```bash
docker compose up --build -d
```

This starts PostgreSQL, Redis, the API (which applies database migrations on start) and two workers.

| Service | Address |
| --- | --- |
| API | http://127.0.0.1:8101 |
| API docs | http://127.0.0.1:8101/docs |
| PostgreSQL | 127.0.0.1:15432 |
| Redis | 127.0.0.1:16379 |

The console is not part of the base Compose file. Run it with Node 20:

## Product tour

- `/` public landing page
- `/app` recovery console
- `/app/workers` worker health and heartbeats
- `/app/streams` Redis backlog, pending entries, and retry state
- `/app/replay` replay and DLQ recovery
- `/app/convergence` convergence verification
- `/app/chaos` benchmark and chaos evidence

## 100,000-event chaos replay

Run on 28 November 2026 on one Apple M3 (Docker with 8 CPUs). Each run ingests 100,000 events in batches of 500, kills
one of four workers after 6 seconds, restarts it 5 seconds later, and reads the results from PostgreSQL. Worker
processing is simulated with an 8 to 31 ms sleep, so these figures measure the queueing and database path, not real work.

| Run | Succeeded | Processed twice | Ingest | First 99% | Total time | Whole run |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 100,000 | 0 | 11,007/s | 6,357/s | 25.3 s | 3,958/s |
| 2 | 100,000 | 0 | 8,988/s | 4,276/s | 25.5 s | 3,928/s |
| 3 | 100,000 | 0 | 8,856/s | 4,710/s | 25.4 s | 3,934/s |

"Whole run" includes the wait for events the killed worker was holding. They are retaken only after the claim times out,
set to 15 seconds in these runs. With the 60 second default the same test finished all 100,000 events in
70.4 seconds (1,421/s overall,
5,208/s for the first 99%). Keep the timeout well above the longest time one
event can take, or events are processed twice. Results are in `benchmarks/chaos_100k_*.json`; the default-timeout file
predates the `worker_settings` field.

To repeat:

```bash
export WORKER_REPLICAS=4 WORKER_CONCURRENCY=64 WORKER_DB_MAX_CONNS=24 WORKER_XREADGROUP_COUNT=100 \
  WORKER_LOG_SUCCESS=false UVICORN_WORKERS=4 DB_POOL_SIZE=15 DB_MAX_OVERFLOW=5 PROCESSING_STALE_SECONDS=15 \
  RATE_LIMIT_WRITE_PER_MIN=100000000 RATE_LIMIT_READ_PER_MIN=100000000
docker compose up -d --build
pip install httpx
python scripts/throughput_replay.py --events 100000 --kill-after 6 --restart-after 5
```

## Measured evidence

The UI only shows checked-in metrics from real artifacts:

- `benchmarks/benchmark_replay_20260702T213817Z.json` - 1000 events, converged, 0 DLQ, 4.81s recovery time, 208.02 end-to-end events/sec
- `benchmarks/chaos_replay_20260701T230628Z.json` - 100 events, converged, 0 DLQ, 5.29s recovery time, 18.9 end-to-end events/sec

## Correctness Model

- Events are deduplicated with application-scoped idempotency keys.
- Go workers claim PostgreSQL rows before processing Redis stream entries.
- Database writes happen before Redis acknowledgements.
- Pending-entry recovery reclaims stalled messages after worker interruption.
- Retry handling moves poison messages to the DLQ after the configured limit.
- `/api/convergence` reports whether the live stack has drained cleanly.

## Design notes

- The recovery model is at-least-once with idempotent convergence, not exactly-once.
- The worker claims rows in PostgreSQL before acking Redis stream entries.
- The janitor reclaims stale pending entries and pending-entry recovery is built in.
- The repo includes benchmark, chaos, and diagnostic tooling for failure scenarios.
- `GET /health/backend` reports backend-specific status, and `GET /health/backend/stats` exposes stream and replay counters.
- Redis 7.4 emits a `maintnotifications` handshake warning in the worker logs; it is noisy but harmless when `/health` and `/health/ready` are healthy.

## Optional ForgeLog Backend

Converge also ships an experimental WAL-backed storage service called ForgeLog.

- Redis Streams remains the default backend.
- Set `EVENT_BACKEND=forgelog` and `FORGELOG_URL` to route API ingestion to ForgeLog.
- ForgeLog currently provides append/read/health/stats over a durable local log.
- Raft replication is not enabled in the default implementation.
- ForgeLog is not a production-ready database and does not claim exactly-once delivery.
- The Redis Streams worker path remains available and unchanged by default.

Local ForgeLog mode:

```bash
cd frontend
npm ci
npm run dev      # http://localhost:5171, proxies /api to port 8101
```

Generate some traffic, then check the result:

```bash
curl -X POST "http://127.0.0.1:8101/api/demo/generate-workload?count=10"
curl http://127.0.0.1:8101/api/convergence
```

The API limits each client to 60 write requests per minute. Each demo workflow sends five events through the API, so
raise the limit for larger runs:

```bash
RATE_LIMIT_WRITE_PER_MIN=10000 docker compose up -d
```

`make down` runs `docker compose down -v`, which also deletes the database and Redis volumes.

## Console

| Route | Content |
| --- | --- |
| `/` | Overview page |
| `/app` | Metrics, convergence state, recovery postmortem, recent workflows |
| `/app/workers` | Worker heartbeats |
| `/app/streams` | Stream depth, pending entries, retry queue |
| `/app/replay` | Dead letters and replay |
| `/app/convergence` | Convergence report |
| `/app/workflows/:wfId` | Per-workflow event and attempt timeline |
| `/app/ai-runs` | Agent runs, with step and comparison views per run |
| `/app/ai-evals` | Evaluation results |
| `/app/architecture` | Component summary |

## API

The full schema is at `/docs` (disabled when `ENVIRONMENT=production`).

| Area | Endpoints |
| --- | --- |
| Events | `POST /api/events`, `POST /api/events/batch` (up to 1,000), `GET /api/events/recent`, `GET /api/events/{id}`, `POST /api/events/outbox/recover` |
| Workflows | `GET /api/workflows`, `GET /api/workflows/{id}`, `GET /api/workflows/{id}/timeline` |
| Recovery | `GET /api/convergence`, `GET /api/deadletters`, `POST /api/deadletters/{id}/replay` |
| Operations | `GET /api/metrics`, `GET /api/workers`, `GET /api/insights/{services,errors,latency-histogram,event-types,throughput}` |
| Analysis | `GET /api/ai/{anomalies,retry-recommendations}`, `GET /api/ai/root-cause/{workflow_id}`, `POST /api/ai/recovery-postmortem`, `POST /api/incidents/{workflow_id}/summarize` |
| Agent traces | `GET /api/ai/agent-runs`, `GET /api/ai/agent-runs/{id}`, `GET /api/ai/evals`, `GET /api/ai/traces/compare/{id}`, `GET /api/ai/providers/status` |
| Demo data | `POST /api/demo/generate-workload`, `POST /api/demo/generate-ai-workload` |
| Health | `GET /health`, `/health/live`, `/health/ready`, `/health/backend`, `/health/backend/stats` |

## Configuration

`api/.env.example` lists the API settings; the API reads `api/.env` when run outside Docker. The Compose file passes
only the database and Redis URLs, rate limits, process, pool and stream settings to the API container, so add other variables to
`docker-compose.yml` or an override file.

| Variable | Used by | Default | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | API, workers | local Compose database | PostgreSQL connection |
| `REDIS_URL` / `REDIS_ADDR` | API / workers | local Compose Redis | Redis connection |
| `ENVIRONMENT` | API | `development` | `production` enforces API keys and disables `/docs` |
| `API_KEYS` | API | empty | Comma-separated keys checked on `X-API-Key` in production |
| `CORS_ORIGINS` | API | `http://localhost:5171` | Allowed browser origins |
| `RATE_LIMIT_WRITE_PER_MIN`, `RATE_LIMIT_READ_PER_MIN` | API | 60, 600 | Per-client limits |
| `WORKER_NAME` | workers | derived from hostname | Consumer name |
| `WORKER_HEARTBEAT_INTERVAL`, `WORKER_XREADGROUP_COUNT`, `WORKER_XREADGROUP_BLOCK_MS` | workers | 5, 50 in Compose, 5000 | Worker tuning |
| `WORKER_REPLICAS`, `WORKER_CONCURRENCY`, `WORKER_DB_MAX_CONNS` | Compose, workers | 2, 16, 8 | Parallelism and connections per worker |
| `PROCESSING_STALE_SECONDS` | workers | 60 | Age after which another worker may retake a claimed event |
| `WORKER_LOG_SUCCESS` | workers | true | Set `false` to skip the line logged for each success |
| `STREAM_MAXLEN` | API, workers | 1000000 | Stream cap. Trimming drops entries even if unprocessed |
| `UVICORN_WORKERS`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | API | 1, 20, 10 in Compose | API processes and connections per process |
| `VITE_API_BASE_URL` | console build | empty | API origin when the console is hosted separately |

`frontend/vercel.json` rewrites client routes to `index.html` for static hosting.

## AI features

All of these are optional and work without API keys.

- Agent runs, steps, evaluations and trace comparisons are currently created only by the demo seeding endpoint.
  There is no ingestion path that builds an agent run from submitted events. Some seeded events are left in
  `retrying` with nothing queued for them, so convergence stays `recovering` after seeding.
- Evaluators are deterministic: exact match, a required-field and type check, and a fake judge whose score is derived
  from a hash of its input.
- With `OPENAI_API_KEY` or `GEMINI_API_KEY` set, the judge calls that provider but does not parse the reply: it
  records a fixed `pass` with score 0.9. Treat external judge results as a connectivity stub, not an evaluation.
- Incident summaries and root-cause text are templates unless `ANTHROPIC_API_KEY` is set, in which case Claude is
  called.
- The recovery postmortem is a LangGraph pipeline that classifies recovery from convergence, workflow and artifact
  evidence. It is rule-based by default (`AI_PROVIDER=disabled`); `AI_PROVIDER=ollama` drafts the text with a local
  model and falls back to the rules on failure.

## Event backend (experimental)

`event_backend/` is a small Go service with an append-only write-ahead log and `/append`, `/read`, `/commit`,
`/health` and `/stats` endpoints.

```bash
docker compose -f docker-compose.yml -f docker-compose.event-backend.yml up --build -d
```

In this mode the API appends events to the log instead of Redis. No worker consumes the log yet, so events stay
`queued`.

## Tests

The API tests need the Compose database and Redis running:

```bash
docker compose up -d postgres redis
cd api
pip install -r requirements.txt          # Python 3.11
pytest app/tests --ignore=app/tests/test_smoke_e2e.py
cd ..
pytest tests
```

`api/app/tests/test_smoke_e2e.py` runs against the full stack.

```bash
cd worker && go test ./...
cd event_backend && go test ./...
cd frontend && npm run typecheck && npm run build
```

## Scripts

| Script | Purpose |
| --- | --- |
| `scripts/smoke.sh` | Recreates the stack (deletes volumes), generates traffic, replays a dead letter, runs tests |
| `scripts/load_test.py` | Ingestion and end-to-end latency against a running stack |
| `scripts/throughput_replay.py` | Batch replay of many events, optionally killing a worker |
| `scripts/benchmark_replay.py`, `scripts/chaos_replay.py` | Replay and worker-interruption runs |
| `scripts/benchmark_event_backend.py` | Append and read timing for the event backend |
| `scripts/generate_postmortem.py`, `scripts/evaluate_postmortem.py` | Postmortem generation and fixed-case evaluation |
| `scripts/backupDb.sh`, `scripts/restoreDb.sh`, `scripts/checkState.sh` | Database dump and restore, queue and status inspection |

Script output is JSON. Recorded runs are in `benchmarks/`.

## Limitations

- The outbox is not drained automatically, and a successful direct publish does not mark its row, so the recovery
  endpoint republishes rows that were already delivered. Workers skip events that have finished.
- A worker that stops after committing a retry but before scheduling it in Redis leaves the event in `retrying`.
- `stream_backlog` counts stream length, including entries that have been acknowledged.
- API keys are enforced only in production, and only on event ingestion, outbox recovery, dead-letter replay and the
  demo endpoints. The incident summary and postmortem endpoints are unauthenticated, and the postmortem endpoint
  reads any `artifact_paths` the caller supplies from the server's filesystem. Do not expose the API publicly.
- Rate limiting trusts `X-Forwarded-For` and allows requests if Redis is unavailable.
- `docker-compose.prod.yml` is incomplete: it starts two API replicas on one fixed host port, does not pass API keys,
  and its console image does not proxy `/api`.
- `api/app/workers/` still contains an earlier Python worker that Compose does not run.
- `alembic check` reports index differences between the models and the migrations.
