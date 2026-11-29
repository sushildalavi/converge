from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import Event, EventOutbox


def _post(db: Session, events: list[dict]):
    app.dependency_overrides[get_db] = lambda: db
    published: list[str] = []
    with patch("app.api.events.publish_incoming_many", side_effect=published.extend):
        response = TestClient(app).post("/api/events/batch", json={"events": events})
    return response, published


def _event(key: str) -> dict:
    return {
        "application_name": "batch-tests",
        "workflow_id": f"wf-{key}",
        "event_type": "benchmark.event",
        "service_name": "svc",
        "idempotency_key": key,
    }


def test_batch_creates_each_event_once(db):
    first, second = uuid4().hex, uuid4().hex
    response, published = _post(db, [_event(first), _event(second), _event(first)])
    assert response.status_code == 201
    body = response.json()
    assert (body["accepted"], body["duplicates"]) == (2, 1)
    assert body["events"][0]["id"] == body["events"][2]["id"]
    assert body["events"][0]["id"] != body["events"][1]["id"]
    assert sorted(published) == sorted({e["id"] for e in body["events"]})
    assert db.query(Event).count() == 2
    assert db.query(EventOutbox).count() == 2


def test_resubmitting_a_batch_creates_nothing_new(db):
    events = [_event(uuid4().hex) for _ in range(5)]
    original, _ = _post(db, events)
    again, published = _post(db, events)
    body = again.json()
    assert (body["accepted"], body["duplicates"]) == (0, 5)
    assert [e["id"] for e in body["events"]] == [e["id"] for e in original.json()["events"]]
    # Still waiting to be processed, so published again like a single resubmission.
    assert len(published) == 5
    assert db.query(Event).count() == 5


def test_finished_duplicates_are_not_published_again(db):
    events = [_event(uuid4().hex)]
    _post(db, events)
    db.query(Event).update({"status": "succeeded"})
    db.commit()
    _, published = _post(db, events)
    assert published == []


def test_empty_and_oversized_batches_are_rejected(db):
    assert _post(db, [])[0].status_code == 422
    assert _post(db, [_event(str(i)) for i in range(1001)])[0].status_code in {413, 422}
