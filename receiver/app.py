"""Webhook endpoint for TechWolf events.

Answers fast (TechWolf waits 15 seconds), then fetches current state in the
background. Responses follow TechWolf's contract: 2XX for a valid message,
401 when signature checks fail, 400 for a malformed request.
"""
import json
import logging
import queue
import threading

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import events
from .client import NotFound, SkillEngineClient
from .config import Settings
from .signature import SignatureError, SignedHeaders, verify
from .store import Store

log = logging.getLogger("receiver")


def create_app(settings: Settings | None = None, client: SkillEngineClient | None = None,
               run_worker: bool = True) -> FastAPI:
    settings = settings or Settings()
    store = Store(settings.db_path)
    client = client or SkillEngineClient(settings)
    work: "queue.Queue[dict]" = queue.Queue()
    app = FastAPI(title="TechWolf webhook receiver")
    app.state.store, app.state.queue = store, work

    def process(evt: dict) -> None:
        fetch = events.fetch_for(evt["type"], evt.get("data") or {})
        tenant = evt["tenant"]
        if fetch is None:
            store.mark(evt["id"], "skipped")
            return
        ext = (evt.get("data") or {}).get("external_id", "")
        try:
            state = client.get(fetch.path, fetch.params)
            store.upsert(tenant, fetch.entity, ext, evt.get("time", ""), state)
        except NotFound:
            # e.g. a deleted taxonomy skill: record the tombstone
            store.upsert(tenant, fetch.entity, ext, evt.get("time", ""), None, deleted=True)
        except Exception as exc:  # leave it for reconciliation, don't crash the worker
            log.exception("fetch failed for %s", evt["id"])
            store.mark(evt["id"], "failed", str(exc))
            return
        store.mark(evt["id"], "processed")

    app.state.process = process

    def worker() -> None:
        while True:
            evt = work.get()
            process(evt)
            work.task_done()

    if run_worker:
        threading.Thread(target=worker, daemon=True).start()

    @app.post("/webhooks/techwolf")
    async def receive(request: Request):
        body = await request.body()
        h = SignedHeaders(
            signature=request.headers.get("X-Signature-V1", ""),
            timestamp=request.headers.get("X-Signature-Timestamp", ""),
            tenant=request.headers.get("X-Tenant", ""),
            event_id=request.headers.get("X-Event-Id", ""),
        )
        try:
            verify(h, body, settings.public_keys, settings.max_age_seconds)
        except SignatureError as exc:
            log.warning("rejected %s: %s", h.event_id, exc)
            return JSONResponse({"error": str(exc)}, status_code=401)

        try:
            evt = json.loads(body)
            assert isinstance(evt, dict) and evt.get("id") and evt.get("type")
        except Exception:
            return JSONResponse({"error": "invalid CloudEvent"}, status_code=400)
        if evt["id"] != h.event_id:
            return JSONResponse({"error": "event id mismatch"}, status_code=400)

        if evt["type"] == events.HEALTH_CHECK:
            return {"status": "ok"}

        if not store.record_event(evt["id"], h.tenant, evt["type"], evt.get("time", ""), evt.get("data") or {}):
            return {"status": "duplicate"}  # at-least-once delivery: already have it

        work.put({**evt, "tenant": h.tenant})
        return JSONResponse({"status": "accepted"}, status_code=202)

    @app.get("/healthz")
    def healthz():
        return {"status": "ok", "queued": work.qsize()}

    return app

