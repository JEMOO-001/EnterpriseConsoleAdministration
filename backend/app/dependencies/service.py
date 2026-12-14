import asyncio
import logging
from collections import deque
from datetime import UTC, datetime
from hashlib import sha256

from app.clients.sharing import SharingError
from app.content.models import (
    DependencyEdge,
    DependencyNode,
    DependencyReport,
    ItemDetail,
    ReferenceCoverage,
)
from app.content.service import ContentService
from app.dependencies.probe_service import ServiceAddressProbe
from app.dependencies.sharing import review_sharing

log = logging.getLogger("enterprise_console.dependencies")


class DependencyService:
    MAX_NODES = 25
    MAX_EDGES = 80
    INSPECTION_SECONDS = 20

    def __init__(
        self,
        content: ContentService,
        gate: asyncio.Semaphore | None = None,
        probe: ServiceAddressProbe | None = None,
    ):
        self._content = content
        self._gate = gate or asyncio.Semaphore(4)
        # Without a probe, URL nodes stay unverified exactly as before:
        # the probe is an optional, credential-free check, not a new
        # requirement on every inspection.
        self._probe = probe

    async def _load_all(self, nodes: list[DependencyNode]) -> list[ItemDetail | None]:
        """Load one level; an ended session cancels sibling reads instead of leaving them running."""
        try:
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(self._load(node)) for node in nodes]
        except BaseExceptionGroup as failure:
            raise failure.exceptions[0] from None
        return [task.result() for task in tasks]

    async def _load(self, node: DependencyNode) -> ItemDetail | None:
        # PortalAuthenticationError is not a SharingError: it propagates as a 401, never as a missing node.
        try:
            detail = await self._content.detail(node.target)
            node.item = detail.item
            node.state = "observed"
            node.data_status = detail.data_status
            node.message = "Item metadata was observed; service access was not tested."
            if detail.data_status in ("unsupported", "unavailable"):
                node.message = detail.notes[-1]
            return detail
        except SharingError as error:
            node.state = "unavailable"
            node.message = error.message
            return None

    async def inspect(self, item_id: str, max_depth: int = 3) -> DependencyReport:
        nodes = {item_id: DependencyNode(key=item_id, kind="item", target=item_id, depth=0)}
        edges: list[DependencyEdge] = []
        warnings: list[str] = []
        truncated = False
        frontier = [item_id]
        deadline = asyncio.timeout(self.INSPECTION_SECONDS)
        try:
            async with deadline, self._gate:
                while frontier:
                    details = await self._load_all([nodes[key] for key in frontier])
                    following = []
                    for parent, detail in zip(frontier, details, strict=True):
                        if detail is None:
                            continue
                        warnings.extend(detail.notes[1:])
                        depth = nodes[parent].depth
                        for reference in detail.references:
                            if len(edges) >= self.MAX_EDGES:
                                truncated = True
                                continue
                            key = (
                                reference.target
                                if reference.kind == "item"
                                else "url:" + sha256(reference.target.encode()).hexdigest()[:20]
                            )
                            if key not in nodes:
                                if depth >= max_depth or len(nodes) >= self.MAX_NODES:
                                    truncated = True
                                    continue
                                node = DependencyNode(
                                    key=key, kind=reference.kind, target=reference.target, depth=depth + 1
                                )
                                if reference.kind == "url":
                                    node.message = "Referenced service or external Portal URL; checked with the service probe when one is wired in, otherwise not contacted by this inspection."
                                else:
                                    following.append(key)
                                nodes[key] = node
                            edges.append(DependencyEdge(source=parent, target=key, path=reference.path))
                    frontier = following
                # URL nodes with no matching Portal item are checked with
                # the credential-free probe, inside the same time budget:
                # a reachable external service answers Responding instead
                # of staying Not checked. Nodes the probe cannot check
                # stay unverified, with the reason in their message.
                await self._probe_urls(nodes)
        except TimeoutError:
            if not deadline.expired():
                raise
            truncated = True
            warnings.append("The inspection time budget ended. Remaining references are unverified.")
        if truncated:
            warnings.append("Inspection was bounded; this report is not a complete dependency index.")
        coverage = _coverage(list(nodes.values()), truncated)
        return DependencyReport(
            root_id=item_id,
            nodes=list(nodes.values()),
            edges=edges,
            truncated=truncated,
            warnings=list(dict.fromkeys(warnings)),
            scope=self._content.scope,
            checked_at=datetime.now(UTC),
            max_depth=max_depth,
            max_nodes=self.MAX_NODES,
            sharing_checks=review_sharing(list(nodes.values()), edges),
            coverage=coverage,
        )

    async def _probe_urls(self, nodes: dict[str, DependencyNode]) -> None:
        """Probe every URL node; a probe failure leaves the node unverified."""
        if self._probe is None:
            return
        targets = [node for node in nodes.values() if node.kind == "url"]
        if not targets:
            return
        gate = asyncio.Semaphore(4)
        try:
            async with asyncio.TaskGroup() as group:
                for node in targets:
                    group.create_task(self._probe_one(self._probe, node, gate))
        except BaseExceptionGroup as failure:
            raise failure.exceptions[0] from None

    async def _probe_one(
        self, probe: ServiceAddressProbe, node: DependencyNode, gate: asyncio.Semaphore
    ) -> None:
        async with gate:
            try:
                result = await probe.probe(node.target)
            except Exception:
                log.warning("Service address probe failed for %s", node.key)
                return
        if result.outcome == "responding":
            node.state = "observed"
            node.message = "Service address answered when checked."
        elif result.outcome == "blocked":
            node.state = "unavailable"
            node.message = result.reason
        else:
            node.message = result.reason

    @staticmethod
    def paths(report: DependencyReport) -> dict[str, list[str]]:
        paths = {report.root_id: [report.root_id]}
        adjacency: dict[str, list[str]] = {}
        for edge in report.edges:
            adjacency.setdefault(edge.source, []).append(edge.target)
        queue = deque([report.root_id])
        while queue:
            source = queue.popleft()
            for target in adjacency.get(source, []):
                if target not in paths:
                    paths[target] = [*paths[source], target]
                    queue.append(target)
        return paths


def _coverage(nodes: list[DependencyNode], truncated: bool) -> ReferenceCoverage:
    """Non-root references by inspection outcome.

    URL nodes with no matching Portal item are checked with the
    credential-free service probe when one is wired in; only ones the
    probe could not check stay unverified.
    """
    others = [node for node in nodes if node.depth > 0]
    inspected = sum(1 for node in others if node.state == "observed")
    unavailable = sum(1 for node in others if node.state == "unavailable")
    unverified = sum(1 for node in others if node.state == "unverified")
    return ReferenceCoverage(
        references=len(others),
        inspected=inspected,
        unavailable=unavailable,
        unverified=unverified,
        complete=not truncated and unavailable == 0 and unverified == 0,
    )
