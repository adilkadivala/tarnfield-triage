"""ClaudeLLM with a stubbed SDK client: retry on schema_enforcement_failed, ledger, request shape."""

from types import SimpleNamespace

from app import db, llm
from app.agents.schemas import BrokerRequest


class StubMessages:
    def __init__(self, stops):
        self.stops = list(stops)
        self.kwargs = []

    def parse(self, **kwargs):
        self.kwargs.append(kwargs)
        stop = self.stops.pop(0)
        parsed = BrokerRequest(subject="s", body="b", internal_note="n") if stop == "end_turn" else None
        usage = SimpleNamespace(input_tokens=1000, output_tokens=500, cache_read_input_tokens=0,
                                cache_creation_input_tokens=0, iterations=None)
        return SimpleNamespace(stop_reason=stop, parsed_output=parsed, usage=usage, model="claude-opus-5-6",
                               _request_id="req_1")


def make(stops):
    c = llm.ClaudeLLM.__new__(llm.ClaudeLLM)
    import anthropic
    c._anthropic = anthropic
    c.model = "claude-opus-5-6"
    c.use_fallbacks = True
    stub = StubMessages(stops)
    c.client = SimpleNamespace(beta=SimpleNamespace(messages=stub))
    return c, stub


def call(c):
    return c.structured(agent="broker_request", prompt_version="v", system="sys",
                        content=[{"type": "text", "text": "x"}], schema=BrokerRequest, effort="low",
                        max_tokens=100, user_email="u@x", submission_id="S1")


def test_resends_once_after_schema_failure_and_bills_both():
    c, stub = make(["schema_enforcement_failed", "end_turn"])
    out, meta = call(c)
    assert out.subject == "s" and len(stub.kwargs) == 2
    rows = db.query("SELECT cost_usd FROM llm_usage")
    assert len(rows) == 2 and abs(rows[0]["cost_usd"] - 0.014) < 1e-9  # 1000*$4/M + 500*$20/M
    k = stub.kwargs[0]
    assert k["output_format"] is BrokerRequest and k["output_config"] == {"effort": "low"}
    assert k["fallbacks"] == "default" and k["betas"] == ["server-side-fallback-2026-07-01"]
    assert "temperature" not in k and "thinking" not in k


def test_refusal_raises_after_billing():
    c, _ = make(["refusal"])
    try:
        call(c)
        raise AssertionError("expected AgentOutputError")
    except llm.AgentOutputError as e:
        assert "refusal" in str(e)
    assert len(db.query("SELECT 1 FROM llm_usage")) == 1
