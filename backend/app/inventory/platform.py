"""Portal indexer counts and reported license entitlements from two fixed reads.

Both resources are projected field by field into fixed facts. Nothing here derives Portal,
search or license health: every observation stays unknown, and absence stays distinct from
an empty valid list. Response values never become connection authority.
"""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.inventory.models import CatalogResult, InventoryResource, Observation
from app.inventory.run import CollectionRun

INDEX_TEMPLATE = "portaladmin/system/indexer/status"
LICENSE_TEMPLATE = "portaladmin/license"

# The documented 11.4 example reports exactly these indexes. Other names are never labels.
INDEXES = ("users", "groups", "search")
MAX_INDEX_ROWS = 16
MAX_COUNT = 10**12

# Documented 11.4 groups and the count fields each may carry; every other field is dropped.
LICENSE_GROUPS = (
    ("userTypes", "User types", ("currentRegisteredMembers", "maximumRegisteredMembers")),
    ("appBundles", "App bundles", ("maximumRegisteredMembers",)),
    ("apps", "Apps", ("maximumRegisteredMembers",)),
    ("extensions", "Extensions", ("maximumRegisteredMembers",)),
    ("portalCapabilities", "Portal capabilities", ()),
)
MAX_GROUP_ROWS = 24
MAX_ENTITLEMENTS = 64
MAX_MEMBERS = 10_000_000
COUNT_LABELS = {
    "currentRegisteredMembers": "Current registered members",
    "maximumRegisteredMembers": "Maximum registered members",
}

_ENTITLEMENT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.-]{0,79}")
_VERSION = re.compile(r"[0-9]{1,4}(?:\.[0-9]{1,4}){0,3}")

# A conservative Console display policy, not an Esri-documented validity range. Values are
# read as epoch milliseconds, inferred from the documented 11.4 example 1761091200000.
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MILLISECOND = timedelta(milliseconds=1)
EARLIEST_EXPIRATION_MS = (datetime(2000, 1, 1, tzinfo=UTC) - _EPOCH) // _MILLISECOND
LATEST_EXPIRATION_MS = (datetime(2200, 1, 1, tzinfo=UTC) - _EPOCH) // _MILLISECOND
WINDOW = timedelta(days=30)

PENDING = "Not inspected, or did not finish within this collection."
INDEX_ROW = (
    "Portal reported these counts. Counts can differ while indexing is in progress or because of "
    "a problem; one observation establishes neither cause nor a reindex requirement. Equal counts "
    "do not establish search correctness or content visibility."
)
INDEX_SYNC = (
    "Portal reported this value for the whole indexer. The Console does not derive search "
    "correctness, a cause or a reindex requirement from it."
)
ENTITLEMENT = (
    "Reported expiration for this entitlement only. It does not establish whether Portal or "
    "this entitlement is usable, nor any grace period or enforcement."
)
LICENSE_SUMMARY = (
    "Reported registered-member counts, license version and group coverage. No capacity or "
    "usability verdict is derived."
)


def count(value: object, maximum: int) -> int | None:
    """A real non-negative integer within its bound; bool, float and text are refused."""
    return value if type(value) is int and 0 <= value <= maximum else None


def shown(value: int | None) -> str:
    return str(value) if value is not None else "Unknown (missing or invalid value)"


def expiration(value: object) -> datetime | None:
    """Exact integer millisecond arithmetic inside the display policy; nothing else is a date."""
    if type(value) is not int or not EARLIEST_EXPIRATION_MS <= value <= LATEST_EXPIRATION_MS:
        return None
    return _EPOCH + timedelta(milliseconds=value)


def relative(expires: datetime, read_start: datetime) -> str:
    if expires < read_start:
        return "Before the Console read start"
    if expires <= read_start + WINDOW:
        return "At or within 30 days after the Console read start"
    return "More than 30 days after the Console read start"


@dataclass
class Projection:
    """Fixed resource facts for one source, its completeness, fixed notes and any limit."""

    resources: list[tuple[str, str, dict[str, str], str, str]] = field(default_factory=list)
    complete: bool = True
    notes: list[str] = field(default_factory=list)
    limit: str | None = None

    def gap(self, note: str) -> None:
        self.complete = False
        if note not in self.notes:
            self.notes.append(note)


def project_indexes(body: dict) -> Projection:
    result = Projection()
    sync = body.get("syncStatus")
    if type(sync) is not bool:
        result.gap("syncStatus was missing or not a boolean.")
    rows = body.get("indexes")
    withheld = None
    if not isinstance(rows, list):
        withheld = "Not established: the index list was missing or not a list."
        result.gap("The index list was missing or not a list.")
    elif len(rows) > MAX_INDEX_ROWS:
        withheld = "Not established: the index list exceeded its 16-row bound and was withheld."
        result.gap("The index list exceeded its 16-row bound; all rows were withheld.")
        result.limit = (
            "Portal index status exceeded 16 rows; its rows were withheld because an unseen "
            "duplicate could contradict them."
        )
    by_name: dict[str, list[dict]] = {name: [] for name in INDEXES}
    skipped = 0
    for row in rows if withheld is None else []:
        name = row.get("name") if isinstance(row, dict) else None
        if not isinstance(name, str) or name not in by_name:
            skipped += 1
            continue
        by_name[name].append(row)
    if skipped:
        result.gap(f"{skipped} row(s) were malformed or not a documented 11.4 index and were skipped.")
    for name in INDEXES:
        facts = {"Index": name}
        if withheld is not None:
            facts["Reported counts"] = withheld
            result.resources.append((name, name, facts, "limited", INDEX_ROW))
            continue
        matches = by_name[name]
        if not matches:
            facts["Reported counts"] = "Not reported in this response"
            result.gap("A documented index was not reported.")
            result.resources.append((name, name, facts, "limited", INDEX_ROW))
            continue
        if len(matches) > 1:
            facts["Reported counts"] = "Withheld: Portal reported this index more than once"
            result.gap("A documented index was reported more than once; its counts were withheld.")
            result.resources.append((name, name, facts, "limited", INDEX_ROW))
            continue
        database = count(matches[0].get("databaseCount"), MAX_COUNT)
        indexed = count(matches[0].get("indexCount"), MAX_COUNT)
        facts.update({"Database count": shown(database), "Index count": shown(indexed)})
        if database is None or indexed is None:
            facts["Counts at observation"] = "Not compared"
            result.gap("A reported index count was missing or invalid.")
        else:
            facts["Database minus index"] = str(database - indexed)
            facts["Counts at observation"] = "Equal" if database == indexed else "Different"
        result.resources.append((name, name, facts, "observed", INDEX_ROW))
    result.resources.append(
        (
            "sync",
            "Index synchronization status",
            {
                "Reported syncStatus": str(sync).lower()
                if type(sync) is bool
                else "Unknown (missing or not a boolean)",
                "Scope": "Whole indexer, as reported by Portal",
            },
            "observed" if type(sync) is bool else "limited",
            INDEX_SYNC,
        )
    )
    return result


def _entitlement(
    row: dict,
    label: str,
    counts: tuple[str, ...],
    read_start: datetime,
    result: Projection,
) -> dict[str, str]:
    facts = {"Entitlement group": label, "Entitlement ID": row["id"]}
    raw = row.get("expiration")
    expires = expiration(raw)
    if expires is None:
        facts["Reported expiration"] = (
            "Unknown (not reported)" if "expiration" not in row else "Unknown (unsupported value)"
        )
        facts["Expiration relative to read start"] = "Unknown"
        result.gap("An entitlement expiration was missing or outside the supported value policy.")
    else:
        facts["Reported expiration"] = expires.isoformat()
        facts["Reported expiration (epoch milliseconds)"] = str(raw)
        facts["Expiration relative to read start"] = relative(expires, read_start)
    for key in counts:
        value = count(row.get(key), MAX_MEMBERS)
        facts[COUNT_LABELS[key]] = shown(value)
        if value is None:
            result.gap("An entitlement member count was missing or invalid.")
    return facts


def project_license(body: dict, read_start: datetime) -> Projection:
    result = Projection()
    summary: dict[str, str] = {}
    for key in ("currentRegisteredMembers", "maximumRegisteredMembers"):
        value = count(body.get(key), MAX_MEMBERS)
        summary[COUNT_LABELS[key]] = shown(value)
        if value is None:
            result.gap("A registered-member count was missing or invalid.")
    version = body.get("version")
    if isinstance(version, str) and _VERSION.fullmatch(version):
        summary["License version"] = version
    else:
        summary["License version"] = "Unknown (missing or unsupported value)"
        result.gap("The license version was missing or unsupported.")
    summary["Read start (expiration reference)"] = read_start.isoformat()
    entitlements: list[tuple[str, str, dict[str, str], str, str]] = []
    for key, label, counts in LICENSE_GROUPS:
        rows = body.get(key)
        if rows is None:
            summary[label] = "Not reported in this response"
            result.gap("A documented license group was not reported.")
            continue
        if not isinstance(rows, list):
            summary[label] = "Withheld: not a list"
            result.gap("A license group was not a list; it was withheld.")
            continue
        if len(rows) > MAX_GROUP_ROWS:
            summary[label] = "Withheld: more than 24 entries"
            result.gap("A license group exceeded 24 entries; the whole group was withheld.")
            result.limit = "License groups are limited to 24 entitlements; a larger group was withheld."
            continue
        valid = [
            row
            for row in rows
            if isinstance(row, dict)
            and isinstance(row.get("id"), str)
            and _ENTITLEMENT_ID.fullmatch(row["id"])
        ]
        invalid = len(rows) - len(valid)
        identifiers = [row["id"] for row in valid]
        unique = [row for row in valid if identifiers.count(row["id"]) == 1]
        duplicates = len(valid) - len(unique)
        if len(entitlements) + len(unique) > MAX_ENTITLEMENTS:
            summary[label] = "Withheld: the 64-entitlement display bound was reached"
            result.gap("The license entitlement display bound was reached; a group was withheld.")
            result.limit = "License inspection shows at most 64 entitlements; a later group was withheld."
            continue
        parts = [f"{len(unique)} shown" if rows else "Reported empty"]
        if invalid:
            parts.append(f"{invalid} invalid withheld")
            result.gap("A license entitlement had a missing or invalid ID and was withheld.")
        if duplicates:
            parts.append(f"{duplicates} duplicate withheld")
            result.gap("Duplicate license entitlement IDs were withheld.")
        summary[label] = "; ".join(parts)
        for row in unique:
            facts = _entitlement(row, label, counts, read_start, result)
            entitlements.append((f"{key}:{row['id']}", row["id"], facts, "observed", ENTITLEMENT))
    result.resources.append(("summary", "License summary", summary, "observed", LICENSE_SUMMARY))
    result.resources.extend(entitlements)
    return result


class PortalPlatformInventory:
    """Fixed Portal indexer and license reads within one bounded collection run."""

    def __init__(self, run: CollectionRun):
        self._run = run
        self._catalogs: dict[str, CatalogResult] = {}

    def pending(self) -> None:
        """Register honest uninspected coverage before any bound can interrupt the collection."""
        for category, source in (("indexes", INDEX_TEMPLATE), ("licenses", LICENSE_TEMPLATE)):
            observation = Observation(
                source=source, checked_at=datetime.now(UTC), availability="limited", message=PENDING
            )
            self._catalogs[category] = self._run.catalog(category, "Portal", observation, 0, False)

    async def collect(self) -> None:
        body, observed = await self._run.read(("portaladmin", "system", "indexer", "status"), INDEX_TEMPLATE)
        if body is not None:
            await self._emit("indexes", observed, project_indexes(body))
        else:
            self._catalogs["indexes"].observation = observed
        body, observed = await self._run.read(("portaladmin", "license"), LICENSE_TEMPLATE)
        if body is not None:
            await self._emit("licenses", observed, project_license(body, observed.checked_at))
        else:
            self._catalogs["licenses"].observation = observed

    async def _emit(self, category: str, observed: Observation, projection: Projection) -> None:
        catalog = self._catalogs[category]
        # Recorded before any resource is retained, so exhaustion cannot erase an observed read.
        observed.message = " ".join(
            ["Portal returned this resource; health is not derived from it.", *projection.notes]
        )
        catalog.observation = observed
        if projection.limit:
            self._run.limit(projection.limit)
        catalog.count, catalog.complete = 0, False
        for suffix, name, facts, availability, message in projection.resources:
            self._run.add(
                InventoryResource(
                    key=f"Portal:{category}:{suffix}",
                    category=category,
                    name=name,
                    target="Portal",
                    facts=facts,
                    observations=[
                        observed.model_copy(update={"availability": availability, "message": message})
                    ],
                )
            )
            # Only distinct safely admitted rows count; placeholders and summaries do not.
            if availability == "observed" and suffix not in ("sync", "summary"):
                catalog.count += 1
        catalog.complete = projection.complete
