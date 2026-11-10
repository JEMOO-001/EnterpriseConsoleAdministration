"""Portal-reported federation validation for configured registrations only.

One fixed configured-Portal GET per eligible registration. Its result is Portal's reported
validation of that registration, which may involve Portal-side work: not Console-host
readiness, Server health, current or atomic identity, nor a cause. A status is admitted only
when the response names the requested registration and the same configured administrative
site. Native messages, addresses and every other field are dropped. Health stays unknown.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from app.inventory.models import Availability, CatalogResult, InventoryResource, Observation
from app.inventory.registry import InventoryTarget
from app.inventory.run import CollectionRun, InspectionLimit

TEMPLATE = "portaladmin/federation/servers/{serverId}/validate"
# The documented 11.4 statuses. Other values, spellings and cases are never labels.
STATUSES = ("success", "success with warnings", "failure", "undetermined")
# Rows examined for registration-ID conflicts; larger listings withhold all validation.
SCAN_ROWS = 256
# Limits validation's own pass inside the collection deadline. Server enrichment keeps only a
# chance at the remaining budget: earlier work or the outer deadline can still exhaust it.
VALIDATION_SECONDS = 30

PENDING = "Not inspected, or did not finish within this collection."
NO_TARGETS = "No Server targets are configured on the Console backend; validation was not requested."
LISTING = "Not attempted: the federation registration list was unavailable."
SCAN = (
    "Not attempted: Portal reported more than 256 registrations. An unseen duplicate ID could "
    "contradict any selected registration, so no validation was requested."
)
SCAN_LIMIT = "Federation validation was withheld because Portal reported more than 256 registrations."
BOUND_LIMIT = (
    "Federation validation is limited to 30 seconds per inspection; remaining configured "
    "registrations were not validated."
)
NO_MATCH = (
    "No selected reported registration matched a configured Server target with an unambiguous "
    "ID; validation was not requested. This does not establish that no configured Server is "
    "federated."
)
INCOMPLETE_SELECTION = "The selected registration list was incomplete."
UNFINISHED = "The validation pass did not finish within this collection."
REPORTED = "A retained status is Portal's report, not a success, health or availability verdict."
SCOPE = (
    "Portal-side validation as reported by Portal for this registration. Not Console-host "
    "readiness, Server health, service availability, current identity or a cause."
)
ROW = (
    "Portal reported this validation result. It is separate from the Console-host readiness "
    "check and establishes no root cause or effective availability."
)
WITHHELD_ROW = "Portal responded, but no validation status was admitted for this registration."

NOT_STARTED = "Not started within this collection"
NOT_STARTED_REQUESTS = "Not started: the inspection request bound was reached"
NOT_STARTED_BOUND = "Not started: the 30-second validation bound was reached"
NOT_STARTED_STATES = (NOT_STARTED, NOT_STARTED_REQUESTS, NOT_STARTED_BOUND)
ATTEMPTED = (
    "Console read attempted; no completed response. Whether Portal began its own check is not established."
)
STOPPED = (
    "Console read attempted; the Console stopped waiting at the 30-second validation bound. "
    "Whether Portal began its own check is not established; if it did, it may still be working."
)
ENDED = "Console read ended without usable validation evidence"
RESPONDED = "Console read returned a response"

NOT_ESTABLISHED = "Not established"
MATCHED = "Matched the requested registration and configured administrative site"
ID_WITHHELD = "Withheld: Portal did not report the requested registration ID"
ADDRESS_WITHHELD = "Withheld: Portal did not associate this result with the configured administrative site"
STATUS_WITHHELD = "Withheld (response association not established)"
STATUS_UNKNOWN = "Unknown (missing or unsupported value)"
STATUS_NO_RESPONSE = "Unknown (no usable response)"


def admit(body: dict, identifier: str, configured: InventoryTarget) -> tuple[str, str, str | None]:
    """Association fact, status fact and failure code. Only an allowlisted status is echoed."""
    reported = body.get("serverId")
    if type(reported) is not str or reported != identifier:
        return ID_WITHHELD, STATUS_WITHHELD, "VALIDATION_IDENTITY"
    if not configured.reported_admin(body.get("adminUrl")):
        return ADDRESS_WITHHELD, STATUS_WITHHELD, "VALIDATION_ADDRESS"
    status = body.get("status")
    if type(status) is str and status in STATUSES:
        return MATCHED, status, None
    return MATCHED, STATUS_UNKNOWN, "VALIDATION_STATUS"


@dataclass(frozen=True)
class Candidate:
    """A selected registration with a unique scanned ID and a configured Server match."""

    identifier: str
    name: str
    configured: InventoryTarget


@dataclass(frozen=True)
class Selection:
    """Counts over the selected registrations only; omitted rows are never described."""

    unconfigured: int
    ambiguous: int
    complete: bool


@dataclass
class _Row:
    resource: InventoryResource
    candidate: Candidate
    state: str = NOT_STARTED
    admitted: bool = False


class FederationValidation:
    """Fixed per-registration Portal reads with one coverage catalog and explicit attempt states."""

    def __init__(self, run: CollectionRun):
        self._run = run
        self._catalog: CatalogResult | None = None
        self._rows: list[_Row] = []

    def pending(self) -> CatalogResult:
        """Register honest uninspected coverage before any bound can interrupt the collection."""
        self._catalog = self._run.catalog(
            "federation_validation", "Portal", self._note("limited", PENDING), 0, False
        )
        return self._catalog

    def withhold(self, availability: Availability, message: str) -> None:
        """No eligible scope: record why, without requests, and never as complete coverage."""
        catalog = self._require()
        catalog.observation = self._note(availability, message)
        catalog.count, catalog.complete = 0, False

    async def collect(self, candidates: list[Candidate], selection: Selection) -> None:
        catalog = self._require()
        if not candidates:
            notes = [NO_MATCH, *self._counts(selection)]
            if not selection.complete:
                notes.append(INCOMPLETE_SELECTION)
            self.withhold("limited", " ".join(notes))
            return
        started = datetime.now(UTC)
        settled = False
        try:
            for candidate in candidates:
                self._register(candidate)
            scope = asyncio.timeout(VALIDATION_SECONDS)
            try:
                async with scope:
                    for row in self._rows:
                        await self._read(row)
            except TimeoutError:
                # Only this pass's own deadline is handled; an outer deadline or cancellation
                # propagates unchanged.
                if not scope.expired():
                    raise
                for row in self._rows:
                    if row.state == ATTEMPTED:
                        self._stopped(row)
                    elif row.state == NOT_STARTED:
                        self._state(row, NOT_STARTED_BOUND)
                self._run.limit(BOUND_LIMIT)
            settled = True
        finally:
            # No awaits: recomputed from retained rows even when a bound interrupted the pass.
            self._summarize(catalog, started, len(candidates), selection, settled)

    def _register(self, candidate: Candidate) -> None:
        resource = InventoryResource(
            key=f"federation-validation:{candidate.identifier}",
            category="federation_validation",
            name=candidate.name,
            target=candidate.configured.key,
            facts={
                "Federation ID": candidate.identifier,
                "Configured target": candidate.configured.key,
                "Validation read": NOT_STARTED,
                "Response association": NOT_ESTABLISHED,
                "Reported validation status": NOT_ESTABLISHED,
                "Native messages": "Not retained by the Console",
                "Scope": SCOPE,
            },
            observations=[self._note("limited", PENDING)],
        )
        self._run.add(resource)
        self._rows.append(_Row(resource, candidate))

    async def _read(self, row: _Row) -> None:
        self._state(row, ATTEMPTED)
        try:
            body, observed = await self._run.read(
                ("portaladmin", "federation", "servers", row.candidate.identifier, "validate"), TEMPLATE
            )
        except InspectionLimit:
            # Raised by admission before any request exists.
            self._state(row, NOT_STARTED_REQUESTS)
            raise
        facts = row.resource.facts
        if body is None:
            row.state = facts["Validation read"] = ENDED
            facts["Reported validation status"] = STATUS_NO_RESPONSE
            row.resource.observations = [observed]
            return
        association, status, failure = admit(body, row.candidate.identifier, row.candidate.configured)
        row.state = facts["Validation read"] = RESPONDED
        facts["Response association"], facts["Reported validation status"] = association, status
        row.admitted = failure is None
        row.resource.observations = [
            observed.model_copy(
                update={
                    "availability": "observed" if row.admitted else "limited",
                    "failure": failure,
                    "message": ROW if row.admitted else WITHHELD_ROW,
                }
            )
        ]

    def _state(self, row: _Row, state: str) -> None:
        row.state = row.resource.facts["Validation read"] = state
        row.resource.observations = [self._note("limited", state if state.endswith(".") else f"{state}.")]

    def _stopped(self, row: _Row) -> None:
        self._state(row, STOPPED)
        row.resource.observations[0].failure = "VALIDATION_BOUND"

    def _summarize(
        self, catalog: CatalogResult, started: datetime, eligible: int, selection: Selection, settled: bool
    ) -> None:
        # State counts describe retained rows only; an eligible row the resource bound kept out
        # of the report was never inspected and is counted as omitted, not as any outcome.
        retained = sum(row.admitted for row in self._rows)
        not_started = sum(row.state in NOT_STARTED_STATES for row in self._rows)
        unresolved = len(self._rows) - retained - not_started
        notes = [
            f"Eligible configured registrations: {eligible}.",
            f"Eligible rows retained in this report: {len(self._rows)}.",
            f"Eligible rows not retained and not inspected: {eligible - len(self._rows)}.",
            f"Reported status retained: {retained}.",
            f"Retained rows not started: {not_started}.",
            f"Retained rows read without an admitted status: {unresolved}.",
            *self._counts(selection),
            REPORTED,
        ]
        if not selection.complete:
            notes.append(INCOMPLETE_SELECTION)
        if not settled:
            notes.append(UNFINISHED)
        complete = settled and selection.complete and len(self._rows) == eligible == retained
        responded = len(self._rows) == eligible and all(row.state == RESPONDED for row in self._rows)
        catalog.observation = Observation(
            source=TEMPLATE,
            checked_at=started,
            availability="observed" if settled and responded else "limited",
            message=" ".join(notes),
        )
        catalog.count, catalog.complete = retained, complete

    @staticmethod
    def _counts(selection: Selection) -> list[str]:
        return [
            f"Selected but not configured (outside validation scope): {selection.unconfigured}.",
            f"Selected configured with an ambiguous ID (not validated): {selection.ambiguous}.",
        ]

    def _require(self) -> CatalogResult:
        return self._catalog or self.pending()

    @staticmethod
    def _note(availability: Availability, message: str) -> Observation:
        return Observation(
            source=TEMPLATE, checked_at=datetime.now(UTC), availability=availability, message=message
        )
