"""IIS application pool counters through the actual driver, reader, models and agent app.

Every native call goes to an injected synthetic PDH peer; no PDH, IIS, WAS or host is contacted.
"""

import ctypes
import json
import traceback
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.agent import (
    CounterFault,
    IisPoolReader,
    IisPoolSource,
    IisW3cParser,
    LocalAgentReader,
    NativeIisPoolDriver,
    PoolBatch,
    PoolCounters,
    create_agent_app,
    native_disk_latency,
    native_iis_pools,
    native_pdh,
)
from app.agent.models import (
    AgentTelemetry,
    IisPoolMeasurement,
    IisPoolRecycleObservation,
    IisPoolStateObservation,
    IisPoolTelemetry,
    IisTelemetry,
    IssueCode,
    issues,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime

CHECKED_AT = datetime(2026, 10, 22, 8, 0, tzinfo=UTC)
KEY = "synthetic-agent-read-key-00000000000000000000"
QUERY = 0x5151
RAWCOUNT = 0x00010000
LARGE_RAWCOUNT = 0x00010100
NO_INSTANCE = 0x800007D1
ACCESS_DENIED = 0xC0000BDB
NO_OBJECT = 0xC0000BB8
INVALID_DATA = 0xC0000BBA
POOL = "PrivatePool.Name_01"
NATIVE_PRIVATE = (POOL, POOL.lower(), "APP_POOL_WAS", "Application Pool", "#1")
STATE, RECYCLES = "Current Application Pool State", "Total Application Pool Recycles"


def path(pool, counter, probe=False):
    return f"\\APP_POOL_WAS({pool}#1)\\{counter}" if probe else f"\\APP_POOL_WAS({pool})\\{counter}"


class SyntheticPoolPdh:
    """Mimics only the documented calls; raw results are keyed by exact counter path.

    Each raw entry is (function status, CStatus, counter type, FirstValue). Primary paths default
    to running (3) with 5 recycles; second-instance probes default to documented NO_INSTANCE.
    """

    def __init__(self, *, open_status=0, collect_status=0, add_status=None, raw=None, fail_raw=False):
        self.open_status, self.collect_status = open_status, collect_status
        self.add_status = add_status or {}
        self.raw = raw or {}
        self.fail_raw = fail_raw
        self.calls = []
        self.paths = {}

    def PdhOpenQueryW(self, data_source, user, query):
        self.calls.append(("open", data_source, user))
        if self.open_status == 0:
            ctypes.cast(query, ctypes.POINTER(ctypes.c_void_p)).contents.value = QUERY
        return self.open_status

    def PdhAddEnglishCounterW(self, query, counter_path, user, counter):
        self.calls.append(("add", query.value, counter_path, user))
        status = self.add_status.get(counter_path, 0)
        if status == 0:
            handle = 0x2000 + len(self.paths)
            self.paths[handle] = counter_path
            ctypes.cast(counter, ctypes.POINTER(ctypes.c_void_p)).contents.value = handle
        return status

    def PdhCollectQueryData(self, query):
        self.calls.append(("collect", query.value))
        return self.collect_status

    def PdhGetRawCounterValue(self, counter, counter_type, value):
        counter_path = self.paths[counter.value]
        self.calls.append(("raw", counter_path))
        if self.fail_raw:
            raise RuntimeError(counter_path)
        if "#1)" in counter_path:
            default = (0, NO_INSTANCE, 0, 0)
        else:
            default = (0, 0, RAWCOUNT, 3 if counter_path.endswith(STATE) else 5)
        status, cstatus, kind, first = self.raw.get(counter_path, default)
        ctypes.cast(counter_type, ctypes.POINTER(ctypes.c_uint32)).contents.value = kind
        entry = ctypes.cast(value, ctypes.POINTER(native_pdh.PdhRawCounter)).contents
        entry.CStatus, entry.FirstValue, entry.SecondValue, entry.MultiCount = cstatus, first, 0, 0
        entry.TimeStamp.low, entry.TimeStamp.high = 0x1234, 0x01DC0000
        return status

    def PdhCloseQuery(self, query):
        self.calls.append(("close", query.value))
        return 0

    def names(self):
        return [call[0] for call in self.calls]


class ForbiddenApi:
    def __getattr__(self, name):
        pytest.fail("The native application pool API must not be called.")


def native_driver(pdh):
    driver = NativeIisPoolDriver(platform="nt", machine="AMD64")
    # Replace only the loaded DLL; production selector, path, status and type checks remain.
    driver._pdh = pdh
    return driver


def source(index=1, pool=POOL, label=None):
    return IisPoolSource(f"resource-0e{index:06x}", label or f"Gateway pool {index}", pool)


def read_one(pdh, pool=POOL):
    [measurement] = (
        IisPoolReader((source(pool=pool),), native_driver(pdh), clock=lambda: CHECKED_AT).read().pools
    )
    return measurement


def outcome(measurement):
    def side(item, value):
        if item.completeness == "complete":
            return value
        [issue] = item.issues
        return issue.code

    return (
        side(measurement.state, measurement.state.state),
        side(measurement.recycles, measurement.recycles.recycles),
        measurement.completeness,
    )


# Shared ABI and native boundary ---------------------------------------------------------------


def test_shared_raw_layout_keeps_the_disk_module_names_and_its_fail_closed_seam(monkeypatch):
    assert native_pdh.raw_layout_verified() and ctypes.sizeof(native_pdh.PdhRawCounter) == 40
    assert native_disk_latency._PdhRawCounter is native_pdh.PdhRawCounter
    assert native_disk_latency._FileTime is native_pdh.FileTime
    assert native_disk_latency._USABLE_STATUS == native_pdh.USABLE_STATUS == frozenset({0, 1})
    assert native_disk_latency.EXPECTED_RAW_OFFSETS == native_pdh.EXPECTED_RAW_OFFSETS
    # Narrowing the disk module's own expectation still fails the disk check only.
    monkeypatch.setattr(native_disk_latency, "EXPECTED_RAW_SIZE", 39)
    assert not native_disk_latency.raw_layout_verified() and native_pdh.raw_layout_verified()


def test_unverified_shared_layout_fails_closed_before_any_pool_native_call(monkeypatch):
    monkeypatch.setattr(native_pdh, "EXPECTED_RAW_SIZE", 39)
    [result] = IisPoolReader((source(),), native_driver(ForbiddenApi())).read().pools
    assert outcome(result) == (IssueCode.SOURCE_UNAVAILABLE, IssueCode.SOURCE_UNAVAILABLE, "unavailable")


def test_native_batch_uses_fixed_local_english_paths_one_collect_and_closes_once():
    pdh = SyntheticPoolPdh()
    batch = native_driver(pdh).sample((POOL,))
    assert batch == PoolBatch((PoolCounters(3, 5),))
    assert pdh.calls[0] == ("open", None, 0)  # NULL data source: local real-time counters only.
    assert [call[2] for call in pdh.calls if call[0] == "add"] == [
        path(POOL, STATE),
        path(POOL, STATE, True),
        path(POOL, RECYCLES),
        path(POOL, RECYCLES, True),
    ]
    assert pdh.names().count("collect") == 1 and pdh.names().count("close") == 1
    assert pdh.calls[-1] == ("close", QUERY)
    # Every raw read follows the single collection; no other PDH call exists on this peer.
    assert pdh.names().index("collect") < pdh.names().index("raw")
    assert set(pdh.names()) == {"open", "add", "collect", "raw", "close"}


def test_eight_pools_add_at_most_thirty_two_fixed_counters_and_never_a_wildcard_or_remote_path():
    pools = tuple(f"Pool-{index}" for index in range(8))
    pdh = SyntheticPoolPdh()
    batch = native_driver(pdh).sample(pools)
    added = [call[2] for call in pdh.calls if call[0] == "add"]
    assert len(added) == native_iis_pools.MAX_COUNTERS == 32 and len(batch.pools) == 8
    for counter_path in added:
        assert counter_path.startswith("\\APP_POOL_WAS(") and not counter_path.startswith("\\\\")
        assert "*" not in counter_path and counter_path.count("(") == 1
    with pytest.raises(OSError):
        native_driver(ForbiddenApi()).sample(pools + ("Pool-8",))


@pytest.mark.parametrize(
    "pools",
    [
        ["DefaultAppPool"],
        (),
        ("Pool*",),
        ("Pool#1",),
        ("Pool(1)",),
        ("_Total",),
        ("pool", "POOL"),
        (b"pool",),
    ],
)
def test_driver_refuses_unvalidated_selectors_before_loading_or_calling_pdh(pools):
    with pytest.raises(OSError):
        native_driver(ForbiddenApi()).sample(pools)


def test_counter_path_builds_only_fixed_names_and_the_fixed_second_instance():
    assert native_iis_pools.counter_path("A b.c-d_e", STATE) == "\\APP_POOL_WAS(A b.c-d_e)\\" + STATE
    assert (
        native_iis_pools.counter_path("A", RECYCLES, second_instance=True)
        == f"\\APP_POOL_WAS(A#1)\\{RECYCLES}"
    )
    for pool, counter in (("A", "Current Worker Processes"), ("A*", STATE), ("A)", STATE), ("A", "")):
        with pytest.raises(ValueError):
            native_iis_pools.counter_path(pool, counter)
    with pytest.raises(ValueError):
        native_iis_pools.counter_path("A", STATE, second_instance=1)


def test_platform_unsupported_and_construction_never_load_pdh(monkeypatch):
    def forbidden():
        pytest.fail("pdh.dll must not be loaded.")

    monkeypatch.setattr(native_pdh, "load_system_pdh", forbidden)
    # Constructing a native reader does not sample or load anything.
    IisPoolReader((source(),), NativeIisPoolDriver(platform="nt", machine="AMD64"))
    for platform, machine in (("posix", "AMD64"), ("nt", "ARM64"), ("nt", "x86")):
        [result] = (
            IisPoolReader((source(),), NativeIisPoolDriver(platform=platform, machine=machine)).read().pools
        )
        assert outcome(result) == (
            IssueCode.PLATFORM_UNSUPPORTED,
            IssueCode.PLATFORM_UNSUPPORTED,
            "unavailable",
        )


# Accepted values and the fixed state policy ---------------------------------------------------


@pytest.mark.parametrize(
    "code,state",
    [
        (1, "uninitialized"),
        (2, "initialized"),
        (3, "running"),
        (4, "disabling"),
        (5, "disabled"),
        (6, "shutdown_pending"),
        (7, "delete_pending"),
    ],
)
def test_each_accepted_state_code_maps_to_its_fixed_name(code, state):
    pdh = SyntheticPoolPdh(raw={path(POOL, STATE): (0, 1, RAWCOUNT, code)})  # NEW_DATA is usable.
    assert outcome(read_one(pdh)) == (state, 5, "complete")


def test_zero_and_the_unsigned_32_bit_boundary_are_observed_values():
    pdh = SyntheticPoolPdh(raw={path(POOL, RECYCLES): (0, 0, RAWCOUNT, 0)})
    assert outcome(read_one(pdh)) == ("running", 0, "complete")
    pdh = SyntheticPoolPdh(raw={path(POOL, RECYCLES): (0, 0, RAWCOUNT, 2**32 - 1)})
    assert outcome(read_one(pdh)) == ("running", 2**32 - 1, "complete")


@pytest.mark.parametrize("code", [0, 8, 2**32 - 1])
def test_unrecognized_state_codes_stay_unknown_while_the_recycle_count_survives(code):
    pdh = SyntheticPoolPdh(raw={path(POOL, STATE): (0, 0, RAWCOUNT, code)})
    assert outcome(read_one(pdh)) == (IssueCode.IIS_POOL_STATE_UNRECOGNIZED, 5, "partial")


@pytest.mark.parametrize("value", [-1, 2**32, 2**62])
def test_values_outside_strict_uint32_are_invalid_for_that_counter_only(value):
    pdh = SyntheticPoolPdh(raw={path(POOL, RECYCLES): (0, 0, RAWCOUNT, value)})
    assert outcome(read_one(pdh)) == ("running", IssueCode.INVALID_IIS_POOL_SAMPLE, "partial")
    pdh = SyntheticPoolPdh(raw={path(POOL, STATE): (0, 0, RAWCOUNT, value)})
    assert outcome(read_one(pdh)) == (IssueCode.INVALID_IIS_POOL_SAMPLE, 5, "partial")


# Missing, denied, unsupported and independent failures ----------------------------------------


@pytest.mark.parametrize(
    "entry,code",
    [
        ((0, NO_INSTANCE, RAWCOUNT, 0), IssueCode.IIS_POOL_NOT_REPORTED),
        ((0, ACCESS_DENIED, RAWCOUNT, 0), IssueCode.SOURCE_UNAVAILABLE),
        ((0, NO_OBJECT, RAWCOUNT, 0), IssueCode.SOURCE_UNAVAILABLE),
        ((0, INVALID_DATA, RAWCOUNT, 3), IssueCode.SOURCE_UNAVAILABLE),
        ((ACCESS_DENIED, 0, RAWCOUNT, 3), IssueCode.SOURCE_UNAVAILABLE),
        ((0, 0, LARGE_RAWCOUNT, 3), IssueCode.IIS_POOL_COUNTER_UNSUPPORTED),
        ((0, 0, 0x30020400, 3), IssueCode.IIS_POOL_COUNTER_UNSUPPORTED),
    ],
)
def test_each_counter_fails_independently_with_one_fixed_reason(entry, code):
    pdh = SyntheticPoolPdh(raw={path(POOL, STATE): entry})
    assert outcome(read_one(pdh)) == (code, 5, "partial")
    pdh = SyntheticPoolPdh(raw={path(POOL, RECYCLES): entry})
    assert outcome(read_one(pdh)) == ("running", code, "partial")


def test_a_pool_whose_name_is_not_reported_is_unknown_never_stopped_or_zero():
    pdh = SyntheticPoolPdh(
        raw={path(POOL, STATE): (0, NO_INSTANCE, 0, 0), path(POOL, RECYCLES): (0, NO_INSTANCE, 0, 0)}
    )
    assert outcome(read_one(pdh)) == (
        IssueCode.IIS_POOL_NOT_REPORTED,
        IssueCode.IIS_POOL_NOT_REPORTED,
        "unavailable",
    )


def test_a_primary_counter_that_cannot_be_added_is_unavailable_for_that_counter_only():
    pdh = SyntheticPoolPdh(add_status={path(POOL, STATE): NO_OBJECT})
    assert outcome(read_one(pdh)) == (IssueCode.SOURCE_UNAVAILABLE, 5, "partial")


# Duplicate-instance probe ---------------------------------------------------------------------


@pytest.mark.parametrize("counter", [STATE, RECYCLES])
@pytest.mark.parametrize("cstatus", [0, 1])
def test_a_reported_second_instance_on_either_counter_withholds_both_facts(counter, cstatus):
    pdh = SyntheticPoolPdh(raw={path(POOL, counter, True): (0, cstatus, RAWCOUNT, 9)})
    ambiguous = IssueCode.IIS_POOL_INSTANCE_AMBIGUOUS
    assert outcome(read_one(pdh)) == (ambiguous, ambiguous, "unavailable")


@pytest.mark.parametrize(
    "probe",
    [
        {"raw": (ACCESS_DENIED, NO_INSTANCE, 0, 0)},  # A function error never proves absence.
        {"raw": (0, ACCESS_DENIED, 0, 0)},
        {"raw": (0, INVALID_DATA, 0, 0)},
        {"raw": (0x800007D5, NO_INSTANCE, 0, 0)},  # PDH_NO_DATA is not proof of absence either.
        {"add": NO_OBJECT},
    ],
)
def test_an_unverifiable_probe_withholds_only_its_own_counter(probe):
    probe_path = path(POOL, RECYCLES, True)
    pdh = SyntheticPoolPdh(
        raw={probe_path: probe["raw"]} if "raw" in probe else None,
        add_status={probe_path: probe["add"]} if "add" in probe else None,
    )
    assert outcome(read_one(pdh)) == ("running", IssueCode.IIS_POOL_AMBIGUITY_UNVERIFIED, "partial")


def test_primary_faults_keep_their_own_reason_when_the_probe_is_also_unverifiable():
    pdh = SyntheticPoolPdh(
        raw={path(POOL, STATE): (0, NO_INSTANCE, 0, 0), path(POOL, STATE, True): (0, ACCESS_DENIED, 0, 0)}
    )
    assert outcome(read_one(pdh)) == (IssueCode.IIS_POOL_NOT_REPORTED, 5, "partial")


def test_driver_output_contradicting_the_duplicate_rule_still_withholds_both_facts():
    class Scripted:
        supported = True

        def sample(self, pools):
            return PoolBatch((PoolCounters(3, CounterFault.AMBIGUOUS),))

    [result] = IisPoolReader((source(),), Scripted()).read().pools
    ambiguous = IssueCode.IIS_POOL_INSTANCE_AMBIGUOUS
    assert outcome(result) == (ambiguous, ambiguous, "unavailable")


# Query lifetime -------------------------------------------------------------------------------


def test_open_failure_is_unavailable_and_closes_nothing_never_acquired():
    pdh = SyntheticPoolPdh(open_status=NO_OBJECT)
    assert outcome(read_one(pdh)) == (
        IssueCode.SOURCE_UNAVAILABLE,
        IssueCode.SOURCE_UNAVAILABLE,
        "unavailable",
    )
    assert pdh.names() == ["open"]


@pytest.mark.parametrize(
    "pdh",
    [
        SyntheticPoolPdh(collect_status=INVALID_DATA),
        SyntheticPoolPdh(fail_raw=True),
        SyntheticPoolPdh(
            add_status={
                path(POOL, name, probe): NO_OBJECT for name in (STATE, RECYCLES) for probe in (False, True)
            }
        ),
    ],
)
def test_every_acquired_query_is_closed_once_on_failure_paths(pdh):
    assert outcome(read_one(pdh)) == (
        IssueCode.SOURCE_UNAVAILABLE,
        IssueCode.SOURCE_UNAVAILABLE,
        "unavailable",
    )
    assert pdh.names().count("close") == 1 and pdh.calls[-1] == ("close", QUERY)


def test_no_admitted_counter_skips_collection():
    pdh = SyntheticPoolPdh(
        add_status={
            path(POOL, name, probe): NO_OBJECT for name in (STATE, RECYCLES) for probe in (False, True)
        }
    )
    read_one(pdh)
    assert "collect" not in pdh.names()


# Configuration bounds -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "pool",
    [
        "",
        " Pool",
        "Pool ",
        "Pool*",
        "Pool?",
        "Pool#1",
        "Pool(1)",
        "Pool)",
        "a\\b",
        "a/b",
        "Pool\n",
        "Pool\x00",
        "Pöol",
        "_Total",
        "_TOTAL",
        "x" * 65,
        b"Pool",
    ],
)
def test_selectors_outside_the_documented_ascii_literal_bound_are_rejected_without_echo(pool):
    with pytest.raises(ValueError) as error:
        IisPoolSource("resource-0e000001", "Gateway", pool)
    # A fixed message with no chained validation error that could embed the configured text.
    assert str(error.value) == "A configured literal local application pool name is required."
    assert error.value.__cause__ is None and error.value.__context__ is None
    assert "".join(traceback.format_exception_only(error.value)).count("Pool") == 0


def test_accepted_selectors_and_labels_including_a_label_equal_to_the_pool_name():
    for pool in ("DefaultAppPool", ".NET v4.5 Classic", "ArcGIS-Web_Adaptor.01", "a", "x" * 64):
        assert IisPoolSource("resource-0e000001", "Label", pool).pool == pool
    # Labels are operator text: equal to the pool name is allowed and not a privacy guarantee.
    assert IisPoolSource("resource-0e000001", POOL, POOL).label == POOL
    assert IisPoolSource("resource-0e000001", "Portail · مجمع 1", POOL).label == "Portail · مجمع 1"


@pytest.mark.parametrize("label", ["", " Gateway", "Gateway ", "Gate\nway", "Gate‮way", "x" * 65, 7, b"x"])
def test_labels_must_be_printable_trimmed_and_bounded(label):
    with pytest.raises(ValueError):
        IisPoolSource("resource-0e000001", label, POOL)


@pytest.mark.parametrize("alias", ["resource-XYZ00000", "resource-1", "pool", b"resource-0e000001", None])
def test_aliases_must_be_opaque(alias):
    with pytest.raises(ValueError):
        IisPoolSource(alias, "Gateway", POOL)


def test_reader_requires_one_to_eight_distinct_sources():
    eight = tuple(source(index, f"Pool{index}") for index in range(8))
    assert len(IisPoolReader(eight, native_driver(ForbiddenApi())).resource_ids) == 8
    invalid = [
        (),
        eight + (source(9, "Pool9"),),
        (source(1, "PoolA"), source(1, "PoolB")),
        (source(1, "Pool"), source(2, "POOL")),
        (source(1, "PoolA", "Gateway"), source(2, "PoolB", "Gateway")),
        [source()],
        (object(),),
    ]
    for sources in invalid:
        with pytest.raises(ValueError):
            IisPoolReader(sources, native_driver(ForbiddenApi()))


class RecordingPools:
    supported = True

    def __init__(self):
        self.calls = []

    def sample(self, pools):
        self.calls.append(pools)
        return PoolBatch(tuple(PoolCounters(3, index) for index in range(len(pools))))


def test_labels_are_exact_display_text_and_never_affect_native_selection():
    # Case-differing labels are distinct display text; only exact duplicates are refused.
    first = (source(1, "PoolA", "Gateway"), source(2, "PoolB", "GATEWAY"))
    second = (source(1, "PoolA", "Ünïcode label"), source(2, "PoolB", "ÜNÏCODE LABEL"))
    seen = []
    for sources in (first, second):
        driver = RecordingPools()
        report = IisPoolReader(sources, driver, clock=lambda: CHECKED_AT).read()
        seen.append((driver.calls, [(pool.resource_id, pool.recycles.recycles) for pool in report.pools]))
        assert [pool.label for pool in report.pools] == [item.label for item in sources]
    # The driver receives only the configured selectors, in order; labels change nothing native.
    assert seen[0] == seen[1] == ([("PoolA", "PoolB")], [("resource-0e000001", 0), ("resource-0e000002", 1)])
    pdh_paths = []
    for label in ("Gateway", "GATEWAY"):
        pdh = SyntheticPoolPdh()
        IisPoolReader((source(1, POOL, label),), native_driver(pdh)).read()
        pdh_paths.append([call[2] for call in pdh.calls if call[0] == "add"])
    assert pdh_paths[0] == pdh_paths[1]


def test_selector_and_native_paths_stay_private():
    item = source()
    reader = IisPoolReader((item,), native_driver(SyntheticPoolPdh()), clock=lambda: CHECKED_AT)
    report = reader.read()
    text = report.model_dump_json() + repr(report) + repr(item) + repr(reader.read())
    assert not [value for value in NATIVE_PRIVATE if value in text]


# Models ---------------------------------------------------------------------------------------


def known(**update):
    data = {
        "resource_id": "resource-0e000001",
        "label": "Gateway",
        "completeness": "complete",
        "state": {"completeness": "complete", "state": "running"},
        "recycles": {"completeness": "complete", "recycles": 0},
    }
    data.update(update)
    return data


def unknown(code, *, recycle=False):
    base = {"completeness": "unavailable", "issues": [{"code": code}]}
    return base if recycle else {**base, "state": "unknown"}


@pytest.mark.parametrize(
    "data",
    [
        known(recycles={"completeness": "complete", "recycles": True}),
        known(recycles={"completeness": "complete", "recycles": 1.0}),
        known(recycles={"completeness": "complete", "recycles": "1"}),
        known(recycles={"completeness": "complete", "recycles": -1}),
        known(recycles={"completeness": "complete", "recycles": 2**32}),
        known(recycles={"completeness": "complete", "recycles": None}),
        known(state={"completeness": "complete", "state": "stopped"}),
        known(state={"completeness": "complete", "state": "unknown"}),
        known(state={"completeness": "unavailable", "state": "unknown", "issues": []}),
        known(
            state={"completeness": "complete", "state": "running", "issues": [{"code": "source_unavailable"}]}
        ),
        known(completeness="partial"),
        known(issues=[{"code": "source_unavailable"}]),
        known(recycles=unknown("iis_pool_state_unrecognized", recycle=True), completeness="partial"),
        known(state=unknown("invalid_handle_sample"), completeness="partial"),
        known(state=unknown("iis_pool_instance_ambiguous"), completeness="partial"),
        known(selection_semantics="configured_name_single_instance_checked"),
        known(association="verified"),
        known(pool=POOL),
        known(label=" Gateway"),
    ],
)
def test_pool_measurements_are_closed_and_strict(data):
    with pytest.raises(ValidationError):
        IisPoolMeasurement.model_validate_json(json.dumps(data), strict=True)


def test_valid_partial_and_ambiguous_measurements_are_accepted():
    partial = IisPoolMeasurement.model_validate(
        known(state=unknown("iis_pool_not_reported"), completeness="partial")
    )
    assert partial.recycles.recycles == 0
    both = unknown("iis_pool_instance_ambiguous")
    ambiguous = IisPoolMeasurement.model_validate(
        known(
            state=both,
            recycles=unknown("iis_pool_instance_ambiguous", recycle=True),
            completeness="unavailable",
        )
    )
    assert ambiguous.selection_semantics == "configured_named_counters_with_duplicate_probe"


def test_pool_reports_bound_count_and_require_distinct_aliases_and_labels():
    pool = IisPoolMeasurement.model_validate(known())
    with pytest.raises(ValidationError):
        IisPoolTelemetry(checked_at=CHECKED_AT, pools=())
    with pytest.raises(ValidationError):
        IisPoolTelemetry(
            checked_at=CHECKED_AT,
            pools=tuple(
                pool.model_copy(update={"resource_id": f"resource-0e00000{i}", "label": f"L{i}"})
                for i in range(9)
            ),
        )
    with pytest.raises(ValidationError):
        IisPoolTelemetry(checked_at=CHECKED_AT, pools=(pool, pool.model_copy(update={"label": "Other"})))
    with pytest.raises(ValidationError):
        IisPoolTelemetry(
            checked_at=CHECKED_AT,
            pools=(pool, pool.model_copy(update={"resource_id": "resource-0e000002"})),
        )
    # Labels are compared exactly; a case-differing label is distinct display text.
    other = pool.model_copy(update={"resource_id": "resource-0e000002", "label": "GATEWAY"})
    assert len(IisPoolTelemetry(checked_at=CHECKED_AT, pools=(pool, other)).pools) == 2


# Composition, compatibility and the agent app -------------------------------------------------


class ForbiddenPoolReader:
    def read(self):
        pytest.fail("A disabled pool reader must not read.")


def iis_reader():
    class Reader:
        def read(self):
            return IisTelemetry(
                checked_at=CHECKED_AT, files=(IisW3cParser().parse(b"", "resource-0f000001"),)
            )

    return Reader()


def test_disabled_pools_keep_the_exact_earlier_wire_and_make_no_native_read():
    empty = LocalAgentReader(clock=lambda: CHECKED_AT).read()
    assert empty.model_dump_json() == '{"checked_at":"2026-10-22T08:00:00Z","windows":null,"iis":null}'
    report = LocalAgentReader(iis=iis_reader(), clock=lambda: CHECKED_AT).read()
    assert list(json.loads(report.model_dump_json())) == ["checked_at", "windows", "iis"]
    assert "iis_pools" not in report.model_dump(mode="json")
    # An explicit null is unreported and equally omitted.
    assert AgentTelemetry(checked_at=CHECKED_AT, iis_pools=None).model_dump_json() == empty.model_dump_json()


def test_a_pool_alias_shared_with_an_iis_file_alias_never_leaves_the_agent():
    class FileReader:
        def read(self):
            return IisTelemetry(
                checked_at=CHECKED_AT, files=(IisW3cParser().parse(b"", "resource-0e000001"),)
            )

    reader = LocalAgentReader(
        iis=FileReader(),
        iis_pools=IisPoolReader((source(),), native_driver(SyntheticPoolPdh()), clock=lambda: CHECKED_AT),
        clock=lambda: CHECKED_AT,
    )
    with pytest.raises(ValidationError):
        reader.read()
    with TestClient(create_agent_app(reader, SecretStr(KEY))) as client:
        response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
    assert response.status_code == 503 and response.json()["code"] == "telemetry_unavailable"
    assert "resource-0e000001" not in response.text


def test_pool_only_configuration_is_usable_and_appends_the_key_last():
    reader = LocalAgentReader(
        iis_pools=IisPoolReader((source(),), native_driver(SyntheticPoolPdh()), clock=lambda: CHECKED_AT),
        clock=lambda: CHECKED_AT,
    )
    report = reader.read()
    wire = json.loads(report.model_dump_json())
    assert list(wire) == ["checked_at", "windows", "iis", "iis_pools"]
    assert wire["windows"] is None and wire["iis"] is None
    [pool] = wire["iis_pools"]["pools"]
    assert pool["label"] == "Gateway pool 1" and pool["state"]["state"] == "running"
    assert pool["recycles"]["recycles"] == 5 and pool["count_semantics"] == "native_point_observation"
    # The Console parser accepts the actual reader output.
    parsed = HostMetricRuntime._parse(report.model_dump_json().encode())
    assert parsed.iis_pools.pools[0].state.state == "running"


def test_agent_app_returns_pool_evidence_without_native_identifiers_or_exception_text():
    class Leaking:
        supported = True

        def sample(self, pools):
            raise RuntimeError(f"\\APP_POOL_WAS({pools[0]})\\{STATE}")

    for driver in (native_driver(SyntheticPoolPdh()), Leaking()):
        reader = LocalAgentReader(
            iis_pools=IisPoolReader(
                tuple(source(index, f"{POOL}{index}", "x" * 63 + str(index)) for index in range(8)), driver
            ),
        )
        with TestClient(create_agent_app(reader, SecretStr(KEY))) as client:
            response = client.get("/v1/telemetry", headers={"x-agent-read-key": KEY})
        assert response.status_code == 200 and len(response.content) < 1024 * 1024
        assert len(response.json()["iis_pools"]["pools"]) == 8
        assert not [value for value in NATIVE_PRIVATE if value in response.text]


def test_reader_labels_the_report_with_one_containing_read_time():
    times = iter((CHECKED_AT,))
    report = IisPoolReader((source(),), native_driver(SyntheticPoolPdh()), clock=lambda: next(times)).read()
    assert report.checked_at == CHECKED_AT and report.scope == "agent_host_local_app_pool_was_counters"


def test_malformed_driver_batches_are_invalid_for_every_pool():
    class Scripted:
        supported = True

        def __init__(self, batch):
            self.batch = batch

        def sample(self, pools):
            return self.batch

    sources = (source(1, "PoolA"), source(2, "PoolB"))
    for batch in (
        None,
        PoolBatch((PoolCounters(3, 5),)),
        PoolBatch([PoolCounters(3, 5), PoolCounters(3, 5)]),
        PoolBatch((PoolCounters(3, 5), (3, 5))),
    ):
        results = IisPoolReader(sources, Scripted(batch)).read().pools
        assert [outcome(item) for item in results] == [
            (IssueCode.INVALID_IIS_POOL_SAMPLE, IssueCode.INVALID_IIS_POOL_SAMPLE, "unavailable")
        ] * 2
    [first, second] = (
        IisPoolReader(sources, Scripted(PoolBatch((PoolCounters(True, 5), PoolCounters(3, "5")))))
        .read()
        .pools
    )
    assert outcome(first) == (IssueCode.INVALID_IIS_POOL_SAMPLE, 5, "partial")
    assert outcome(second) == ("running", IssueCode.INVALID_IIS_POOL_SAMPLE, "partial")


def test_fixed_issue_helper_keeps_pool_reasons_typed():
    assert [issue.message for issue in issues(IssueCode.IIS_POOL_AMBIGUITY_UNVERIFIED)][0].endswith(
        "this value is withheld."
    )
    assert IisPoolStateObservation(
        completeness="unavailable", state="unknown", issues=issues(IssueCode.IIS_POOL_STATE_UNRECOGNIZED)
    )
    with pytest.raises(ValidationError):
        IisPoolRecycleObservation(
            completeness="unavailable", issues=issues(IssueCode.IIS_POOL_STATE_UNRECOGNIZED)
        )
