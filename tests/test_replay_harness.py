from __future__ import annotations

import asyncio

from scripts import replay_harness


class _Response:
    def __init__(self, status_code: int, body: object):
        self.status_code = status_code
        self._body = body

    def json(self) -> object:
        return self._body


class _AsyncClient:
    requests: list[tuple[str, list[str]]] = []

    def __init__(self, **_kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def post(self, url: str, json: dict):
        self.requests.append((url, sorted(json["event_ids"])))
        return _Response(200, [{"id": event_id, "status": "succeeded"} for event_id in json["event_ids"]])


def test_wait_for_terminal_events_uses_batch_status_endpoint(monkeypatch):
    _AsyncClient.requests = []
    monkeypatch.setattr(replay_harness.httpx, "AsyncClient", _AsyncClient)

    result = asyncio.run(
        replay_harness.wait_for_terminal_events(
            "http://api.test",
            ["event-1", "event-2"],
            {"event-1": 0.0, "event-2": 0.0},
            timeout_seconds=1.0,
            poll_interval_seconds=0,
        )
    )

    assert {event.event_id for event in result} == {"event-1", "event-2"}
    assert {event.status for event in result} == {"succeeded"}
    assert _AsyncClient.requests == [("http://api.test/api/events/status", ["event-1", "event-2"])]
