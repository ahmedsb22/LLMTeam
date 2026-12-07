"""FastAPI application.

Design notes that matter in production:

* **Queue + poll** — ``POST /v1/runs`` returns ``202`` with a run id; clients poll
  ``GET /v1/runs/{id}``. A crew run is minutes, not milliseconds.
* **Auth is opt-in but explicit** — when ``LLMTEAM_API_KEYS`` is set, every ``/v1`` route requires
  a bearer token. Unset means local development, and ``/readyz`` reports it.
* **Rate limiting** — a sliding window per token/IP keeps a single client from exhausting the
  model budget.
* **Prometheus metrics** — ``GET /metrics`` renders the in-process registry, no sidecar needed.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from llmteam import __version__
from llmteam.api.schemas import RunRequest
from llmteam.config import Settings, get_settings
from llmteam.env import bootstrap_environment
from llmteam.errors import RunNotFoundError
from llmteam.logging import configure_logging, get_logger
from llmteam.models import ResearchBrief, RunRecord, RunStatus
from llmteam.observability import METRICS
from llmteam.runner import RunManager
from llmteam.tools.registry import TOOL_CLASSES

log = get_logger(__name__)


def _run_to_response(record: RunRecord) -> dict[str, Any]:
    return {
        "run_id": record.run_id,
        "status": record.status,
        "report": record.report.model_dump(mode="json") if record.report else None,
        "error": record.error,
        "guardrail_notes": record.guardrail_notes,
        "metrics": record.metrics.model_dump(mode="json"),
        "artifacts": record.artifacts,
    }


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory (one instance per process)."""
    settings = settings or get_settings()
    bootstrap_environment(settings.base_dir, telemetry=settings.telemetry_enabled)
    configure_logging(settings.log_level, json_logs=settings.log_json)
    settings.ensure_directories()

    manager = RunManager(settings)
    window: dict[str, deque[float]] = defaultdict(deque)
    # Always expose something: an empty scrape looks like a broken exporter.
    METRICS.gauge("llmteam_build_info", 1, version=__version__)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        log.info("api.startup", host=settings.api_host, port=settings.api_port)
        try:
            yield
        finally:
            manager.shutdown(wait=False)
            log.info("api.shutdown")

    app = FastAPI(
        title="LLMTeam API",
        version=__version__,
        description=(
            "Multi-agent research and browser-automation platform built on CrewAI. "
            "Queue a run, poll its status, retrieve a cited report."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        openapi_url="/openapi.json",
    )
    app.state.settings = settings
    app.state.manager = manager

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins or ["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def require_auth(request: Request, authorization: str | None = Header(default=None)) -> str:
        """Validate the bearer token (when configured) and apply the rate limit."""
        identity = request.client.host if request.client else "anonymous"
        if settings.auth_enabled:
            token = ""
            if authorization and authorization.lower().startswith("bearer "):
                token = authorization[7:].strip()
            if token not in settings.api_keys:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="invalid or missing API key",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            identity = token[:8]

        limit = settings.rate_limit_per_minute
        if limit:
            now = time.monotonic()
            bucket = window[identity]
            while bucket and now - bucket[0] > 60:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"rate limit of {limit} requests/minute exceeded",
                )
            bucket.append(now)
        return identity

    # ---- operational endpoints ------------------------------------------
    @app.get("/healthz", tags=["ops"], summary="Liveness probe")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/readyz", tags=["ops"], summary="Readiness probe")
    def readyz() -> dict[str, Any]:
        checks = {
            "model_credentials": bool(settings.llm_api_key),
            "runs_dir_writable": _is_writable(settings.runs),
            "workspace_writable": _is_writable(settings.workspace),
            "auth_enabled": settings.auth_enabled,
        }
        ready = checks["runs_dir_writable"] and checks["workspace_writable"]
        return {"status": "ok" if ready else "degraded", "checks": checks}

    @app.get("/metrics", tags=["ops"], summary="Prometheus metrics")
    def metrics() -> PlainTextResponse:
        return PlainTextResponse(METRICS.render_prometheus(), media_type="text/plain; version=0.0.4")

    # ---- catalogue -------------------------------------------------------
    @app.get("/v1/tools", tags=["catalogue"], summary="List available tools")
    def list_tools(_identity: str = Depends(require_auth)) -> list[dict[str, Any]]:
        from llmteam.tools.registry import build_tool

        catalogue = []
        for name in TOOL_CLASSES:
            try:
                instance = build_tool(name, settings)
                schema = getattr(instance, "args_schema", None)
                fields = list(getattr(schema, "model_fields", {}) or {})
                description = str(getattr(instance, "description", ""))
            except Exception:
                fields, description = [], ""
            catalogue.append({"name": name, "description": description, "args": fields})
        return catalogue

    # ---- runs ------------------------------------------------------------
    @app.post(
        "/v1/runs",
        tags=["runs"],
        status_code=status.HTTP_202_ACCEPTED,
        summary="Queue a research run",
    )
    def create_run(payload: RunRequest, _identity: str = Depends(require_auth)) -> dict[str, Any]:
        try:
            brief = ResearchBrief(
                topic=payload.topic,
                audience=payload.audience,
                language=payload.language,
                depth=payload.depth,
                max_sources=payload.max_sources,
                must_include=payload.must_include,
                urls=payload.urls,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if payload.wait:
            return _run_to_response(manager.submit_and_wait(brief, dry_run=payload.dry_run))
        return _run_to_response(manager.submit(brief, dry_run=payload.dry_run))

    @app.get("/v1/runs", tags=["runs"], summary="List recent runs")
    def list_runs(
        limit: int = Query(default=20, ge=1, le=100),
        run_status: RunStatus | None = Query(default=None, alias="status"),
        _identity: str = Depends(require_auth),
    ) -> list[dict[str, Any]]:
        return [
            {
                "run_id": record.run_id,
                "status": record.status,
                "topic": record.brief.topic,
                "started_at": record.metrics.started_at.isoformat(),
                "duration_ms": record.metrics.duration_ms,
            }
            for record in manager.list(limit=limit, status=run_status)
        ]

    @app.get("/v1/runs/{run_id}", tags=["runs"], summary="Fetch one run")
    def get_run(run_id: str, _identity: str = Depends(require_auth)) -> dict[str, Any]:
        try:
            return _run_to_response(manager.get(run_id))
        except RunNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app


def _is_writable(path: Any) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False
