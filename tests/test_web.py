import pytest
from fastapi.testclient import TestClient

from app.agents.graph import run_triage


@pytest.fixture
def client(fake_llm):
    from app.main import app

    with TestClient(app) as c:
        yield c


def login(c, email):
    r = c.post("/api/login", json={"email": email, "password": "pw"})
    assert r.status_code == 200, r.text
    return r


def test_login_required_and_bad_password(client):
    assert client.get("/api/submissions").status_code == 401
    r = client.post("/api/login", json={"email": "priya.shah@tarnfield.example", "password": "nope"})
    assert r.status_code == 401


@pytest.mark.parametrize("email", [
    "priya.shah@tarnfield.example", "ruth.adeyemi@tarnfield.example",
    "grace.kim@tarnfield.example", "reviewer@tarnfield.example",
])
def test_every_endpoint_answers_for_every_role(client, email):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    login(client, email)
    for path in ["/api/me", "/api/submissions", "/api/dashboard", "/api/compliance", "/api/guide",
                 "/api/submissions/SUB-24102", "/api/submissions/SUB-24101",
                 "/api/submissions/SUB-24101/audit", "/api/submissions/SUB-24101/record",
                 "/api/submissions/SUB-24101/progress"]:
        assert client.get(path).status_code == 200, path
    sub = client.get("/api/submissions/SUB-24101").json()
    assert "Harbor Point" in sub["insured_name"]
    assert sub["risk"]["recommendation"] in ("QUOTE", "DECLINE", "REFER")
    assert client.get("/api/submissions/SUB-99999").status_code == 404


def test_decision_through_the_api_and_json_export(client):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    login(client, "elena.ortiz@tarnfield.example")
    r = client.post("/api/submissions/SUB-24101/decision",
                    json={"decision": "QUOTE", "reason": "In appetite, fully sprinklered, clean losses."})
    assert r.status_code == 200, r.text
    rec = client.get("/api/submissions/SUB-24101/record.json").json()
    assert rec["human_decision"]["decision"] == "QUOTE"
    assert rec["human_decision"]["decided_by"] == "elena.ortiz@tarnfield.example"


def test_business_rule_errors_come_back_as_400(client):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    login(client, "priya.shah@tarnfield.example")
    r = client.post("/api/submissions/SUB-24101/decision", json={"decision": "QUOTE", "reason": "x" * 30})
    assert r.status_code == 400 and r.json()["detail"]


def test_reviewer_can_act_as_persona_and_is_attributed(client):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    login(client, "reviewer@tarnfield.example")
    assert client.post("/api/act-as", json={"email": "tom.reyes@tarnfield.example"}).status_code == 200
    assert client.get("/api/me").json()["acting"]["email"] == "tom.reyes@tarnfield.example"
    client.post("/api/submissions/SUB-24101/decision",
                json={"decision": "DECLINE", "reason": "Reviewer test: declining to check attribution."})
    rec = client.get("/api/submissions/SUB-24101/record.json").json()
    assert rec["human_decision"]["decided_by"] == "reviewer@tarnfield.example as tom.reyes@tarnfield.example"


def test_non_reviewer_cannot_act_as(client):
    login(client, "priya.shah@tarnfield.example")
    assert client.post("/api/act-as", json={"email": "tom.reyes@tarnfield.example"}).status_code == 403


def test_file_download_and_spreadsheet_view(client):
    login(client, "priya.shah@tarnfield.example")
    r = client.get("/files/SUB-24101/harbor_application.pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    r = client.get("/files/SUB-24101/harbor_statement_of_values.xlsx?view=1")
    assert "Port Terminal" in r.text


def test_upload_creates_submission_and_runs_agents(client):
    login(client, "priya.shah@tarnfield.example")
    pdf = open("data/inbox/SUB-24101/files/harbor_application.pdf", "rb").read()
    r = client.post("/api/upload", data={"broker_email": "b@x.example", "subject": "Test", "note": "hello"},
                    files=[("files", ("app.pdf", pdf, "application/pdf"))])
    assert r.status_code == 200 and r.json()["id"] == "SUB-U0001"
    r = client.post("/api/upload", data={}, files=[("files", ("evil.exe", b"MZ", "application/octet-stream"))])
    assert r.status_code == 400


def test_spa_fallback_does_not_swallow_api_404s(client):
    assert client.get("/api/nope").status_code in (401, 404)
    assert client.get("/queue").status_code == 200
