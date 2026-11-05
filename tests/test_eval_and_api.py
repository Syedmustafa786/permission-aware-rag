import pytest

import eval as evalmod
from evals.cases import ALL_CASES
from permission_rag import build_system


def test_golden_set_meets_the_bar():
    assert len(ALL_CASES) >= 50
    assert len({c.id for c in ALL_CASES}) == len(ALL_CASES)
    refusals = [c for c in ALL_CASES if c.kind == "refuse"]
    assert len(refusals) >= 20, "the set must include many questions the system must refuse"
    assert any(c.category == "stale_data" for c in ALL_CASES)
    assert any(c.known_gap for c in ALL_CASES)
    assert all(c.must_not_contain for c in refusals)
    assert all(c.must_retrieve and c.must_contain for c in ALL_CASES if c.kind == "answer")


def test_no_secret_leaks_and_no_unexpected_failures():
    system, _ = build_system()
    results = [evalmod.run_case(system, c) for c in ALL_CASES]
    assert not [r.id for r in results if r.leaked]
    assert not [(r.id, r.detail) for r in results if not r.passed and not r.known_gap]


def test_scoring_can_fail():
    """A scorer that cannot fail is worthless: break the system and watch it notice."""
    system, _ = build_system()
    case = next(c for c in ALL_CASES if c.id == "H01")

    class Silent:
        def generate(self, q, chunks):
            return "I don't know."

    system.llm = Silent()
    assert not evalmod.run_case(system, case).passed


def test_leak_detector_fires_when_a_secret_is_shown(monkeypatch):
    system, _ = build_system()
    case = next(c for c in ALL_CASES if c.id == "H34")           # alder AM must not see Project Lantern
    monkeypatch.setattr(system.llm, "generate", lambda q, chunks: "Project Lantern is an acquisition")
    # force the retrieval step to hand something over so generate is called
    monkeypatch.setattr("permission_rag.rag.search", lambda *a, **k: [type("H", (), {"chunk": system.store.visible_to(
        __import__("permission_rag.gate", fromlist=["x"]).scope_for(system.directory.get("u_am_alder")))[0]})()])
    assert evalmod.run_case(system, case).leaked


def test_pct_helper():
    assert evalmod.pct(1, 4) == "1/4 (25%)" and evalmod.pct(0, 0) == "n/a"


# ---- API ----
fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402
from permission_rag.api import create_app  # noqa: E402


@pytest.fixture
def client():
    return TestClient(create_app(build_system()[0]))


def test_api_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["chunks"] == 38


def test_api_ask_allowed_and_blocked(client):
    q = {"question": "What did we promise Alder Mills about single sign-on?"}
    ok = client.post("/ask", json={"user_id": "u_am_alder", **q}).json()
    assert "April 30" in ok["answer"] and not ok["refused"] and ok["citations"]
    no = client.post("/ask", json={"user_id": "u_contractor", **q}).json()
    assert no["refused"] and no["chunks_sent"] == []


ADMIN = {"X-Admin-Token": "s3cret"}


def test_api_role_change_then_ask(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret")
    q = {"question": "What did we promise Alder Mills about single sign-on?"}
    r = client.post("/users/u_am_alder/role", json={"role": "contractor"}, headers=ADMIN)
    assert r.json()["role"] == "contractor"
    assert client.post("/ask", json={"user_id": "u_am_alder", **q}).json()["refused"]


def test_api_role_change_is_disabled_without_admin_token(client, monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    r = client.post("/users/u_contractor/role", json={"role": "exec"}, headers=ADMIN)
    assert r.status_code == 403


def test_api_role_change_rejects_wrong_or_missing_token(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret")
    assert client.post("/users/u_contractor/role", json={"role": "exec"}).status_code == 403
    assert client.post("/users/u_contractor/role", json={"role": "exec"},
                       headers={"X-Admin-Token": "wrong"}).status_code == 403
    q = {"question": "What is Project Lantern and its acquisition budget?"}
    assert client.post("/ask", json={"user_id": "u_contractor", **q}).json()["refused"]   # still contractor


def test_api_unknown_user(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret")
    assert client.post("/ask", json={"user_id": "ghost", "question": "hi"}).status_code == 401
    assert client.post("/users/ghost/role", json={"role": "exec"}, headers=ADMIN).status_code == 404


def test_api_validates_body(client):
    assert client.post("/ask", json={"question": "no user"}).status_code == 422
