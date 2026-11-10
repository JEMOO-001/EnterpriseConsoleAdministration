"""Configured IIS application pool state and recycle counts; no discovery, baseline or pool action."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from pydantic import TypeAdapter, ValidationError

from .models import (
    MAX_IIS_POOL_LABEL,
    MAX_IIS_POOLS,
    U32_MAX,
    IisPoolMeasurement,
    IisPoolRecycleObservation,
    IisPoolStateObservation,
    IisPoolTelemetry,
    IssueCode,
    OpaqueResourceId,
    iis_pool_completeness,
    issues,
)
from .native_iis_pools import (
    CounterFault,
    IisPoolDriver,
    NativeIisPoolDriver,
    PoolBatch,
    PoolCounters,
    valid_selector,
)

# Console policy for the APP_POOL_WAS state code, corroborated by IBM's IIS agent reference and
# windows_exporter; native acceptance on the target is pending. Other codes stay unknown.
POOL_STATES = {
    1: "uninitialized",
    2: "initialized",
    3: "running",
    4: "disabling",
    5: "disabled",
    6: "shutdown_pending",
    7: "delete_pending",
}
_FAULTS = {
    CounterFault.UNAVAILABLE: IssueCode.SOURCE_UNAVAILABLE,
    CounterFault.NOT_REPORTED: IssueCode.IIS_POOL_NOT_REPORTED,
    CounterFault.UNSUPPORTED: IssueCode.IIS_POOL_COUNTER_UNSUPPORTED,
    CounterFault.AMBIGUOUS: IssueCode.IIS_POOL_INSTANCE_AMBIGUOUS,
    CounterFault.AMBIGUITY_UNVERIFIED: IssueCode.IIS_POOL_AMBIGUITY_UNVERIFIED,
}


def _opaque_alias(value: str) -> bool:
    # The validation error embeds its input, so only a boolean leaves this helper.
    try:
        TypeAdapter(OpaqueResourceId).validate_python(value, strict=True)
    except ValidationError:
        return False
    return True


def _display_label(value: object) -> bool:
    return (
        type(value) is str
        and 1 <= len(value) <= MAX_IIS_POOL_LABEL
        and value.isprintable()
        and value == value.strip()
    )


@dataclass(frozen=True)
class IisPoolSource:
    """An opaque alias and a configured display label for one backend-only local pool name.

    The label is exported and shown as written; operators must not put secrets in it.
    """

    resource_id: str
    label: str
    pool: str = field(repr=False)

    def __post_init__(self) -> None:
        # Exactly str values; errors are fixed and never echo the configured text.
        if type(self.resource_id) is not str or not _opaque_alias(self.resource_id):
            raise ValueError("A configured opaque application pool alias is required.")
        if not _display_label(self.label):
            raise ValueError("A printable configured application pool label is required.")
        if not valid_selector(self.pool):
            raise ValueError("A configured literal local application pool name is required.")


class IisPoolReader:
    """One native collection per read; the two counters of each pool fail independently."""

    def __init__(
        self,
        sources: tuple[IisPoolSource, ...],
        driver: IisPoolDriver | None = None,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        if (
            not isinstance(sources, tuple)
            or not 1 <= len(sources) <= MAX_IIS_POOLS
            or not all(isinstance(source, IisPoolSource) for source in sources)
            or len({source.resource_id for source in sources}) != len(sources)
            # Labels are display text only: exactly distinct, never folded or used for selection.
            or len({source.label for source in sources}) != len(sources)
            # Native selectors are ASCII and casefold distinct, so two never name one instance.
            or len({source.pool.casefold() for source in sources}) != len(sources)
        ):
            raise ValueError("One to eight distinct configured application pools are allowed.")
        self._sources = sources
        self._driver = driver or NativeIisPoolDriver()
        self._clock = clock

    @property
    def resource_ids(self) -> frozenset[str]:
        return frozenset(source.resource_id for source in self._sources)

    def read(self) -> IisPoolTelemetry:
        checked_at = self._clock()
        return IisPoolTelemetry(checked_at=checked_at, pools=self._pools())

    def _pools(self) -> tuple[IisPoolMeasurement, ...]:
        if not self._driver.supported:
            return self._all(IssueCode.PLATFORM_UNSUPPORTED)
        try:
            batch = self._driver.sample(tuple(source.pool for source in self._sources))
        except Exception:
            return self._all(IssueCode.SOURCE_UNAVAILABLE)
        if (
            not isinstance(batch, PoolBatch)
            or not isinstance(batch.pools, tuple)
            or len(batch.pools) != len(self._sources)
            or not all(isinstance(entry, PoolCounters) for entry in batch.pools)
        ):
            return self._all(IssueCode.INVALID_IIS_POOL_SAMPLE)
        return tuple(
            self._pool(source, entry.state, entry.recycles)
            for source, entry in zip(self._sources, batch.pools, strict=True)
        )

    def _all(self, code: IssueCode) -> tuple[IisPoolMeasurement, ...]:
        return tuple(self._measurement(source, code, code) for source in self._sources)

    @staticmethod
    def _code(raw: object) -> IssueCode | int:
        if isinstance(raw, CounterFault):
            return _FAULTS[raw]
        # A strict unsigned 32-bit FirstValue; bool, negative and wider values are invalid.
        if type(raw) is not int or not 0 <= raw <= U32_MAX:
            return IssueCode.INVALID_IIS_POOL_SAMPLE
        return raw

    def _pool(self, source: IisPoolSource, state: object, recycles: object) -> IisPoolMeasurement:
        state_value, recycle_value = self._code(state), self._code(recycles)
        if IssueCode.IIS_POOL_INSTANCE_AMBIGUOUS in (state_value, recycle_value):
            # A duplicate instance on either counter withholds both facts.
            ambiguous = IssueCode.IIS_POOL_INSTANCE_AMBIGUOUS
            return self._measurement(source, ambiguous, ambiguous)
        if type(state_value) is int:
            state_value = POOL_STATES.get(state_value, IssueCode.IIS_POOL_STATE_UNRECOGNIZED)
        return self._measurement(source, state_value, recycle_value)

    @staticmethod
    def _measurement(
        source: IisPoolSource, state: str | IssueCode, recycles: int | IssueCode
    ) -> IisPoolMeasurement:
        state_item = (
            IisPoolStateObservation(completeness="unavailable", state="unknown", issues=issues(state))
            if isinstance(state, IssueCode)
            else IisPoolStateObservation(completeness="complete", state=state)
        )
        recycle_item = (
            IisPoolRecycleObservation(completeness="unavailable", issues=issues(recycles))
            if isinstance(recycles, IssueCode)
            else IisPoolRecycleObservation(completeness="complete", recycles=recycles)
        )
        return IisPoolMeasurement(
            resource_id=source.resource_id,
            label=source.label,
            completeness=iis_pool_completeness(state_item, recycle_item),
            state=state_item,
            recycles=recycle_item,
        )
