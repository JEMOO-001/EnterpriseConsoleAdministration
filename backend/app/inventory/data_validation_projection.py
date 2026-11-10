"""Closed projection of documented Data Store validation responses.

Acknowledgement, the selected machine's association and store/cluster facts are separate. A
missing top-level status is valid in several documented shapes and stays "not_reported". Store
or cluster facts are admitted only when the configured machine is uniquely associated; they
never become a machine verdict, and a cluster colour never becomes node health. Malformed,
duplicate, contradictory or over-cap carriers withhold the association instead of choosing a
convenient entry. Native names, addresses, messages and every other field are discarded.
"""

from app.inventory.data_validation_models import ConfiguredDataStoreMachine, ValidationFacts, machine_segment

MAX_ENTRIES = 16
HEALTH = ("Healthy", "HealthyWithWarning", "Unhealthy")
MACHINE_STATUS = ("Started", "Stopped")
# Explicit Console acceptance codes, exact case. STANDBY follows the documented relational standby
# semantics; it is an acceptance policy, not proof of any deployment's spelling.
ROLES = ("PRIMARY", "STANDBY", "CLUSTER_MEMBER")
CLUSTER = ("GREEN", "YELLOW", "RED")


class _Malformed(Exception):
    pass


def acknowledgement(body: dict) -> str:
    if "status" not in body:
        return "not_reported"
    return "acknowledged" if body["status"] == "success" else "unrecognized"


def _closed(row: dict, key: str, values: tuple[str, ...]) -> str:
    if key not in row:
        return "not_reported"
    value = row[key]
    return value if type(value) is str and value in values else "unrecognized"


def _windows_name(value: object) -> str:
    """The configured ASCII segment identity, then Windows case folding. A non-ASCII or otherwise
    foreign name could fold into a configured selector, so it malforms the whole carrier."""
    try:
        return machine_segment(value).casefold()
    except ValueError:
        raise _Malformed() from None


def _carrier(body: dict, key: str, *, strings: bool = False) -> list[tuple[str, dict]] | None:
    """(casefolded name, row) pairs of a present, well-formed, duplicate-free carrier."""
    if key not in body:
        return None
    rows = body[key]
    if type(rows) is not list or len(rows) > MAX_ENTRIES:
        raise _Malformed()
    entries = []
    for row in rows:
        if strings:
            entries.append((_windows_name(row), {}))
        elif type(row) is dict:
            entries.append((_windows_name(row.get("name")), row))
        else:
            raise _Malformed()
    if len({name for name, _ in entries}) != len(entries):
        raise _Malformed()
    return entries


def project_validate_all(body: dict) -> ValidationFacts:
    return ValidationFacts(acknowledgement=acknowledgement(body), association="not_applicable")


def project_machine(body: dict, selector: ConfiguredDataStoreMachine) -> ValidationFacts:
    ack = acknowledgement(body)
    withheld = ValidationFacts(acknowledgement=ack, association="withheld")
    nodes = selector.kind == "spatiotemporal"
    target = selector.machine.casefold()
    try:
        listed = _carrier(body, "nodes" if nodes else "machines")
        # Carriers not documented for the declared kind are still parsed: they can contradict.
        other = _carrier(body, "machines" if nodes else "nodes")
        unavailable = _carrier(body, "unavailableMachines", strings=True)
    except _Malformed:
        return withheld
    reported_unavailable = any(name == target for name, _ in unavailable or ())
    tile_cache = selector.kind == "tile_cache"
    if (
        any(name == target for name, _ in other or ())
        or (reported_unavailable and not tile_cache)
        # Without the kind's own carrier nothing establishes absence; only tile cache documents
        # an unavailable list that can stand alone.
        or (listed is None and (unavailable is None or not tile_cache))
    ):
        return withheld
    matches = [row for name, row in listed or () if name == target]
    if matches and reported_unavailable:
        return withheld
    if not matches and not reported_unavailable:
        return ValidationFacts(acknowledgement=ack, association="not_listed")
    store = {
        "store_health": _closed(body, "datastore.overallhealth", HEALTH),
        **({"cluster_status": _closed(body, "clusterStatus", CLUSTER)} if nodes else {}),
    }
    if reported_unavailable:
        return ValidationFacts(acknowledgement=ack, association="reported_unavailable", **store)
    if nodes:
        # Nodes carry names only; per-node role, status or health is never admitted.
        return ValidationFacts(acknowledgement=ack, association="node_listed", **store)
    [row] = matches
    return ValidationFacts(
        acknowledgement=ack,
        association="machine_listed",
        role=_closed(row, "role", ROLES),
        machine_status=_closed(row, "status", MACHINE_STATUS),
        machine_health=_closed(row, "machine.overallhealth", HEALTH),
        **store,
    )
