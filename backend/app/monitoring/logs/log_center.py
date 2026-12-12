"""Route fixed log sources while preserving exact grants and current source identity."""

from collections.abc import Callable, Collection, Sequence

from pydantic import SecretStr

from app.core.clock import Clock
from app.monitoring.hosts.host_runtime import HostMetricRuntime, HostReadDenied
from app.monitoring.logs.console_logs import ConsoleLogReader
from app.monitoring.logs.iis_logs import IisLogProjector
from app.monitoring.logs.log_codes import parse_log_codes
from app.monitoring.logs.log_projection import group_logs
from app.monitoring.logs.log_source_identity import iis_source_selector
from app.monitoring.models import LogInspection, LogRequest, MonitoringSource
from app.monitoring.service import MonitoringService
from app.operations.records import Actor
from app.operations.trace_store import TraceRepository
from app.storage.database import Database


class LogCenterRuntime:
    def __init__(
        self,
        database: Database,
        traces: TraceRepository,
        remote_sources: Sequence[MonitoringSource],
        hosts: HostMetricRuntime | None,
        clock: Clock,
        *,
        retention_days: int,
        traces_per_actor: int,
    ):
        self._database, self._traces = database, traces
        self._remote_sources, self._hosts, self._clock = tuple(remote_sources), hosts, clock
        self._retention_days, self._traces_per_actor = retention_days, traces_per_actor

    def _iis_sources(
        self,
        actor: Actor,
        confirm: Callable[[], None],
        permitted_sources: Collection[str] | None = None,
    ) -> dict[str, str]:
        confirm()
        if self._hosts is None:
            return {}
        native_actor = self._hosts.actor(actor.portal, actor.username)
        visible = self._hosts.catalog(native_actor, confirm=confirm)
        selectors = {}
        for source in visible.sources:
            if permitted_sources is not None and source.key not in permitted_sources:
                continue
            # The exact runtime grant precedes this credential-bearing configuration lookup.
            connection = self._hosts.configuration(source.key)
            selectors[iis_source_selector(source.key, connection.base_url if connection else None)] = (
                source.key
            )
        confirm()
        return selectors

    def catalog(self, actor: Actor, *, confirm: Callable[[], None]) -> list[MonitoringSource]:
        result = list(self._remote_sources)
        result.append(
            MonitoringSource(
                key="Console",
                label="Private Console operation history",
                kind="console",
                usage_reports=False,
                trust="configured",
                live_tail=False,
            )
        )
        result.extend(
            MonitoringSource(
                key=selector,
                label=f"IIS snapshot · {source}",
                kind="iis",
                usage_reports=False,
                trust="configured",
                live_tail=False,
            )
            for selector, source in self._iis_sources(actor, confirm).items()
        )
        confirm()
        return result

    def iis_source(
        self,
        actor: Actor,
        selector: str,
        *,
        confirm: Callable[[], None],
        permitted_sources: Collection[str] | None = None,
    ) -> str:
        source = self._iis_sources(actor, confirm, permitted_sources).get(selector)
        if source is None:
            raise HostReadDenied(HostReadDenied.message)
        return source

    def confirm_source(
        self,
        actor: Actor,
        source: str,
        *,
        confirm: Callable[[], None],
        permitted_sources: Collection[str] | None = None,
    ) -> None:
        confirm()
        if source.startswith("IIS:") and source not in self._iis_sources(actor, confirm, permitted_sources):
            raise HostReadDenied(HostReadDenied.message)
        confirm()

    def iis_read_key(
        self,
        actor: Actor,
        selector: str,
        *,
        confirm: Callable[[], None],
        permitted_sources: Collection[str],
    ) -> SecretStr | None:
        """Transient collector fence, after both caller and runtime grants; never projected."""
        source = self.iis_source(actor, selector, confirm=confirm, permitted_sources=permitted_sources)
        connection = self._hosts.configuration(source)
        confirm()
        return connection.read_key if connection else None

    async def read(
        self,
        actor: Actor,
        query: LogRequest,
        remote: MonitoringService,
        *,
        confirm: Callable[[], None],
        exclude_trace_id: str | None = None,
        iis_source: str | None = None,
    ) -> LogInspection:
        confirm()
        selection = parse_log_codes(query.codes)
        if selection.canonical and (query.source == "Console" or query.source.startswith("IIS:")):
            raise ValueError("Native log code filters require a Portal or Server source.")
        if query.source == "Console":
            return await ConsoleLogReader(
                self._database,
                self._traces,
                actor,
                confirm,
                clock=self._clock,
                retention_days=self._retention_days,
                traces_per_actor=self._traces_per_actor,
                exclude_trace_id=exclude_trace_id,
            ).read(query)
        if not query.source.startswith("IIS:"):
            return await remote.logs(query)
        IisLogProjector.validate_query(query)
        permitted = {iis_source} if iis_source is not None else None
        source = self._iis_sources(actor, confirm, permitted).get(query.source)
        if source is None:
            raise HostReadDenied(HostReadDenied.message)

        def current_source() -> None:
            # Recheck after host admission waits and before each native contact/storage step.
            self.confirm_source(actor, query.source, confirm=confirm, permitted_sources=permitted)

        report = await self._hosts.read(
            source, self._hosts.actor(actor.portal, actor.username), confirm=current_source
        )
        self.confirm_source(actor, query.source, confirm=confirm, permitted_sources=permitted)
        result = IisLogProjector.project(report, query, query.source)
        inspection = LogInspection(
            checked_at=report.checked_at,
            from_time=query.from_time,
            to_time=query.to_time,
            scope="Private IIS agent snapshot for this exact signed-in Portal account.",
            result=result,
            patterns=group_logs(result.logs),
            interpretation=[
                "IIS diagnostics contain native HTTP, substatus and Win32 codes with fixed safe wording.",
                "Native IIS time-taken values are milliseconds; absent values remain unknown and actual zeros are retained.",
                "The current bounded configured files may omit historical events, including rotated or inaccessible files.",
                "This snapshot does not establish complete window coverage, unique request totals or source health.",
            ],
        )
        self.confirm_source(actor, query.source, confirm=confirm, permitted_sources=permitted)
        return inspection
