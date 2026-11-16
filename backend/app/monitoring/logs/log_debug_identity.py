"""Private source fingerprints for future preview fencing and physical-target exclusion."""

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from json import dumps

from pydantic import BaseModel, ConfigDict, Field

from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_baseline import LogDebugBaseline
from app.monitoring.logs.log_debug_models import LogDebugSource
from app.monitoring.sources import ServerAdmissionWitness


def _digest(parts: tuple[str, ...]) -> str:
    # Length-delimited JSON avoids ambiguous joins; no private identifiers or URLs persist.
    return sha256(dumps(parts, ensure_ascii=True, separators=(",", ":")).encode("utf-8")).hexdigest()


class LogDebugSourceSnapshot(BaseModel):
    """Serialization-safe identity facts, not a source or mutation authorization.

    Aliases for the same configured native admin base have one physical key. A
    changed organization, registration or public base invalidates identity without
    releasing that physical exclusion. Future storage must enforce the lock.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: LogDebugSource
    physical_key: str = Field(pattern=r"^[0-9a-f]{64}$", repr=False)
    identity_digest: str = Field(pattern=r"^[0-9a-f]{64}$", repr=False)

    def matches_target(self, portal: TrustedTarget, server_admin: TrustedTarget | None = None) -> bool:
        """Pure final physical-target comparison; no source or native authority is conferred."""
        if self.source == "Portal":
            return server_admin is None and self.physical_key == _digest(
                (portal.base_url, "portal", portal.endpoint("portaladmin"))
            )
        return server_admin is not None and self.physical_key == _digest(
            (portal.base_url, "server", server_admin.base_url)
        )

    @classmethod
    def for_portal(cls, portal: TrustedTarget, organization_id: str) -> "LogDebugSourceSnapshot":
        native_base = portal.endpoint("portaladmin")
        return cls(
            source="Portal",
            physical_key=_digest((portal.base_url, "portal", native_base)),
            identity_digest=_digest((portal.base_url, "portal", native_base, organization_id)),
        )

    @classmethod
    def for_server(cls, portal: TrustedTarget, witness: ServerAdmissionWitness) -> "LogDebugSourceSnapshot":
        # Canonicalization only; never resolve or contact either configured address here.
        public = TrustedTarget(witness.public_url).base_url
        admin = TrustedTarget(witness.admin_url).base_url
        return cls(
            source=witness.source,
            physical_key=_digest((portal.base_url, "server", admin)),
            identity_digest=_digest(
                (portal.base_url, "server", admin, public, witness.organization_id, witness.registration_id)
            ),
        )


@dataclass(frozen=True, repr=False)
class LogDebugInspection:
    """Request-local baseline admitted through one original session and final identity fence.

    Never return this private object from an API or store its raw baseline. A fresh
    inspection and current grants/session/native write authority are still required
    before apply; only the two validated snapshots can supply durable facts.
    """

    baseline: LogDebugBaseline
    identity: LogDebugSourceSnapshot
    checked_at: datetime
