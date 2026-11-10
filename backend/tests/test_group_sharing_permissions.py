"""Backend declarations only; init-only settings and synthetic principals/scopes."""

import pytest
from pydantic import ValidationError

from app.content.sharing_permissions import ConfiguredGroupSharingGrant, GroupSharingPolicy
from app.core.config import Settings
from app.operations.policy import OperationsError
from app.operations.records import Actor

PORTAL = "https://portal.example/portal"
ITEM, GROUP = "a" * 32, "b" * 32
ACTOR = Actor(PORTAL, "alice")


class InitOnlySettings(Settings):
    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        return (init_settings,)


def settings(**changes):
    return InitOnlySettings(_env_file=None, portal_url=PORTAL, **changes)


def grant(**changes):
    payload = {
        "portal_url": PORTAL,
        "username": "alice",
        "item_id": ITEM,
        "group_id": GROUP,
        "operation": "share",
        **changes,
    }
    return ConfiguredGroupSharingGrant(**payload)


def policy(value):
    return GroupSharingPolicy(
        value.group_sharing_enabled,
        value.group_sharing_read_only,
        value.portal_url,
        value.group_sharing_grants,
    )


def test_default_is_disabled_read_only_and_empty_even_when_unselected_env_source_has_values(monkeypatch):
    monkeypatch.setenv("CONSOLE_GROUP_SHARING_ENABLED", "true")
    value = settings()
    assert value.group_sharing_enabled is False
    assert value.group_sharing_read_only is True
    assert value.group_sharing_grants == []
    with pytest.raises(OperationsError) as error:
        policy(value).require(ACTOR, ITEM, GROUP, "share")
    assert error.value.code == "GROUP_SHARING_DISABLED"


def test_enabled_read_only_and_enabled_without_exact_grant_are_distinct_refusals():
    for read_only, expected in ((True, "GROUP_SHARING_READ_ONLY"), (False, "GROUP_SHARING_NOT_GRANTED")):
        value = settings(group_sharing_enabled=True, group_sharing_read_only=read_only)
        with pytest.raises(OperationsError) as error:
            policy(value).require(ACTOR, ITEM, GROUP, "share")
        assert error.value.code == expected


def test_explicit_scope_does_not_grant_another_operator_tenant_item_group_or_recovery_operation():
    value = settings(
        group_sharing_enabled=True, group_sharing_read_only=False, group_sharing_grants=[grant()]
    )
    admitted = policy(value)
    admitted.require(ACTOR, ITEM, GROUP, "share")
    for actor, item, group_id, operation in (
        (Actor(PORTAL, "Alice"), ITEM, GROUP, "share"),
        (Actor(PORTAL, "bob"), ITEM, GROUP, "share"),
        (Actor("https://foreign.example/portal", "alice"), ITEM, GROUP, "share"),
        (ACTOR, "c" * 32, GROUP, "share"),
        (ACTOR, ITEM, "c" * 32, "share"),
        (ACTOR, ITEM, GROUP, "unshare"),
        (ACTOR, ITEM, GROUP, "*"),
        (ACTOR, "../items", GROUP, "share"),
    ):
        with pytest.raises(OperationsError) as error:
            admitted.require(actor, item, group_id, operation)
        assert error.value.code == "GROUP_SHARING_NOT_GRANTED"
        assert (
            error.value.message == "The verified operator has no Console grant for this exact sharing change."
        )


def test_unshare_requires_its_own_grant_and_configured_rows_are_not_exported_or_repr_values():
    value = settings(
        group_sharing_enabled=True,
        group_sharing_read_only=False,
        group_sharing_grants=[grant(), grant(operation="unshare")],
    )
    policy(value).require(ACTOR, ITEM, GROUP, "unshare")
    assert "group_sharing_grants" not in value.model_dump()
    assert ITEM not in repr(value) and GROUP not in repr(value)
    assert "alice" not in repr(value.group_sharing_grants[0])


def test_policy_fingerprint_changes_with_modes_or_exact_scope_but_not_grant_order():
    first, second = grant(), grant(operation="unshare")
    base = GroupSharingPolicy(True, False, PORTAL, [first, second]).fingerprint
    assert base == GroupSharingPolicy(True, False, PORTAL, [second, first]).fingerprint
    variants = [
        GroupSharingPolicy(False, False, PORTAL, [first, second]),
        GroupSharingPolicy(True, True, PORTAL, [first, second]),
        GroupSharingPolicy(True, False, PORTAL, [first]),
        GroupSharingPolicy(True, False, PORTAL, [grant(username="Alice"), second]),
    ]
    assert all(value.fingerprint != base for value in variants)


@pytest.mark.parametrize(
    "changes",
    [
        {"portal_url": "https://foreign.example/portal"},
        {"portal_url": "https://portal.example:443/portal/"},
    ],
)
def test_foreign_and_canonical_alias_duplicate_grants_refuse_settings(changes):
    rows = [grant(**changes)]
    if "foreign" not in changes["portal_url"]:
        rows.append(grant())
    with pytest.raises(ValidationError):
        settings(group_sharing_grants=rows)


@pytest.mark.parametrize(
    "changes",
    [
        {"operation": "*"},
        {"group_id": "*"},
        {"item_id": "../items"},
        {"username": " alice"},
        {"portal_url": "http://portal.example/portal"},
        {"role": "org_admin"},
    ],
)
def test_closed_exact_grant_shape_refuses_unsafe_or_inferred_scope(changes):
    with pytest.raises(ValidationError):
        grant(**changes)


def test_configured_grant_bound_is_enforced_without_native_contacts():
    rows = [grant(group_id=f"{index:032x}") for index in range(257)]
    with pytest.raises(ValidationError):
        settings(group_sharing_grants=rows)
    with pytest.raises(ValueError):
        GroupSharingPolicy(True, False, PORTAL, rows)
