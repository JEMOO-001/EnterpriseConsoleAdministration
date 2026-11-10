"""Backend-only restoration configuration, separate from interactive and collector credentials."""

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.monitoring.log_debug_models import LogDebugSource


class ConfiguredLogDebugRecovery(BaseModel):
    """Explicit permission to recover existing logging duties on selected sources only.

    Configuration supplies no native permission proof and enables no new FINE action.
    Never serialize this object into storage, API responses, traces or browser caches.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)
    token: SecretStr = Field(repr=False, exclude=True)
    expires_at: AwareDatetime = Field(repr=False, exclude=True)
    sources: tuple[LogDebugSource, ...] = Field(min_length=1, max_length=51, repr=False, exclude=True)

    @field_validator("username")
    @classmethod
    def exact_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("Recovery requires an exact printable backend account.")
        return value

    @field_validator("token")
    @classmethod
    def bounded_token(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not 1 <= len(raw) <= 4096 or any(not 33 <= ord(char) <= 126 for char in raw):
            raise ValueError("Recovery credential has an invalid format.")
        return value

    @field_validator("sources")
    @classmethod
    def unique_sources(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("Recovery requires unique exact source aliases.")
        return value
