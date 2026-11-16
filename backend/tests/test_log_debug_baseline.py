"""Actual native baseline projection preserves settings and detects recovery drift."""

import json

import pytest
from pydantic import ValidationError

from app.monitoring.logs.log_debug_baseline import LogDebugBaseline, LogDebugSnapshot
from app.operations.policy import OperationsError

PRIVATE = "native-private-directory-sentinel"
DIRECTORY = "D:/arcgis/" + PRIVATE
NATIVE = {
    "logLevel": "OFF",
    "logDir": DIRECTORY,
    "maxLogFileAge": 0,
    "maxErrorReportsCount": 0,
    "unknownPrivateMetadata": PRIVATE,
}


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_native_projection_snapshot_and_edit_fields_preserve_zero_off_without_retaining_directory(source):
    baseline = LogDebugBaseline.from_native(source, NATIVE)
    snapshot = baseline.snapshot()
    assert snapshot.previous_level == "OFF" and snapshot.max_log_file_age_days == 0
    assert snapshot.max_error_reports_count == (None if source == "Portal" else 0)
    retained = snapshot.model_dump_json() + baseline.model_dump_json() + repr(baseline) + repr(snapshot)
    assert PRIVATE not in retained and DIRECTORY not in retained
    assert LogDebugSnapshot.model_validate(json.loads(snapshot.model_dump_json())) == snapshot
    assert baseline.matches(snapshot, "OFF") and not baseline.matches(snapshot, "FINE")
    fields = baseline.native_fields("FINE")
    assert fields == {
        "logLevel": "FINE",
        "logDir": DIRECTORY,
        "maxLogFileAge": 0,
        **({"maxErrorReportsCount": 0} if source != "Portal" else {}),
    }
    assert "unknownPrivateMetadata" not in fields and "token" not in fields and "f" not in fields
    assert NATIVE["logLevel"] == "OFF", "Building preservation data must not mutate the native reply"


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize(
    "change",
    [
        {"logLevel": "invented"},
        {"logLevel": None},
        {"logLevel": 4},
        {"maxLogFileAge": True},
        {"maxLogFileAge": "0"},
        {"maxLogFileAge": -1},
        {"maxLogFileAge": 2147483648},
        {"maxLogFileAge": None},
        {"logDir": PRIVATE},
        {"logDir": "D:relative/" + PRIVATE},
        {"logDir": "D:/arcgis/../" + PRIVATE},
        {"logDir": DIRECTORY + "\n"},
        {"logDir": " D:/arcgis/" + PRIVATE},
        {"logDir": None},
    ],
)
def test_incomplete_invalid_native_baselines_refuse_preview_with_safe_error(source, change):
    with pytest.raises(OperationsError) as refused:
        LogDebugBaseline.from_native(source, {**NATIVE, **change})
    assert refused.value.code == "LOG_DEBUG_BASELINE_UNAVAILABLE"
    assert PRIVATE not in str(refused.value)


@pytest.mark.parametrize("value", [None, True, "0", -1, 2147483648])
def test_server_requires_valid_actual_error_report_limit_but_portal_ignores_server_only_field(value):
    native = {**NATIVE, "maxErrorReportsCount": value}
    assert LogDebugBaseline.from_native("Portal", native).max_error_reports_count is None
    with pytest.raises(OperationsError):
        LogDebugBaseline.from_native("hosting", native)


@pytest.mark.parametrize("native", [None, [], {}, {"logLevel": "WARNING", "logDir": DIRECTORY}])
def test_missing_native_structure_is_refused_without_documented_defaults(native):
    with pytest.raises(OperationsError) as refused:
        LogDebugBaseline.from_native("Portal", native)
    assert refused.value.code == "LOG_DEBUG_BASELINE_UNAVAILABLE"


def test_preview_apply_restore_comparisons_refuse_changes_to_source_directory_retention_or_count():
    original = LogDebugBaseline.from_native("hosting", NATIVE).snapshot()
    applied = LogDebugBaseline.from_native("hosting", {**NATIVE, "logLevel": "FINE"})
    assert applied.matches(original, "FINE")
    for change in (
        {"logLevel": "DEBUG"},
        {"logDir": "D:/other/" + PRIVATE},
        {"maxLogFileAge": 90},
        {"maxErrorReportsCount": 10},
    ):
        observed = LogDebugBaseline.from_native("hosting", {**NATIVE, "logLevel": "FINE", **change})
        assert not observed.matches(original, "FINE")
    assert not LogDebugBaseline.from_native("another-server", {**NATIVE, "logLevel": "FINE"}).matches(
        original, "FINE"
    )
    restored = LogDebugBaseline.from_native("hosting", NATIVE)
    assert restored.matches(original, original.previous_level)
    assert applied.native_fields(original.previous_level)["logLevel"] == "OFF"


def test_private_unc_directory_is_preserved_by_pure_parsing_without_filesystem_access():
    directory = "\\\\server\\logs\\" + PRIVATE
    baseline = LogDebugBaseline.from_native("Portal", {**NATIVE, "logDir": directory})
    assert baseline.native_fields("FINE")["logDir"] == directory
    assert PRIVATE not in baseline.model_dump_json()


def test_snapshot_enforces_source_specific_limit_and_unknown_recovery_fields_are_refused():
    original = LogDebugBaseline.from_native("Portal", NATIVE).snapshot().model_dump()
    for changes in (
        {"source": "hosting"},
        {"max_error_reports_count": 0},
        {"log_dir": DIRECTORY},
        {"log_dir_digest": "invalid"},
        {"max_log_file_age_days": True},
    ):
        with pytest.raises(ValidationError):
            LogDebugSnapshot.model_validate({**original, **changes})


def test_unrecognized_native_edit_level_is_refused_without_revealing_private_directory():
    baseline = LogDebugBaseline.from_native("Portal", NATIVE)
    with pytest.raises(OperationsError) as refused:
        baseline.native_fields("unsupported")
    assert refused.value.code == "LOG_DEBUG_INVALID_LEVEL" and PRIVATE not in str(refused.value)
