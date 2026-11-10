"""Complete private restore-only configuration; no real environment file or credentials."""

from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from tests.test_inventory_client import PORTAL
from tests.test_log_debug_storage import TestClock
from tests.test_monitoring_sources import CONFIGURED

RECOVERY_TOKEN = "recovery-token-sentinel-713b"
CONFIGURATION = {
    "username": "RecoveryOwner",
    "token": RECOVERY_TOKEN,
    "expires_at": TestClock().now() + timedelta(hours=1),
    "sources": ["Portal", "hosting"],
}


def settings(**changes):
    values = {
        "portal_url": PORTAL.base_url,
        "inventory_targets": [CONFIGURED],
        "log_debug_recovery": CONFIGURATION,
        **changes,
    }
    return Settings(_env_file=None, **values)


def test_restore_configuration_is_absent_by_default_and_excluded_from_repr_and_serialization():
    assert Settings(_env_file=None).log_debug_recovery is None
    configured = settings()
    for rendered in (
        repr(configured),
        str(configured.model_dump()),
        configured.model_dump_json(),
        repr(configured.log_debug_recovery),
    ):
        assert RECOVERY_TOKEN not in rendered and CONFIGURATION["username"] not in rendered
    assert "log_debug_recovery" not in configured.model_dump()
    assert configured.log_debug_recovery.model_dump() == {}
    assert configured.log_debug_recovery.sources == ("Portal", "hosting")


@pytest.mark.parametrize("missing", ["username", "token", "expires_at", "sources"])
def test_partial_configuration_refuses_instead_of_falling_back_to_other_identity(missing):
    partial = {key: value for key, value in CONFIGURATION.items() if key != missing}
    with pytest.raises(ValidationError) as error:
        settings(log_debug_recovery=partial)
    assert RECOVERY_TOKEN not in str(error.value)


@pytest.mark.parametrize(
    "change",
    [
        {"username": ""},
        {"username": " RecoveryOwner"},
        {"username": "RecoveryOwner\n"},
        {"token": ""},
        {"token": "private secret"},
        {"token": "x" * 4097},
        {"expires_at": TestClock().now().replace(tzinfo=None)},
        {"sources": []},
        {"sources": ["Portal", "Portal"]},
        {"sources": ["Console"]},
        {"sources": ["unconfigured"]},
        {"sources": ["https://private.example/portal"]},
        {"sources": ["*"]},
        {"enabled": True},
    ],
)
def test_malformed_or_unrelated_configuration_refuses_without_private_values(change):
    with pytest.raises(ValidationError) as error:
        settings(log_debug_recovery={**CONFIGURATION, **change})
    assert RECOVERY_TOKEN not in str(error.value) and "private secret" not in str(error.value)


@pytest.mark.parametrize("identity", ["CLI", "collector"])
def test_recovery_cannot_reuse_cli_or_collector_credential(identity):
    values = (
        {"portal_token": RECOVERY_TOKEN}
        if identity == "CLI"
        else {
            "collector_username": "CollectorOwner",
            "collector_token": RECOVERY_TOKEN,
            "collector_token_expires_at": CONFIGURATION["expires_at"],
        }
    )
    with pytest.raises(ValidationError) as error:
        settings(**values)
    assert RECOVERY_TOKEN not in str(error.value)


def test_disabled_new_actions_can_keep_explicit_separate_restore_configuration():
    configured = settings(log_debug_enabled=False, log_debug_grants=[])
    assert configured.log_debug_recovery is not None and not configured.log_debug_enabled


def test_unrelated_unicode_cli_credential_does_not_escape_as_a_comparison_type_error():
    configured = settings(portal_token="unrelated-اختبار-synthetic")
    assert configured.log_debug_recovery.token.get_secret_value() == RECOVERY_TOKEN
