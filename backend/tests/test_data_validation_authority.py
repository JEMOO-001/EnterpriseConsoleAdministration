"""Fresh native admission against a synthetic Portal/Server: role, registration, ownership, selection."""

import asyncio

import httpx
import pytest
from pydantic import SecretStr

from app.auth.store import SessionStore
from app.clients.portal_auth import PortalIdentity
from app.inventory.client import InventoryClient
from app.inventory.data_validation_authority import NativeDataValidationAuthority, physical_ref
from app.inventory.data_validation_models import ConfiguredDataStoreMachine
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError
from app.operations.records import Actor
from tests.data_validation_support import (
    ADMIN,
    ORIGIN,
    PORTAL,
    PUBLIC,
    REGISTRATION,
    SITE,
    TOKENS,
    ValidationPeer,
    configured,
    item_rows,
    private_free,
    selector,
)
from tests.operations_support import ManualClock

ACTOR = Actor(TrustedTarget(PORTAL).base_url, "alice")


def environment():
    clock = ManualClock()
    peer = ValidationPeer(clock)
    sessions = SessionStore(clock.monotonic, lambda: clock.now().timestamp())
    _, pending = sessions.issue()
    _, record = sessions.establish(
        pending,
        PortalIdentity("alice", "alice", "org_admin", "synthetic-org"),
        SecretStr(TOKENS["alice"]),
        clock.now().timestamp() + 3600,
    )
    http = httpx.AsyncClient(transport=httpx.MockTransport(peer))
    client = InventoryClient(
        http,
        TrustedTarget(PORTAL),
        sessions.lease(record),
        ORIGIN,
        asyncio.Semaphore(2),
        wall_clock=lambda: clock.now().timestamp(),
    )
    settings = configured()
    registry = TargetRegistry(settings.inventory_targets)
    authority = NativeDataValidationAuthority(client, lambda: registry, lambda: None, clock=clock)
    return clock, peer, authority, registry.servers[0]


def admit(authority, target, machine=None):
    operation = "validate_all" if machine is None else "machine"
    return asyncio.run(authority.admit(ACTOR, operation, target, machine))


def refused(code, authority, target, machine=None):
    with pytest.raises(OperationsError) as error:
        admit(authority, target, machine)
    assert error.value.code == code


def machine(kind="relational") -> ConfiguredDataStoreMachine:
    return ConfiguredDataStoreMachine.model_validate(selector(kind))


def test_admission_exchanges_one_server_token_and_keeps_raw_items_private():
    clock, peer, authority, target = environment()
    admission = admit(authority, target, machine("graph"))
    assert admission.admin.base_url == ADMIN and admission.token.get_secret_value() != TOKENS["alice"]
    paths = [request.url.path for request in peer.calls]
    assert paths.count("/portal/sharing/rest/generateToken") == 1 and "/server/admin/data/findItems" in paths
    assert not peer.posts
    private_free(repr(admission) + admission.physical_ref + admission.admission_ref)
    clock.advance(15)
    with pytest.raises(OperationsError) as error:
        admission.send_fence()
    assert error.value.code == "DATA_VALIDATION_ADMISSION_EXPIRED"


@pytest.mark.parametrize(
    "change",
    [
        lambda peer: peer.roles.update(alice="org_publisher"),
        lambda peer: setattr(peer, "servers", [*peer.servers, "malformed"]),
        lambda peer: setattr(
            peer, "servers", [*peer.servers, {"id": REGISTRATION, "url": "https://x.example/s"}]
        ),
        # A foreign registration naming the same administrative site is ambiguous.
        lambda peer: setattr(
            peer,
            "servers",
            [*peer.servers, {"id": "foreign", "url": "https://y.example/s", "adminUrl": SITE}],
        ),
        lambda peer: setattr(
            peer, "servers", [{"id": REGISTRATION, "url": "https://moved.example/s", "adminUrl": SITE}]
        ),
    ],
)
def test_role_and_whole_listing_registration_ambiguity_refuse_before_any_exchange(change):
    _, peer, authority, target = environment()
    change(peer)
    refused("DATA_VALIDATION_NATIVE_AUTHORITY_UNVERIFIED", authority, target)
    assert all(
        not request.url.path.endswith("generateToken") or b"serverUrl" not in request.content
        for request in peer.calls
    )


@pytest.mark.parametrize("role_id", ["custom-admin-role", "org_admin", 7, ["x"], {"id": "x"}, False, " "])
def test_custom_or_malformed_role_id_refuses_an_org_admin_role_before_any_exchange(role_id):
    # Esri reports custom administrative roles as role=org_admin plus their roleId.
    _, peer, authority, target = environment()
    peer.role_ids["alice"] = role_id
    refused("DATA_VALIDATION_NATIVE_AUTHORITY_UNVERIFIED", authority, target, machine())
    assert not any(request.url.path.endswith("generateToken") for request in peer.calls)
    assert not peer.posts


@pytest.mark.parametrize("role_id", [None, ""])
def test_absent_null_or_empty_role_id_is_the_default_administrator_role(role_id):
    _, peer, authority, target = environment()
    peer.role_ids["alice"] = role_id
    assert admit(authority, target, machine()).admin.base_url == ADMIN


def first(peer, root, **changes):
    rows = peer.items[root]
    rows[0] = {**rows[0], **changes}


@pytest.mark.parametrize(
    "change",
    [
        lambda peer: first(peer, "enterpriseDatabases", path="/enterpriseDatabases/elsewhere"),
        # An id equal to the configured path is not a path match.
        lambda peer: first(
            peer,
            "enterpriseDatabases",
            path="/enterpriseDatabases/x",
            id="/enterpriseDatabases/AGSDataStore_ds_rel",
        ),
        lambda peer: peer.items["enterpriseDatabases"].append(
            {
                **peer.items["enterpriseDatabases"][0],
                "path": "/ENTERPRISEDATABASES/agsdatastore_ds_rel",
                "id": "other",
            }
        ),
        lambda peer: peer.items["enterpriseDatabases"].append(
            {**peer.items["enterpriseDatabases"][0], "path": "/enterpriseDatabases/z"}
        ),
        lambda peer: peer.items["enterpriseDatabases"].append("malformed-later-row"),
        lambda peer: peer.items.update(
            enterpriseDatabases=[
                *item_rows("enterpriseDatabases"),
                *({"path": f"/enterpriseDatabases/n{index}", "id": str(index)} for index in range(256)),
            ]
        ),
        lambda peer: first(peer, "enterpriseDatabases", info={"isManaged": "true"}),
    ],
)
def test_selection_requires_one_unique_current_managed_path_across_the_whole_listing(change):
    _, peer, authority, target = environment()
    change(peer)
    refused("DATA_VALIDATION_SELECTION_UNVERIFIED", authority, target, machine("relational"))


def test_aliases_of_one_site_collide_while_witness_changes_alter_the_admission_digest():
    portal = TrustedTarget(PORTAL)
    first_alias = InventoryTarget(key="a", kind="server", label="A", public_url=PUBLIC, admin_url=ADMIN)
    second_alias = InventoryTarget(
        key="b", kind="server", label="B", public_url="https://other.example/s", admin_url=SITE
    )
    assert physical_ref(portal, first_alias) == physical_ref(portal, second_alias)
    _, peer, authority, target = environment()
    before = admit(authority, target, machine())
    peer.servers = [{**peer.servers[0], "id": "re-registered"}]
    after = admit(authority, target, machine())
    peer.items["enterpriseDatabases"][0]["id"] = "replaced-item"
    replaced = admit(authority, target, machine())
    assert before.physical_ref == after.physical_ref == replaced.physical_ref
    assert len({before.admission_ref, after.admission_ref, replaced.admission_ref}) == 3
