"""One owned claim/request table pair for once-only request recovery.

Seven near-identical repositories used to copy this shape (claim / consume /
available / save / record / page) with only the table and limit names changed.
Each family is now a few class attributes on this base; the SQL is written once,
so a fix to the admission check or the owned-row predicate lands everywhere.

A claim is the once-only ticket for a preview; the permanent request row is the
immutable original, kept only while admission allows it. Both tables are scoped
by (portal, actor_key) through :func:`owned`, which also lives here so the
alerts store no longer owns the shared predicate.
"""

from hashlib import sha256

from sqlalchemy import and_, func, insert, select

PAGE_SIZE = 21


def owned(table, actor):
    """Rows on one Portal that belong to the exact signed-in operator."""
    return and_(table.c.portal == actor.portal, table.c.actor_key == actor.key)


def proposal_witness(proposal, family: str | None = None) -> str:
    """Stable witness over a proposal's exact JSON; family-prefixed where a family scopes it."""
    payload = proposal.model_dump_json()
    if family is not None:
        payload = family + ":" + payload
    return sha256(payload.encode()).hexdigest()


class RequestRepository:
    """Claim/request SQL for one table pair.

    Subclasses set :attr:`claims`, :attr:`requests`, :attr:`owner_limit` and
    :attr:`global_limit`. Set :attr:`claims_family` / :attr:`requests_family`
    when that table carries a ``family`` column (maintenance carries it in both;
    notice archives only in the requests table).
    """

    claims = None
    requests = None
    owner_limit = 0
    global_limit = 0
    claims_family = False
    requests_family = False

    def _family(self, table_has_family: bool, family, proposal=None):
        if not table_has_family:
            return None
        if family is None:
            family = getattr(proposal, "family", None)
        if family is None:
            raise ValueError("A family-scoped request needs its family.")
        return family

    def _owned(self, table, actor, family):
        clauses = [owned(table, actor)]
        if family is not None:
            clauses.append(table.c.family == family)
        return clauses

    async def claim(self, session, actor, identifier, *, family=None):
        family = self._family(self.claims_family, family)
        return (
            await session.execute(
                select(self.claims).where(
                    *self._owned(self.claims, actor, family), self.claims.c.id == identifier
                )
            )
        ).first()

    async def consume(self, session, actor, proposal, requested_at, witness, *, family=None):
        family = self._family(self.claims_family, family, proposal)
        values = {
            "id": proposal.id,
            "portal": actor.portal,
            "actor_key": actor.key,
            "actor": actor.username,
            "requested_at": requested_at,
            "witness": witness,
        }
        if family is not None:
            values["family"] = family
        await session.execute(insert(self.claims).values(**values))

    async def available(self, session, actor):
        personal = (
            await session.execute(
                select(func.count()).select_from(self.requests).where(owned(self.requests, actor))
            )
        ).scalar_one()
        total = (await session.execute(select(func.count()).select_from(self.requests))).scalar_one()
        return personal < self.owner_limit and total < self.global_limit

    async def capacity(self, session, actor):
        """Job attempts call the same admission check ``capacity``; it is ``available``."""
        return await self.available(session, actor)

    async def save(self, session, actor, proposal, requested_at, *, family=None):
        family = self._family(self.requests_family, family, proposal)
        values = {
            "id": proposal.id,
            "portal": actor.portal,
            "actor_key": actor.key,
            "actor": actor.username,
            "requested_at": requested_at,
            "payload": proposal.model_dump_json(),
        }
        if family is not None:
            values["family"] = family
        await session.execute(insert(self.requests).values(**values))

    async def record(self, session, actor, identifier, *, family=None):
        family = self._family(self.requests_family, family)
        return (
            await session.execute(
                select(self.requests).where(
                    *self._owned(self.requests, actor, family), self.requests.c.id == identifier
                )
            )
        ).first()

    async def page(self, session, actor, start, *, family=None):
        family = self._family(self.requests_family, family)
        return (
            await session.execute(
                select(self.requests)
                .where(*self._owned(self.requests, actor, family))
                .order_by(self.requests.c.requested_at.desc(), self.requests.c.id.desc())
                .offset(start)
                .limit(PAGE_SIZE)
            )
        ).all()
