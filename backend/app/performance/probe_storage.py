"""Bounded allowlisted probe DTOs associated with an already admitted private trace."""

import json

from pydantic import ValidationError
from sqlalchemy import case, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.performance.probe_models import PROBE_OPERATIONS, PerformanceProbeResult
from app.storage.schema import performance_probe_results

MAX_PROBE_BYTES = 32_768


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate stored probe fields are unavailable.")
        result[key] = value
    return result


def _nonfinite(value: str) -> None:
    raise ValueError("Nonfinite stored probe values are unavailable.")


class ProbeStorage:
    """SQL and strict result validation; callers own ownership, locking and transactions."""

    @staticmethod
    def _bounded(payload: object) -> bool:
        if type(payload) is not str or len(payload) > MAX_PROBE_BYTES:
            return False
        try:
            return len(payload.encode("utf-8")) <= MAX_PROBE_BYTES
        except UnicodeError:
            return False

    @staticmethod
    def _validated(result: PerformanceProbeResult) -> PerformanceProbeResult:
        if not isinstance(result, PerformanceProbeResult):
            raise ValueError("A bounded fixed probe result is required.")
        try:
            # Frozen models may still be constructed or copied without validation.
            # Revalidate a field allowlist, including the nested phase DTOs.
            return PerformanceProbeResult.model_validate(result.model_dump(warnings=False), strict=True)
        except (ValidationError, ValueError, TypeError):
            raise ValueError("A bounded fixed probe result is required.") from None

    async def write(
        self, session: AsyncSession, trace_id: str, operation: str, result: PerformanceProbeResult
    ) -> None:
        validated = self._validated(result)
        if PROBE_OPERATIONS[validated.kind] != operation:
            raise ValueError("The fixed probe must match its recorded operation.")
        payload = validated.model_dump_json()
        if not self._bounded(payload):
            raise ValueError("The fixed probe exceeds its result storage limit.")
        await session.execute(insert(performance_probe_results).values(trace_id=trace_id, payload=payload))

    async def read(
        self, session: AsyncSession, trace_id: str, operation: str
    ) -> PerformanceProbeResult | None:
        if operation not in PROBE_OPERATIONS.values():
            return None
        # A corrupt large row is withheld in SQL before its text crosses the
        # storage boundary. The second check enforces the UTF-8 byte limit.
        bounded_payload = case(
            (
                func.length(performance_probe_results.c.payload) <= MAX_PROBE_BYTES,
                performance_probe_results.c.payload,
            ),
            else_=None,
        )
        payload = (
            await session.execute(
                select(bounded_payload).where(performance_probe_results.c.trace_id == trace_id)
            )
        ).scalar_one_or_none()
        if not self._bounded(payload):
            return None
        try:
            json.loads(payload, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
            result = PerformanceProbeResult.model_validate_json(payload, strict=True)
        except (ValidationError, ValueError, TypeError, RecursionError):
            return None
        return result if PROBE_OPERATIONS[result.kind] == operation else None
