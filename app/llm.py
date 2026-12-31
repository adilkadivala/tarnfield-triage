"""Claude access for the agents, with a spend ledger and hard caps.

Every call goes through `LLM.structured()`, which:
  1. refuses to run if today's spend has reached the daily budget,
  2. calls Claude with a Pydantic output schema (structured outputs),
  3. records tokens and cost in `llm_usage`,
  4. returns the parsed object plus the metadata the audit record needs.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from app import db
from app.config import get_settings

T = TypeVar("T", bound=BaseModel)


class BudgetExceeded(RuntimeError):
    pass


class AgentOutputError(RuntimeError):
    pass


@dataclass
class CallMeta:
    agent: str
    prompt_version: str
    prompt_sha256: str
    model_requested: str
    model_served: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int
    request_id: str | None
    stop_reason: str | None
    fallback_used: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class LLMBackend(Protocol):
    def structured(
        self,
        *,
        agent: str,
        prompt_version: str,
        system: str,
        content: list[dict[str, Any]],
        schema: type[T],
        effort: str,
        max_tokens: int,
        user_email: str,
        submission_id: str | None,
    ) -> tuple[T, CallMeta]: ...


def spend_today() -> float:
    row = db.query_one("SELECT COALESCE(SUM(cost_usd), 0) AS s FROM llm_usage WHERE day = ?", (db.today(),))
    return float(row["s"]) if row else 0.0


def check_budget() -> None:
    s = get_settings()
    if not s.llm_enabled:
        raise BudgetExceeded("Live agent runs are switched off on this deployment.")
    if spend_today() >= s.daily_budget_usd:
        raise BudgetExceeded(
            f"Today's agent budget (${s.daily_budget_usd:.2f}) is used up. Precomputed results stay available."
        )


def runs_today(user_email: str) -> int:
    row = db.query_one(
        "SELECT COUNT(*) AS n FROM pipeline_runs WHERE day = ? AND user_email = ?", (db.today(), user_email)
    )
    return int(row["n"]) if row else 0


def check_user_quota(user_email: str) -> None:
    s = get_settings()
    if runs_today(user_email) >= s.runs_per_user_per_day:
        raise BudgetExceeded(f"You have used your {s.runs_per_user_per_day} live agent runs for today.")


def record_usage(meta: CallMeta, user_email: str, submission_id: str | None) -> None:
    with db.tx() as c:
        c.execute(
            "INSERT INTO llm_usage (ts, day, user_email, submission_id, agent, model, input_tokens, output_tokens, cost_usd)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (db.now_iso(), db.today(), user_email, submission_id, meta.agent, meta.model_served,
             meta.input_tokens, meta.output_tokens, meta.cost_usd),
        )


def prompt_hash(system: str) -> str:
    return hashlib.sha256(system.encode()).hexdigest()[:16]


class ClaudeLLM:
    """Real Claude calls through the official Anthropic SDK."""

    def __init__(self) -> None:
        import anthropic

        s = get_settings()
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=s.anthropic_api_key or None, max_retries=3, timeout=300)
        self.model = s.model
        self.use_fallbacks = s.use_fallbacks

    def structured(self, *, agent, prompt_version, system, content, schema, effort, max_tokens,
                   user_email, submission_id):
        check_budget()
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_format=schema,
            output_config={"effort": effort},
        )
        if self.use_fallbacks:
            # If a safety classifier declines, the API retries on a fallback model in the same call.
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"

        resp = None
        meta = None
        for attempt in range(2):
            t0 = time.monotonic()
            try:
                resp = self.client.beta.messages.parse(**kwargs)
            except self._anthropic.BadRequestError as e:
                if "fallback" in str(e).lower() and "fallbacks" in kwargs:
                    kwargs.pop("fallbacks")
                    kwargs.pop("betas")
                    self.use_fallbacks = False
                    continue
                raise
            except Exception as e:  # pydantic ValidationError on truncated JSON
                if attempt == 0 and "validation" in type(e).__name__.lower():
                    continue
                raise
            # Every completed response is billed, including one we discard, so record each.
            meta = self._meta(resp, agent, prompt_version, system, int((time.monotonic() - t0) * 1000))
            record_usage(meta, user_email, submission_id)
            if resp.stop_reason == "schema_enforcement_failed" and attempt == 0:
                continue  # discard and resend once
            break
        if resp is None or meta is None:
            raise AgentOutputError(f"{agent}: no response from the model")

        if resp.stop_reason not in ("end_turn", "stop_sequence") or resp.parsed_output is None:
            raise AgentOutputError(f"{agent}: no usable output (stop_reason={resp.stop_reason})")
        return resp.parsed_output, meta

    def _meta(self, resp, agent: str, prompt_version: str, system: str, latency: int) -> CallMeta:
        s = get_settings()
        usage = resp.usage
        in_tok = (usage.input_tokens or 0) + (getattr(usage, "cache_read_input_tokens", 0) or 0) \
            + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
        out_tok = usage.output_tokens or 0
        cost = in_tok / 1e6 * s.price_input_per_mtok + out_tok / 1e6 * s.price_output_per_mtok
        iterations = getattr(usage, "iterations", None) or []
        return CallMeta(
            agent=agent, prompt_version=prompt_version, prompt_sha256=prompt_hash(system),
            model_requested=self.model, model_served=resp.model, input_tokens=in_tok, output_tokens=out_tok,
            cost_usd=round(cost, 5), latency_ms=latency, request_id=getattr(resp, "_request_id", None),
            stop_reason=resp.stop_reason,
            fallback_used=any(getattr(it, "type", "") == "fallback_message" for it in iterations),
        )


class FakeLLM:
    """Deterministic stand-in used by tests. Returns canned objects keyed by agent name."""

    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    def structured(self, *, agent, prompt_version, system, content, schema, effort, max_tokens,
                   user_email, submission_id):
        check_budget()
        self.calls.append({"agent": agent, "content": content, "system": system})
        value = self.responses[agent]
        if callable(value):
            value = value(content)
        obj = schema.model_validate(value)
        meta = CallMeta(
            agent=agent, prompt_version=prompt_version, prompt_sha256=prompt_hash(system),
            model_requested="fake-model", model_served="fake-model", input_tokens=1000, output_tokens=200,
            cost_usd=0.008, latency_ms=1, request_id=None, stop_reason="end_turn",
        )
        record_usage(meta, user_email, submission_id)
        return obj, meta


_backend: LLMBackend | None = None


def get_llm() -> LLMBackend:
    global _backend
    if _backend is None:
        _backend = ClaudeLLM()
    return _backend


def set_llm(backend: LLMBackend | None) -> None:
    global _backend
    _backend = backend
