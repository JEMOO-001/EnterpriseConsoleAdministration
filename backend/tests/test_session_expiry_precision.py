"""Idle expiry honors its stored deadline across floating-point clock binades."""

import math

import pytest
from pydantic import SecretStr

from app.auth.store import SessionStore
from app.clients.portal_auth import PortalIdentity
from app.clients.sharing import PortalAuthenticationError


def test_idle_deadline_expires_exactly_even_when_elapsed_subtraction_rounds_below_timeout():
    # Adding 900 crosses a binary exponent boundary and rounds to the even float.
    ticks = [float(2**20 - SessionStore.IDLE_SECONDS) + 2**-33]
    wall = 1_800_000_000.0
    store = SessionStore(lambda: ticks[0], lambda: wall)
    _, pending = store.issue()
    cookie, record = store.establish(
        pending,
        PortalIdentity("alice", "Alice", "org_user", "synthetic-org"),
        SecretStr("synthetic-expiry-token"),
        wall + 3600,
    )
    lease = store.lease(record)
    idle_deadline = record.last_seen + store.IDLE_SECONDS
    ticks[0] = math.nextafter(idle_deadline, -math.inf)
    assert store.find(cookie) is record and record.state == "authenticated"
    lease.confirm()
    assert record.last_seen < ticks[0]

    ticks[0] = idle_deadline
    assert ticks[0] - record.last_seen < store.IDLE_SECONDS
    with pytest.raises(PortalAuthenticationError):
        lease.confirm()
    assert store.find(cookie) is record and record.state == "expired"
    assert record.key not in store._tokens
