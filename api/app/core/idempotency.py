from __future__ import annotations

import threading
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import insert, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Application, Event, EventOutbox
from app.schemas import EventCreate


_application_id_cache: dict[str, UUID] = {}
_application_id_lock = threading.Lock()


def _get_or_create_application_id(db: Session, name: str) -> UUID:
    cached = _application_id_cache.get(name)
    if cached is not None:
        existing_cached = db.execute(
            select(Application.id).where(Application.id == cached)
        ).scalar_one_or_none()
        if existing_cached is not None:
            return cached
        _application_id_cache.pop(name, None)

    with _application_id_lock:
        cached = _application_id_cache.get(name)
        if cached is not None:
            existing_cached = db.execute(
                select(Application.id).where(Application.id == cached)
            ).scalar_one_or_none()
            if existing_cached is not None:
                return cached
            _application_id_cache.pop(name, None)

        app_id = db.execute(select(Application.id).where(Application.name == name)).scalar_one_or_none()
        if app_id is None:
            app = Application(name=name)
            db.add(app)
            try:
                db.flush()
            except IntegrityError:
                db.rollback()
                app_id = db.execute(select(Application.id).where(Application.name == name)).scalar_one()
            else:
                app_id = app.id

        _application_id_cache[name] = app_id
        return app_id


_COPIED_FIELDS = (
    "workflow_id", "event_type", "service_name", "idempotency_key", "agent_run_id", "step_id",
    "parent_step_id", "tool_name", "model_name", "provider_name", "prompt_hash", "system_prompt_hash",
    "input_tokens", "output_tokens", "retry_reason", "trace_status", "evaluation_status",
    "replay_confidence", "original_output_hash", "replayed_output_hash", "tool_call_args_hash",
    "tool_call_result_hash", "structured_output_valid", "failure_category", "max_attempts",
)


def _event_fields(app_id: UUID, payload: EventCreate) -> dict:
    fields = {name: getattr(payload, name) for name in _COPIED_FIELDS}
    fields.update(application_id=app_id, payload_json=payload.payload, metadata_json=payload.metadata)
    return fields


@dataclass(frozen=True)
class BatchedEvent:
    id: UUID
    duplicate: bool
    publish: bool


def create_events_batch(db: Session, payloads: list[EventCreate]) -> list[BatchedEvent]:
    """Inserts many events and their outbox rows in the caller's transaction.

    Duplicates, whether already stored or repeated inside the batch, are skipped by
    the unique constraint. As with single ingestion, a duplicate that is still
    waiting to be processed is published again.
    """
    # Resolve applications first: creating one may roll the transaction back.
    app_ids = {name: _get_or_create_application_id(db, name) for name in {p.application_name for p in payloads}}
    keys = [(app_ids[p.application_name], p.idempotency_key) for p in payloads]

    rows: dict[tuple[UUID, str], dict] = {}
    for key, payload in zip(keys, payloads):
        rows.setdefault(key, {**_event_fields(key[0], payload), "id": uuid4(), "status": "queued"})

    statement = (
        pg_insert(Event)
        .on_conflict_do_nothing(constraint="uq_events_app_idempotency")
        .returning(Event.id, Event.application_id, Event.idempotency_key)
    )
    created = {(row.application_id, row.idempotency_key): row.id for row in db.execute(statement, list(rows.values()))}

    if created:
        db.execute(
            insert(EventOutbox),
            [
                {
                    "event_id": event_id,
                    "destination": "redis",
                    "stream_name": "events:incoming",
                    "payload_json": {"event_id": str(event_id)},
                }
                for event_id in created.values()
            ],
        )

    existing: dict[tuple[UUID, str], tuple[UUID, str]] = {}
    missing = [key for key in rows if key not in created]
    if missing:
        found = db.execute(
            select(Event.application_id, Event.idempotency_key, Event.id, Event.status).where(
                tuple_(Event.application_id, Event.idempotency_key).in_(missing)
            )
        )
        existing = {(r.application_id, r.idempotency_key): (r.id, r.status) for r in found}

    results: list[BatchedEvent] = []
    seen: set[tuple[UUID, str]] = set()
    for key in keys:
        first = key not in seen
        seen.add(key)
        if key in created:
            results.append(BatchedEvent(created[key], duplicate=not first, publish=first))
        else:
            event_id, status = existing[key]
            results.append(BatchedEvent(event_id, duplicate=True, publish=first and status in {"received", "queued"}))
    return results


def get_or_create_event(db: Session, payload: EventCreate) -> tuple[Event, bool]:
    app_id = _get_or_create_application_id(db, payload.application_name)

    existing = db.execute(
        select(Event).where(
            Event.application_id == app_id,
            Event.idempotency_key == payload.idempotency_key,
        )
    ).scalar_one_or_none()
    if existing:
        return existing, True

    event = Event(**_event_fields(app_id, payload), status="received")
    db.add(event)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.execute(
            select(Event).where(
                Event.application_id == app_id,
                Event.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one()
        return existing, True
    return event, False
