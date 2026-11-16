"""Private native settings preservation for a governed logging preview and restoration."""

from hashlib import sha256
from pathlib import PureWindowsPath

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.monitoring.logs.log_debug_models import LogDebugSource
from app.monitoring.logs.log_settings_models import LogLevel, SettingInteger
from app.operations.policy import OperationsError


class LogDebugSnapshot(BaseModel):
    """Persistable recovery facts; the native directory itself is never retained."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: LogDebugSource
    previous_level: LogLevel
    log_dir_digest: str = Field(pattern=r"^[0-9a-f]{64}$", repr=False)
    max_log_file_age_days: SettingInteger
    max_error_reports_count: SettingInteger | None = None

    @model_validator(mode="after")
    def source_specific_limit(self) -> "LogDebugSnapshot":
        if (self.source == "Portal") != (self.max_error_reports_count is None):
            raise ValueError("Recovery facts require a source-specific error-report limit.")
        return self


class LogDebugBaseline(BaseModel):
    """Request-local private fields, captured only from an admitted native settings read.

    This object supplies no source/session/Console/native authority. Its path is
    excluded from repr and serialization; persist snapshot() instead. Fetch a fresh
    baseline and compare every preserved field before apply/recovery.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: LogDebugSource
    level: LogLevel
    log_dir: str = Field(min_length=1, max_length=4096, repr=False, exclude=True, strict=True)
    max_log_file_age_days: SettingInteger
    max_error_reports_count: SettingInteger | None = None

    @field_validator("log_dir")
    @classmethod
    def absolute_windows_directory(cls, value: str) -> str:
        # Pure parsing only: never inspect the Console or native machine filesystem.
        path = PureWindowsPath(value)
        if (
            not value.isprintable()
            or value != value.strip()
            or not path.is_absolute()
            or any(part in (".", "..") for part in value.replace("\\", "/").split("/"))
        ):
            raise ValueError("An absolute native Windows log directory is required.")
        return value

    @model_validator(mode="after")
    def source_specific_limit(self) -> "LogDebugBaseline":
        if (self.source == "Portal") != (self.max_error_reports_count is None):
            raise ValueError("Native settings require a source-specific error-report limit.")
        return self

    @classmethod
    def from_native(cls, source: str, settings: object) -> "LogDebugBaseline":
        try:
            if not isinstance(settings, dict):
                raise ValueError("Native settings unavailable.")
            return cls(
                source=source,
                level=settings.get("logLevel"),
                log_dir=settings.get("logDir"),
                max_log_file_age_days=settings.get("maxLogFileAge"),
                max_error_reports_count=None if source == "Portal" else settings.get("maxErrorReportsCount"),
            )
        except ValueError:
            raise OperationsError(
                503,
                "LOG_DEBUG_BASELINE_UNAVAILABLE",
                "Complete valid native logging settings are required before preview or recovery.",
            ) from None

    def snapshot(self) -> LogDebugSnapshot:
        return LogDebugSnapshot(
            source=self.source,
            previous_level=self.level,
            log_dir_digest=sha256(self.log_dir.encode("utf-8")).hexdigest(),
            max_log_file_age_days=self.max_log_file_age_days,
            max_error_reports_count=self.max_error_reports_count,
        )

    def matches(self, snapshot: LogDebugSnapshot, expected_level: LogLevel) -> bool:
        current = self.snapshot()
        return (
            self.level == expected_level
            and current.source == snapshot.source
            and current.log_dir_digest == snapshot.log_dir_digest
            and current.max_log_file_age_days == snapshot.max_log_file_age_days
            and current.max_error_reports_count == snapshot.max_error_reports_count
        )

    def native_fields(self, level: LogLevel) -> dict[str, str | int]:
        """Preserve every supported setting explicitly; only the level may change.

        Internal transport data only, never an API response, trace or snapshot.
        The native transport must still add its own fixed format/body credential.
        """
        if level not in ("OFF", "SEVERE", "WARNING", "INFO", "FINE", "VERBOSE", "DEBUG"):
            raise OperationsError(422, "LOG_DEBUG_INVALID_LEVEL", "Choose a recognized native logging level.")
        fields: dict[str, str | int] = {
            "logLevel": level,
            "logDir": self.log_dir,
            "maxLogFileAge": self.max_log_file_age_days,
        }
        if self.source != "Portal":
            count = self.max_error_reports_count
            if count is None:
                raise OperationsError(
                    503, "LOG_DEBUG_BASELINE_UNAVAILABLE", "Complete native logging settings are required."
                )
            fields["maxErrorReportsCount"] = count
        return fields
