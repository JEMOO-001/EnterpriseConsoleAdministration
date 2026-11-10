"""Backend action binding uses the existing live session digest, never browser input."""

import pytest
from pydantic import SecretStr

from app.auth.store import SessionStore
from app.clients.portal_auth import PortalIdentity
from app.clients.sharing import PortalAuthenticationError

WALL = 1792065600.0
TOKEN = "SYNTHETIC_SESSION_REFERENCE_SECRET"
IDENTITY = PortalIdentity("alice", "Alice", "org_admin", "test-org")


def signed_in():
    ticks = [100.0]
    store = SessionStore(lambda: ticks[0], lambda: WALL)
    _, anonymous = store.issue()
    cookie, record = store.establish(anonymous, IDENTITY, SecretStr(TOKEN), WALL + 3600)
    return ticks, store, cookie, record, store.lease(record)


def test_backend_reference_is_stable_existing_digest_without_cookie_or_secret():
    _, store, cookie, record, lease = signed_in()
    reference = lease.session_reference()
    assert reference == record.key and len(reference) == 64
    assert reference == store.lease(record).session_reference()
    assert reference not in (cookie, TOKEN, record.csrf_token, record.context_id)


def test_relogin_with_same_account_and_token_has_a_different_reference():
    _, store, _, record, lease = signed_in()
    previous = lease.session_reference()
    _, anonymous = store.replace(record)
    with pytest.raises(PortalAuthenticationError):
        lease.session_reference()
    _, current = store.establish(anonymous, IDENTITY, SecretStr(TOKEN), WALL + 3600)
    assert store.lease(current).session_reference() != previous


@pytest.mark.parametrize("ended", ["signout", "rejected", "idle", "absolute", "anonymous"])
def test_ended_or_unverified_session_cannot_supply_action_binding(ended):
    ticks, store, _, record, lease = signed_in()
    if ended == "signout":
        store.replace(record)
    elif ended == "rejected":
        lease.reject()
    elif ended == "anonymous":
        _, anonymous = store.issue()
        lease = store.lease(anonymous)
    else:
        ticks[0] += 900 if ended == "idle" else 3600
    with pytest.raises(PortalAuthenticationError):
        lease.session_reference()


def test_reading_reference_never_extends_idle_session():
    ticks, _, _, record, lease = signed_in()
    last_seen = record.last_seen
    ticks[0] += 899
    assert lease.session_reference() == record.key and record.last_seen == last_seen
    ticks[0] += 1
    with pytest.raises(PortalAuthenticationError):
        lease.session_reference()
