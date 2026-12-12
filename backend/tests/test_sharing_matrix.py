"""Sharing matrix: rows run concurrently (bounded) and reuse the title from the item read."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from app.clients.sharing import SharingError
from app.content.models import ItemSharingReport, VisibleItemGroup
from app.content.sharing_matrix import MAX_ITEMS, SharingMatrixService

NOW = datetime(2026, 11, 15, tzinfo=UTC)
A, B, C, D = (value * 32 for value in "abcd")
GROUP = "e" * 32


class StubSharing:
    """ItemSharingService stand-in: one slow read per item, title included."""

    def __init__(self, delay: float = 0.0, failing: set[str] | None = None):
        self.delay = delay
        self.failing = failing or set()
        self.in_flight = 0
        self.max_in_flight = 0

    async def read(self, item_id: str) -> ItemSharingReport:
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(self.delay)
            if item_id in self.failing:
                raise SharingError("UNAVAILABLE", "Synthetic read failure.", 502)
            return ItemSharingReport(
                item_id=item_id,
                title=f"Title {item_id[:4]}",
                sharing="private",
                groups=[VisibleItemGroup(id=GROUP, title="Planning")],
                group_evidence="observed",
                groups_truncated=False,
                scope="synthetic",
                checked_at=NOW,
                limitations=("Synthetic matrix fixture.",),
            )
        finally:
            self.in_flight -= 1


class StubContent:
    """ContentService stand-in: the matrix must never call item() for a title."""

    scope = "synthetic"

    def __init__(self):
        self.item_calls = 0

    async def item(self, item_id: str):
        self.item_calls += 1
        raise AssertionError("The matrix must reuse the title from the sharing read.")


def test_matrix_rows_run_concurrently_and_reuse_the_read_title():
    async def run():
        sharing = StubSharing(delay=0.2)
        content = StubContent()
        service = SharingMatrixService(content, sharing)  # type: ignore[arg-type]
        started = asyncio.get_running_loop().time()
        report = await service.inspect([A, B, C, D])
        elapsed = asyncio.get_running_loop().time() - started
        # Four 0.2 s reads finished well inside the 0.8 s a sequential loop would need.
        assert elapsed < 0.6, elapsed
        assert sharing.max_in_flight > 1
        assert content.item_calls == 0
        assert [row.item_id for row in report.rows] == [A, B, C, D]
        assert [row.title for row in report.rows] == ["Title aaaa", "Title bbbb", "Title cccc", "Title dddd"]
        assert report.items_observed == 4 and report.items_unavailable == 0
        assert [column.key for column in report.columns] == ["public", "org", "private", f"group:{GROUP}"]
        assert all(row.cells[f"group:{GROUP}"] == "observed" for row in report.rows)

    asyncio.run(run())


def test_matrix_failed_row_is_unavailable_without_dropping_the_rest():
    async def run():
        sharing = StubSharing(failing={B})
        service = SharingMatrixService(StubContent(), sharing)  # type: ignore[arg-type]
        report = await service.inspect([A, B, C])
        assert [row.item_evidence for row in report.rows] == ["observed", "unavailable", "observed"]
        assert report.rows[1].title is None and report.rows[1].sharing is None
        assert report.rows[0].title == "Title aaaa" and report.rows[2].title == "Title cccc"
        assert report.items_observed == 2 and report.items_unavailable == 1

    asyncio.run(run())


def test_matrix_keeps_at_most_twenty_items():
    async def run():
        sharing = StubSharing()
        service = SharingMatrixService(SimpleNamespace(scope="synthetic"), sharing)  # type: ignore[arg-type]
        report = await service.inspect([(f"{index:032x}") for index in range(MAX_ITEMS + 5)])
        assert report.items_requested == MAX_ITEMS and len(report.rows) == MAX_ITEMS

    asyncio.run(run())
