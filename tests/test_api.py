"""API tests using the in-process TestClient (no network, no provider)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from llmteam.api.app import create_app
from llmteam.config import Settings


def _client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))


def test_healthz(settings: Settings) -> None:
    response = _client(settings).get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readyz_reports_checks(settings: Settings) -> None:
    body = _client(settings).get("/readyz").json()
    assert body["checks"]["runs_dir_writable"] is True
    assert body["checks"]["model_credentials"] is True


def test_metrics_are_prometheus_formatted(settings: Settings) -> None:
    response = _client(settings).get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]


def test_tools_catalogue(settings: Settings) -> None:
    body = _client(settings).get("/v1/tools").json()
    names = {item["name"] for item in body}
    assert {"web_search", "browse_page", "run_browser_plan", "search_knowledge"} <= names


def test_openapi_schema_is_valid(settings: Settings) -> None:
    schema = _client(settings).get("/openapi.json").json()
    assert schema["info"]["title"] == "LLMTeam API"
    assert "/v1/runs" in schema["paths"]


def test_create_run_rejects_short_topic(settings: Settings) -> None:
    response = _client(settings).post("/v1/runs", json={"topic": "ab"})
    assert response.status_code == 422


def test_create_run_dry_run_returns_record(settings: Settings) -> None:
    response = _client(settings).post(
        "/v1/runs",
        json={"topic": "Agent observability patterns", "wait": True, "dry_run": True},
    )
    assert response.status_code == 202
    body = response.json()
    assert body["run_id"]
    assert body["status"] == "queued"


def test_run_can_be_fetched_after_creation(settings: Settings) -> None:
    client = _client(settings)
    created = client.post(
        "/v1/runs", json={"topic": "Agent observability patterns", "wait": True, "dry_run": True}
    ).json()
    fetched = client.get(f"/v1/runs/{created['run_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["run_id"] == created["run_id"]


def test_unknown_run_returns_404(settings: Settings) -> None:
    assert _client(settings).get("/v1/runs/does-not-exist").status_code == 404


def test_runs_are_listed(settings: Settings) -> None:
    client = _client(settings)
    client.post("/v1/runs", json={"topic": "Agent observability", "wait": True, "dry_run": True})
    listed = client.get("/v1/runs").json()
    assert isinstance(listed, list)
    assert listed and listed[0]["topic"] == "Agent observability"


def test_auth_is_enforced_when_configured(settings: Settings) -> None:
    secured = settings.model_copy(update={"api_keys": ["s3cret-token"]})
    client = _client(secured)
    assert client.get("/v1/runs").status_code == 401
    ok = client.get("/v1/runs", headers={"Authorization": "Bearer s3cret-token"})
    assert ok.status_code == 200
    bad = client.get("/v1/runs", headers={"Authorization": "Bearer wrong"})
    assert bad.status_code == 401


def test_rate_limit_returns_429(settings: Settings) -> None:
    limited = settings.model_copy(update={"rate_limit_per_minute": 1})
    client = _client(limited)
    payload = {"topic": "Agent observability", "wait": True, "dry_run": True}
    assert client.post("/v1/runs", json=payload).status_code == 202
    assert client.post("/v1/runs", json=payload).status_code == 429
