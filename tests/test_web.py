import pytest
from fastapi.testclient import TestClient

from app.agents.graph import run_triage


@pytest.fixture
def client(fake_llm):
    from app.main import app

    with TestClient(app) as c:
        yield c


def login(c, email):
    r = c.post("/login", data={"email": email, "password": "pw"}, follow_redirects=False)
    assert r.status_code == 303, r.text
    return r


def test_login_required_and_bad_password(client):
    r = client.get("/queue", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    r = client.post("/login", data={"email": "priya.shah@tarnfield.example", "password": "nope"}, follow_redirects=False)
    assert "err=" in r.headers["location"]


@pytest.mark.parametrize("email,home", [
    ("priya.shah@tarnfield.example", "/queue"), ("ruth.adeyemi@tarnfield.example", "/dashboard"),
    ("grace.kim@tarnfield.example", "/compliance"), ("reviewer@tarnfield.example", "/queue"),
])
def test_every_page_renders_for_every_role(client, email, home):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    r = login(client, email)
    assert r.headers["location"] == home
    for path in ["/queue", "/queue?tab=all", "/inbox", "/dashboard", "/compliance", "/guide", "/upload",
                 "/submissions/SUB-24102", "/submissions/SUB-24101/audit", "/submissions/SUB-24101/record"]:
        assert client.get(path).status_code == 200, path
    for tab in ["summary", "appetite", "data", "completeness", "documents", "agents"]:
        r = client.get(f"/submissions/SUB-24101?tab={tab}")
        assert r.status_code == 200, tab
    assert "Harbor Point" in client.get("/submissions/SUB-24101").text


def test_decision_through_the_web_and_json_export(client):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    login(client, "elena.ortiz@tarnfield.example")
    r = client.post("/submissions/SUB-24101/decision",
                    data={"decision": "QUOTE", "reason": "In appetite, fully sprinklered, clean losses."},
                    follow_redirects=False)
    assert "msg=" in r.headers["location"]
    rec = client.get("/submissions/SUB-24101/record.json").json()
    assert rec["human_decision"]["decision"] == "QUOTE"
    assert rec["human_decision"]["decided_by"] == "elena.ortiz@tarnfield.example"


def test_reviewer_can_act_as_persona_and_is_attributed(client):
    run_triage("SUB-24101", "priya.shah@tarnfield.example", "assistant")
    login(client, "reviewer@tarnfield.example")
    client.post("/act-as", data={"email": "tom.reyes@tarnfield.example"}, follow_redirects=False)
    client.post("/submissions/SUB-24101/decision",
                data={"decision": "DECLINE", "reason": "Reviewer test: declining to check attribution."})
    rec = client.get("/submissions/SUB-24101/record.json").json()
    assert rec["human_decision"]["decided_by"] == "reviewer@tarnfield.example as tom.reyes@tarnfield.example"


def test_non_reviewer_cannot_act_as(client):
    login(client, "priya.shah@tarnfield.example")
    r = client.post("/act-as", data={"email": "tom.reyes@tarnfield.example"}, follow_redirects=False)
    assert r.status_code == 403


def test_file_download_and_spreadsheet_view(client):
    login(client, "priya.shah@tarnfield.example")
    r = client.get("/submissions/SUB-24101/files/harbor_application.pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    r = client.get("/submissions/SUB-24101/files/harbor_statement_of_values.xlsx?view=1")
    assert "Port Terminal" in r.text


def test_upload_creates_submission_and_runs_agents(client, tmp_path):
    login(client, "priya.shah@tarnfield.example")
    pdf = open("data/inbox/SUB-24101/files/harbor_application.pdf", "rb").read()
    r = client.post("/upload", data={"broker_email": "b@x.example", "subject": "Test", "note": "hello"},
                    files=[("files", ("app.pdf", pdf, "application/pdf"))], follow_redirects=False)
    assert r.headers["location"].startswith("/submissions/SUB-U0001")
    r = client.post("/upload", data={}, files=[("files", ("evil.exe", b"MZ", "application/octet-stream"))],
                    follow_redirects=False)
    assert "err=" in r.headers["location"]
