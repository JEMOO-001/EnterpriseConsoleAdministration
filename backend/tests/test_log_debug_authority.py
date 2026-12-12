"""Governed logging permission uses current exact backend grants, never native read success."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_debug_authority import LogDebugAuthority
from app.operations.policy import OperationsError
from app.operations.records import Actor

PORTAL = "https://portal.example/portal"
SERVER = {
    "key": "hosting",
    "kind": "server",
    "label": "Synthetic hosting site",
    "public_url": "https://server.example/arcgis",
    "admin_url": "https://server.example:6443/arcgis/admin",
}
GATEWAY = {"key": "gateway", "kind": "gateway", "label": "Gateway", "public_url": PORTAL}
OWNER = Actor.of(PORTAL, "VerifiedOwner")
GRANT = {"portal_url": PORTAL, "username": OWNER.username, "source": "Portal"}


def settings(**values):
    return Settings(_env_file=None, portal_url=PORTAL, **values)


def authority(configuration):
    return LogDebugAuthority(
        configuration.log_debug_enabled,
        configuration.portal_url,
        TargetRegistry(configuration.inventory_targets),
        configuration.log_debug_grants,
    )


def test_default_and_disabled_configuration_grant_no_action_even_to_native_admin_account():
    for configuration in (settings(), settings(log_debug_grants=[GRANT])):
        with pytest.raises(OperationsError) as refused:
            authority(configuration).require(OWNER, "Portal")
        assert refused.value.status == 403 and refused.value.code == "LOG_DEBUG_DISABLED"


def test_enabling_flag_alone_does_not_grant_any_operator_or_source():
    configuration = settings(log_debug_enabled=True, inventory_targets=[SERVER])
    for source in ("Portal", "hosting", "Console", "unknown"):
        with pytest.raises(OperationsError) as refused:
            authority(configuration).require(OWNER, source)
        assert refused.value.code == "LOG_DEBUG_NOT_AUTHORIZED"


def test_exact_backend_grant_is_per_tenant_case_sensitive_actor_and_source():
    configuration = settings(log_debug_enabled=True, log_debug_grants=[GRANT], inventory_targets=[SERVER])
    policy = authority(configuration)
    policy.require(OWNER, "Portal")
    for actor, source in (
        (Actor.of(PORTAL, "verifiedowner"), "Portal"),
        (Actor.of(PORTAL, "AnotherOperator"), "Portal"),
        (Actor.of("https://other.example/portal", OWNER.username), "Portal"),
        (OWNER, "hosting"),
        (OWNER, "Console"),
        (OWNER, "IIS:" + "a" * 40),
        (OWNER, "https://server.example/arcgis"),
    ):
        with pytest.raises(OperationsError) as refused:
            policy.require(actor, source)
        assert refused.value.code == "LOG_DEBUG_NOT_AUTHORIZED"


def test_server_grant_and_canonical_https_authority_do_not_include_gateway_or_other_alias():
    configuration = settings(
        log_debug_enabled=True,
        inventory_targets=[SERVER, GATEWAY],
        log_debug_grants=[{**GRANT, "source": "hosting", "portal_url": "https://PORTAL.example:443/portal/"}],
    )
    policy = authority(configuration)
    policy.require(Actor.of("https://PORTAL.example:443/portal/", OWNER.username), "hosting")
    for source in ("Portal", "gateway", "hosting2"):
        with pytest.raises(OperationsError) as refused:
            policy.require(OWNER, source)
        assert refused.value.code == "LOG_DEBUG_NOT_AUTHORIZED"
    assert OWNER.username not in repr(configuration)
    assert "log_debug_grants" not in configuration.model_dump()
    assert configuration.log_debug_grants[0].model_dump() == {"source": "hosting"}


@pytest.mark.parametrize(
    "grant",
    [
        {**GRANT, "source": "Console"},
        {**GRANT, "source": "gateway"},
        {**GRANT, "source": "unconfigured"},
        {**GRANT, "source": "*"},
        {**GRANT, "source": "https://server.example/arcgis"},
        {**GRANT, "username": " VerifiedOwner"},
        {**GRANT, "username": "VerifiedOwner\n"},
        {**GRANT, "username": ""},
        {**GRANT, "portal_url": "https://other.example/portal"},
        {**GRANT, "portal_url": "https://user:private-sentinel@portal.example/portal"},
        {**GRANT, "portal_url": PORTAL + "?token=private-sentinel"},
        {**GRANT, "role": "administrator"},
    ],
)
def test_invalid_unknown_and_unrelated_grants_fail_configuration_without_echoing_private_input(grant):
    with pytest.raises(ValidationError) as refused:
        settings(log_debug_grants=[grant], inventory_targets=[SERVER, GATEWAY])
    assert "private-sentinel" not in str(refused.value)


def test_duplicate_canonical_grants_and_excessive_grant_list_are_refused():
    for grants in (
        [GRANT, {**GRANT, "portal_url": "https://PORTAL.example:443/portal/"}],
        [{**GRANT, "username": "Operator" + str(number)} for number in range(257)],
    ):
        with pytest.raises(ValidationError):
            settings(log_debug_grants=grants)


def test_new_configuration_revocation_disable_and_target_removal_refuse_previously_permitted_action():
    original = settings(log_debug_enabled=True, log_debug_grants=[GRANT])
    authority(original).require(OWNER, "Portal")
    for updated in (settings(log_debug_enabled=True), settings(log_debug_grants=[GRANT])):
        with pytest.raises(OperationsError):
            authority(updated).require(OWNER, "Portal")
    server_grant = {**GRANT, "source": "hosting"}
    permitted = settings(log_debug_enabled=True, inventory_targets=[SERVER], log_debug_grants=[server_grant])
    authority(permitted).require(OWNER, "hosting")
    # Original grants cannot authorize a removed source even if a caller builds a new registry directly.
    updated = LogDebugAuthority(True, PORTAL, TargetRegistry([]), permitted.log_debug_grants)
    with pytest.raises(OperationsError) as refused:
        updated.require(OWNER, "hosting")
    assert refused.value.code == "LOG_DEBUG_NOT_AUTHORIZED"
