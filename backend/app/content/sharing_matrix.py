"""Bounded, read-only items-by-audience sharing matrix from current visible evidence.

For each requested item the matrix shows the broad sharing level (public, organization,
private) and every group Portal reports as sharing that item, visible to the signed-in
operator. Only groups visible to the operator appear as columns; absent groups may be
hidden, so a `not_observed` cell never proves an item is unshared with that group. The
matrix never tests effective access and never performs a sharing change.
"""

import asyncio
from datetime import UTC, datetime

from app.clients.sharing import SharingError
from app.content.models import (
    SharingMatrixColumn,
    SharingMatrixReport,
    SharingMatrixRow,
    VisibleItemGroup,
)
from app.content.service import ContentService
from app.content.sharing import ItemSharingService

LIMITATIONS = (
    "Only groups visible to your signed-in account are reported; absent groups may be hidden. "
    "This is not a complete sharing ACL.",
    "The sharing level is the highest observed access level, not independent public and "
    "organization settings.",
    "These observations do not test another user's membership or effective item, service, query, "
    "edit or export access.",
    "Metadata and group sharing are separate observations and may change between reads.",
)

MAX_ITEMS = 20
# Cooperative budget for the whole matrix; remaining items are reported unavailable, never dropped.
READ_SECONDS = 60
# Rows run concurrently, bounded to the shared Portal gate's width so one matrix cannot
# starve interactive reads.
ROW_CONCURRENCY = 4


class SharingMatrixService:
    def __init__(self, content: ContentService, item_sharing: ItemSharingService):
        self._content = content
        self._item_sharing = item_sharing

    async def inspect(self, item_ids: list[str]) -> SharingMatrixReport:
        requested = list(dict.fromkeys(item_ids))[:MAX_ITEMS]
        # Rows are independent Portal reads: run them concurrently, bounded to the gate
        # width, and keep each result in request order. A row that never finishes inside
        # the budget is reported unavailable, never dropped.
        results: list[tuple[SharingMatrixRow, list[VisibleItemGroup]] | None] = [None] * len(requested)
        semaphore = asyncio.Semaphore(ROW_CONCURRENCY)
        deadline = asyncio.timeout(READ_SECONDS)
        try:
            async with deadline:
                async with asyncio.TaskGroup() as tasks:
                    for index, item_id in enumerate(requested):
                        tasks.create_task(self._bounded_row(index, item_id, semaphore, results))
        except TimeoutError:
            if not deadline.expired():
                raise
        rows: list[SharingMatrixRow] = []
        row_groups: list[list[VisibleItemGroup]] = []
        observed_groups: dict[str, str] = {}
        groups_truncated = False
        for index, item_id in enumerate(requested):
            result = results[index]
            if result is None:
                rows.append(_unavailable_row(item_id))
                row_groups.append([])
                continue
            row, groups = result
            rows.append(row)
            row_groups.append(groups)
            if row.groups_truncated:
                groups_truncated = True
            for group in groups:
                observed_groups.setdefault(group.id, group.title)
        columns = [
            SharingMatrixColumn(key="public", label="Public", kind="audience"),
            SharingMatrixColumn(key="org", label="Organization", kind="audience"),
            SharingMatrixColumn(key="private", label="Private", kind="audience"),
            *[
                SharingMatrixColumn(key=f"group:{group_id}", label=title, kind="group", group_id=group_id)
                for group_id, title in sorted(
                    observed_groups.items(), key=lambda pair: (pair[1].casefold(), pair[0])
                )
            ],
        ]
        for row, groups in zip(rows, row_groups, strict=True):
            row.cells = _cells(row, {group.id for group in groups}, [column.key for column in columns])
        return SharingMatrixReport(
            columns=columns,
            rows=rows,
            items_requested=len(requested),
            items_observed=sum(1 for row in rows if row.item_evidence == "observed"),
            items_unavailable=sum(1 for row in rows if row.item_evidence == "unavailable"),
            groups_truncated=groups_truncated,
            scope=self._content.scope,
            checked_at=datetime.now(UTC),
            limitations=LIMITATIONS,
        )

    async def _bounded_row(
        self,
        index: int,
        item_id: str,
        semaphore: asyncio.Semaphore,
        results: list[tuple[SharingMatrixRow, list[VisibleItemGroup]] | None],
    ) -> None:
        async with semaphore:
            results[index] = await self._row(item_id)

    async def _row(self, item_id: str) -> tuple[SharingMatrixRow, list[VisibleItemGroup]]:
        try:
            report = await self._item_sharing.read(item_id)
        except SharingError:
            return _unavailable_row(item_id), []
        # The title comes from the same item read that produced the sharing evidence;
        # a second item fetch per row was the third Portal call in every row.
        return SharingMatrixRow(
            item_id=report.item_id,
            title=report.title,
            sharing=report.sharing,
            item_evidence="observed",
            group_evidence=report.group_evidence,
            groups_truncated=report.groups_truncated,
            cells={},
        ), report.groups


def _unavailable_row(item_id: str) -> SharingMatrixRow:
    return SharingMatrixRow(
        item_id=item_id,
        title=None,
        sharing=None,
        item_evidence="unavailable",
        group_evidence="unavailable",
        groups_truncated=False,
        cells={},
    )


def _cells(row: SharingMatrixRow, group_ids: set[str], keys: list[str]) -> dict[str, str]:
    if row.item_evidence == "unavailable":
        return {key: "unavailable" for key in keys}
    cells: dict[str, str] = {}
    for key in keys:
        if key == "public":
            cells[key] = "observed" if row.sharing == "public" else "not_observed"
        elif key == "org":
            cells[key] = "observed" if row.sharing in ("public", "org") else "not_observed"
        elif key == "private":
            cells[key] = "observed" if row.sharing == "private" else "not_observed"
        elif row.group_evidence == "unavailable":
            cells[key] = "unavailable"
        else:
            cells[key] = "observed" if key.removeprefix("group:") in group_ids else "not_observed"
    return cells
