"""The HTTP server: endpoints, errors, auth and the committed OpenAPI schema."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from contextcue import Engine
from contextcue.server import create_app
from contextcue.store.base import GraphStore
from helpers import ctx

SAD_HELP = ctx("user_requests_help", user_emotion="sadness")
OPENAPI = Path(__file__).resolve().parents[1] / "openapi.json"


@pytest.fixture
def client(store: GraphStore) -> Iterator[TestClient]:
    with TestClient(create_app(store, api_token="")) as c:
        yield c


def test_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_decide_matches_the_library_byte_for_byte(client: TestClient, store: GraphStore) -> None:
    r = client.post("/v1/decide", json=SAD_HELP)
    assert r.status_code == 200
    body = r.json()
    assert body["chosen"]["id"] == "guide_step_by_step"
    lib = json.loads(Engine(store).decide(SAD_HELP).to_json())
    assert body == lib


def test_explain_and_what_if(client: TestClient) -> None:
    r = client.post("/v1/explain", json={"context": SAD_HELP, "strategy_id": "offer_comforting_gesture"})
    assert r.status_code == 200 and r.json()["status"] == "excluded"
    base = ctx("user_expresses_boredom", user_emotion="boredom", robot_states=["low_battery"])
    r = client.post("/v1/what-if", json={"context": base, "changes": {"robot_states": ["available"]}})
    assert r.status_code == 200 and r.json()["diff"]["chosen_after"] == "suggest_walk"


def test_enrichment_endpoints(client: TestClient) -> None:
    exp = {
        "robot_id": "aria",
        "event_type": "user_requests_help",
        "strategy_id": "offer_help",
        "outcome": "accepted",
        "emotional_load": "positive",
        "description": "Fetched the glasses.",
    }
    first = client.post("/v1/experiences", json=exp)
    assert first.status_code == 201 and first.json()["created"] is True
    again = client.post("/v1/experiences", json=exp)
    assert again.status_code == 200 and again.json()["created"] is False

    r = client.put("/v1/robots/aria/state", json={"states": ["low_battery"]})
    assert r.status_code == 200 and r.json() == {
        "robot_id": "aria",
        "previous": ["available"],
        "states": ["low_battery"],
    }
    assert client.get("/v1/robots/aria").json()["states"] == ["low_battery"]


def test_errors(client: TestClient) -> None:
    r = client.post("/v1/decide", json={**SAD_HELP, "user_emotion": "melancholy"})
    assert r.status_code == 404 and r.json()["label"] == "Emotion" and r.json()["id"] == "melancholy"
    assert client.post("/v1/decide", json={**SAD_HELP, "declined_activities": ["skydiving"]}).status_code == 422
    assert client.get("/v1/robots/nobody").status_code == 404
    assert client.put("/v1/robots/aria/state", json={"states": ["flying"]}).status_code == 404


def test_schema_endpoint(client: TestClient) -> None:
    assert "Robot" in client.get("/v1/schema").json()["classes"]


def test_bearer_token(store: GraphStore) -> None:
    with TestClient(create_app(store, api_token="s3cret-for-test")) as c:
        assert c.get("/health").status_code == 200
        assert c.post("/v1/decide", json=SAD_HELP).status_code == 401
        bad = {"Authorization": "Bearer nope"}
        assert c.post("/v1/decide", json=SAD_HELP, headers=bad).status_code == 401
        good = {"Authorization": "Bearer s3cret-for-test"}
        assert c.post("/v1/decide", json=SAD_HELP, headers=good).status_code == 200


def test_committed_openapi_schema_is_current(store: GraphStore) -> None:
    current = create_app(store, api_token="").openapi()
    committed = json.loads(OPENAPI.read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(current)), "run: python scripts/export_openapi.py"
