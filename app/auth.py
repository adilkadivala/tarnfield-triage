"""Demo users, roles and signed-cookie sessions.

Roles and what they can do:
  assistant           run triage, correct extracted data, send broker requests, upload submissions
  underwriter         everything an assistant can, plus decide within their authority (TIV limit)
  senior_underwriter  as underwriter, higher authority; decides referred files
  cuo                 read everything, portfolio dashboard
  compliance          read everything, audit trail, chain verification, exports
  reviewer            external reviewer test account: can act as any persona; actions are attributed to both
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from fastapi import Request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import get_settings

COOKIE = "tarnfield_session"


@dataclass(frozen=True)
class User:
    email: str
    name: str
    role: str
    title: str
    authority_usd: float = 0.0

    @property
    def first_name(self) -> str:
        return self.name.split()[0]


USERS: dict[str, User] = {u.email: u for u in [
    User("priya.shah@tarnfield.example", "Priya Shah", "assistant", "Underwriting Assistant"),
    User("marcus.bell@tarnfield.example", "Marcus Bell", "underwriter", "Underwriter", 10_000_000),
    User("elena.ortiz@tarnfield.example", "Elena Ortiz", "underwriter", "Underwriter", 25_000_000),
    User("tom.reyes@tarnfield.example", "Tom Reyes", "senior_underwriter", "Senior Underwriter", 100_000_000),
    User("ruth.adeyemi@tarnfield.example", "Ruth Adeyemi", "cuo", "Chief Underwriting Officer"),
    User("grace.kim@tarnfield.example", "Grace Kim", "compliance", "Compliance Lead"),
    User("reviewer@tarnfield.example", "Lyzr Reviewer", "reviewer", "External reviewer (can act as any persona)"),
]}

PERSONAS = [u for u in USERS.values() if u.role != "reviewer"]

CAN_WORK = {"assistant", "underwriter", "senior_underwriter"}
CAN_DECIDE = {"underwriter", "senior_underwriter"}


@dataclass(frozen=True)
class Session:
    login: User           # who signed in
    acting: User          # whose role is in effect (same as login unless reviewer)

    @property
    def role(self) -> str:
        return self.acting.role

    @property
    def actor_label(self) -> str:
        if self.login.email == self.acting.email:
            return self.login.email
        return f"{self.login.email} as {self.acting.email}"

    @property
    def is_reviewer(self) -> bool:
        return self.login.role == "reviewer"


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().session_secret, salt="tarnfield-session")


def check_password(email: str, password: str) -> User | None:
    user = USERS.get(email.strip().lower())
    if user and hmac.compare_digest(password.encode(), get_settings().demo_password.encode()):
        return user
    return None


def make_cookie(login: User, acting: User | None = None) -> str:
    return _serializer().dumps({"login": login.email, "acting": (acting or login).email})


def read_session(request: Request) -> Session | None:
    raw = request.cookies.get(COOKIE)
    if not raw:
        return None
    try:
        data = _serializer().loads(raw, max_age=60 * 60 * 12)
    except BadSignature:
        return None
    login = USERS.get(data.get("login", ""))
    acting = USERS.get(data.get("acting", ""))
    if not login or not acting:
        return None
    if login.role != "reviewer" and login.email != acting.email:
        return None
    if acting.role == "reviewer" and login.role == "reviewer":
        acting = USERS["elena.ortiz@tarnfield.example"]  # reviewers start as an underwriter
    return Session(login=login, acting=acting)
