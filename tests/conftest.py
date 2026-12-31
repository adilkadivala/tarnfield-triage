import os

import pytest

os.environ.setdefault("ANTHROPIC_API_KEY", "")


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Each test gets its own database and an empty precomputed folder (pure inbox seed)."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.sqlite"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("SESSION_SECRET", "test-secret")
    monkeypatch.setenv("DEMO_PASSWORD", "pw")
    monkeypatch.setenv("DAILY_BUDGET_USD", "5")
    monkeypatch.setenv("RUNS_PER_USER_PER_DAY", "3")
    from app import config, db, llm, seed, service

    config.get_settings.cache_clear()
    db.reset_connection()
    monkeypatch.setattr(seed, "PRECOMPUTED", tmp_path / "no-precomputed")
    llm.set_llm(None)
    monkeypatch.setattr(service, "RUN_IN_BACKGROUND", False)
    yield
    llm.set_llm(None)
    db.reset_connection()
    config.get_settings.cache_clear()


@pytest.fixture
def seeded():
    from app.seed import seed_if_empty

    seed_if_empty()


@pytest.fixture
def fake_llm():
    from app import llm
    from tests.fakes import responses

    backend = llm.FakeLLM(responses())
    llm.set_llm(backend)
    return backend


def session_for(email):
    from app.auth import USERS, Session

    u = USERS[email]
    return Session(login=u, acting=u)
