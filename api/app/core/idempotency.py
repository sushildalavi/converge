from __future__ import annotations

import threading
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Application, Event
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

    event = Event(
        application_id=app_id,
        workflow_id=payload.workflow_id,
        event_type=payload.event_type,
        service_name=payload.service_name,
        idempotency_key=payload.idempotency_key,
        status="received",
        payload_json=payload.payload,
        metadata_json=payload.metadata,
        agent_run_id=payload.agent_run_id,
        step_id=payload.step_id,
        parent_step_id=payload.parent_step_id,
        tool_name=payload.tool_name,
        model_name=payload.model_name,
        provider_name=payload.provider_name,
        prompt_hash=payload.prompt_hash,
        system_prompt_hash=payload.system_prompt_hash,
        input_tokens=payload.input_tokens,
        output_tokens=payload.output_tokens,
        retry_reason=payload.retry_reason,
        trace_status=payload.trace_status,
        evaluation_status=payload.evaluation_status,
        replay_confidence=payload.replay_confidence,
        original_output_hash=payload.original_output_hash,
        replayed_output_hash=payload.replayed_output_hash,
        tool_call_args_hash=payload.tool_call_args_hash,
        tool_call_result_hash=payload.tool_call_result_hash,
        structured_output_valid=payload.structured_output_valid,
        failure_category=payload.failure_category,
        max_attempts=payload.max_attempts,
    )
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
