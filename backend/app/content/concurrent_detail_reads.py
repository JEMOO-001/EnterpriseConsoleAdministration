"""Coalesce overlapping item reads for the same verified Portal session."""

import asyncio
from collections.abc import Awaitable, Callable

from app.content.models import ItemDetail

type LoadItemDetail = Callable[[str], Awaitable[ItemDetail]]
type ReadItemDetail = Callable[[str, LoadItemDetail], Awaitable[ItemDetail]]


class ConcurrentDetailReads:
    MAX_PENDING = 64

    def __init__(self) -> None:
        self._pending: dict[tuple[str, str], asyncio.Future[ItemDetail | None]] = {}

    async def read(
        self,
        session_reference: Callable[[], str],
        item_id: str,
        load: LoadItemDetail,
    ) -> ItemDetail:
        key = (session_reference(), item_id)
        while (pending := self._pending.get(key)) is not None:
            result = await asyncio.shield(pending)
            session_reference()
            if result is not None:
                return result.model_copy(deep=True)
            # A failed or cancelled owner leaves the waiter to perform its
            # own traced read within its original request deadline.

        if len(self._pending) >= self.MAX_PENDING:
            return await load(item_id)

        pending = asyncio.get_running_loop().create_future()
        self._pending[key] = pending
        result = None
        try:
            observed = await load(item_id)
            session_reference()
            result = observed
            return result
        finally:
            del self._pending[key]
            # Never retain results after overlapping reads have settled.
            pending.set_result(result)
