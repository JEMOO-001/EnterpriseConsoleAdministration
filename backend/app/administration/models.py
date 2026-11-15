"""Webhook contracts for the administration API.

A webhook is a Console-side delivery definition only: the Console never sends a
request to it in this revision. The signing secret itself is never stored or
returned -- only its SHA-256 digest, so a future sender can verify a supplied
secret without the stored value ever leaving the database.
"""

import hashlib
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

WEBHOOK_EVENTS = (
    "item.shared",
    "item.unshared",
    "certificate.expiring",
    "alert.raised",
    "organization.changed",
)
WebhookEvent = Literal[
    "item.shared",
    "item.unshared",
    "certificate.expiring",
    "alert.raised",
    "organization.changed",
]

MAX_WEBHOOKS_PER_OWNER = 20
MAX_DELIVERIES_PER_WEBHOOK = 100
MAX_NAME_LENGTH = 128
MAX_URL_LENGTH = 2048
MAX_SECRET_LENGTH = 512


def validate_webhook_url(value: str) -> str:
    """An HTTPS delivery URL without credentials, query, or fragment.

    The URL is never contacted in this revision; validation only keeps a future
    sender from being configured with a malformed or credential-bearing target.
    """
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_URL_LENGTH:
        raise ValueError("A webhook URL must be 1 to 2048 characters.")
    if any(ord(char) < 33 or ord(char) > 126 for char in value):
        raise ValueError("A webhook URL must not contain whitespace or control characters.")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path == ""
    ):
        raise ValueError("A webhook URL must be an HTTPS URL with a host and a path.")
    return value


def secret_digest(secret: str | None) -> str | None:
    if secret is None:
        return None
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


class WebhookCreate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=MAX_NAME_LENGTH)]
    url: str
    events: list[WebhookEvent] = Field(min_length=1, max_length=len(WEBHOOK_EVENTS))
    secret: str | None = Field(default=None, min_length=1, max_length=MAX_SECRET_LENGTH)

    @field_validator("name")
    @classmethod
    def name_must_be_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A webhook name must not be blank.")
        return value

    @field_validator("url")
    @classmethod
    def url_must_be_https(cls, value: str) -> str:
        return validate_webhook_url(value)

    @field_validator("events")
    @classmethod
    def events_must_be_unique(cls, value: list[WebhookEvent]) -> list[WebhookEvent]:
        if len(set(value)) != len(value):
            raise ValueError("Webhook events must not repeat.")
        return value


class Webhook(BaseModel):
    id: str
    name: str
    url: str
    events: list[WebhookEvent]
    has_secret: bool
    active: bool
    created_at: datetime


class WebhooksPage(BaseModel):
    webhooks: list[Webhook]
    total: int


class WebhookTestRequest(BaseModel):
    event: WebhookEvent


class WebhookDelivery(BaseModel):
    id: str
    webhook_id: str
    event: WebhookEvent
    status: Literal["dry_run_not_sent"]
    payload: dict
    created_at: datetime


class WebhookTestResult(BaseModel):
    delivery: WebhookDelivery
    note: str


class LicenseEntitlement(BaseModel):
    name: str
    facts: dict[str, str]


class LicensingSummary(BaseModel):
    """License facts from the latest saved enterprise inventory run, as Portal reported them.

    Counts are never invented: when no inventory run has been saved, the status is
    "not_collected" and every count is absent, not zero.
    """

    status: Literal["collected", "not_collected"]
    checked_at: datetime | None
    complete: bool | None
    summary: dict[str, str]
    entitlements: list[LicenseEntitlement]
    notes: list[str]
