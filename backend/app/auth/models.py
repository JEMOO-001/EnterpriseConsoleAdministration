from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, SecretStr

from app.auth.errors import invalid_input

SessionState = Literal["anonymous", "authenticated", "expired"]


class SessionIdentity(BaseModel):
    username: str
    full_name: str
    role: str
    org_id: str | None
    # What this person's Portal role lets them use here: "admin", "people", "people:<change>".
    capabilities: list[str] = []


class SessionStatus(BaseModel):
    state: SessionState
    context_id: str
    csrf_token: str
    portal_url: str
    identity: SessionIdentity | None
    # Earliest end without further content activity: min(absolute deadline, last activity + idle).
    expires_at: datetime | None
    idle_timeout_minutes: int


@dataclass(frozen=True)
class LoginCredentials:
    username: str
    password: SecretStr = field(repr=False)

    MAX_USERNAME = 128
    MAX_PASSWORD = 256

    @classmethod
    def parse(cls, payload: object) -> "LoginCredentials":
        """Validate without echoing any submitted value back to the browser."""
        if not isinstance(payload, dict) or set(payload) != {"username", "password"}:
            raise invalid_input("Provide only a username and password.")
        username, password = payload["username"], payload["password"]
        if not isinstance(username, str) or not isinstance(password, str):
            raise invalid_input("Provide only a username and password.")
        username = username.strip()
        if not 0 < len(username) <= cls.MAX_USERNAME or not username.isprintable():
            raise invalid_input(f"Enter a username of 1 to {cls.MAX_USERNAME} printable characters.")
        if not 0 < len(password) <= cls.MAX_PASSWORD:
            raise invalid_input(f"Enter a password of 1 to {cls.MAX_PASSWORD} characters.")
        return cls(username, SecretStr(password))
