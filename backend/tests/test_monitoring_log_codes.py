"""Bounded native code syntax, real client filters and independent safe projection."""

import asyncio
import json

import pytest
from pydantic import ValidationError

from app.monitoring.collector_models import LogCollectionPlan
from app.monitoring.logs.iis_logs import IisLogProjector
from app.monitoring.logs.log_codes import parse_log_codes
from app.monitoring.logs.log_projection import group_logs, project_log
from app.monitoring.logs.tail import TailSelection
from app.monitoring.models import LogInspection
from app.monitoring.storage import StoredCollection
from tests.test_monitoring_logs import query, read_with, row


@pytest.mark.parametrize(
    "raw,canonical",
    [
        ("", ""),
        ("   ", ""),
        (" 0008271, 009003 ", "8271,9003"),
        (" 0204000 - 0205999 , 0212015", "204000-205999,212015"),
        ("000001-000001", "1-1"),
        ("0" * 255 + "1", "1"),
        (",".join(["1"] * 16), ",".join(["1"] * 16)),
    ],
)
def test_original_bounds_precede_canonical_normalization(raw, canonical):
    assert query(codes=raw).codes == canonical
    assert parse_log_codes(raw).canonical == canonical


@pytest.mark.parametrize(
    "raw",
    [
        None,
        True,
        123,
        [],
        "0",
        "-9003",
        "+9003",
        "1.0",
        "1e3",
        "1000000",
        "2-1",
        "0-1",
        "1-1000000",
        "1,",
        ",1",
        "1,,2",
        "1--2",
        "1-2-3",
        "１",
        "١",
        "1–2",
        "1\n",
        "1\t",
        "\u00a01",
        "x",
        "0" * 256 + "1",
        ",".join(["1"] * 17),
    ],
)
def test_invalid_or_oversized_original_input_cannot_hide_in_normalization(raw):
    with pytest.raises(ValueError):
        parse_log_codes(raw)
    with pytest.raises(ValidationError):
        query(codes=raw)


@pytest.mark.parametrize(
    "server,codes,native",
    [
        (False, " 0204000 - 0205999, 009003 ", ["204000-205999", "9003"]),
        (True, " 008271, 009003 ", [8271, 9003]),
    ],
)
def test_actual_verified_transport_sends_source_specific_bounded_native_codes(server, codes, native):
    search = query(codes=codes)

    def peer(request, _):
        assert json.loads(request.url.params["filter"])["codes"] == native
        assert request.url.params["pageSize"] == "200"
        return {"logMessages": [row(search), row(search)], "hasMore": False}

    result, calls, _ = asyncio.run(read_with(peer, search, server=server))
    assert len(calls) == 1 and result.complete and result.scanned == 2
    assert group_logs(result.logs)[0].count == 2


@pytest.mark.parametrize("bad", [True, 9003.0, "9003", None, "missing", 0, -1, 10**1000, 9004])
def test_native_contradictory_or_malformed_codes_are_omitted_with_incomplete_coverage(bad):
    search = query(codes="9003")
    event = row(search, code=bad)
    if bad == "missing":
        del event["code"]
    result, _, _ = asyncio.run(
        read_with(lambda *_: {"logMessages": [row(search), event, row(search)], "hasMore": False}, search)
    )
    assert result.scanned == 3 and not result.complete and [log.code for log in result.logs] == [9003, 9003]
    assert group_logs(result.logs)[0].count == 2 and len(result.limitations) == 1
    assert "code-filter coverage is incomplete" in result.limitations[0]
    assert project_log(event, "Portal", search, 1) is None


def test_inclusive_portal_range_limits_and_empty_native_result_remain_distinct():
    search = query(codes="1-999999")
    result, _, _ = asyncio.run(
        read_with(
            lambda *_: {"logMessages": [row(search, code=1), row(search, code=999999)], "hasMore": False},
            search,
        )
    )
    assert result.complete and [event.code for event in result.logs] == [1, 999999]
    empty, _, _ = asyncio.run(read_with(lambda *_: {"logMessages": [], "hasMore": False}, search))
    assert empty.complete and empty.scanned == 0 and not empty.logs


@pytest.mark.parametrize("codes", ["1-1", "1-999999", "bad", "1,", ",".join(["1"] * 17)])
def test_direct_server_reader_revalidates_bypassed_selection_before_transport(codes):
    search = query().model_copy(update={"codes": codes})
    with pytest.raises(ValueError):
        asyncio.run(
            read_with(
                lambda *_: pytest.fail("Unsupported codes must not contact a source"), search, server=True
            )
        )


def test_filtered_paging_keeps_multiplicity_and_stops_at_existing_six_hundred_scan_bound():
    search = query(codes="9003")

    def peer(request, page):
        event = row(search, page * 10)
        return {"logMessages": [event] * 200, "hasMore": True, "endTime": event["time"]}

    result, calls, _ = asyncio.run(read_with(peer, search))
    assert len(calls) == 3 and result.scanned == len(result.logs) == 600 and not result.complete
    assert group_logs(result.logs)[0].count == 600


def test_unfiltered_legacy_code_projection_is_preserved():
    search = query()
    result, calls, _ = asyncio.run(
        read_with(
            lambda *_: {"logMessages": [row(search, code=True), row(search, code=0)], "hasMore": False},
            search,
        )
    )
    assert result.complete and [event.code for event in result.logs] == [None, 0]
    assert "codes" not in json.loads(calls[0].url.params["filter"])


@pytest.mark.parametrize("codes", ["9003", "bad", True])
def test_direct_iis_projection_refuses_code_selection_even_when_model_validation_was_bypassed(codes):
    with pytest.raises(ValueError):
        IisLogProjector.validate_query(query().model_copy(update={"codes": codes}))


def test_selector_does_not_expand_tail_or_fixed_collector_inputs():
    for model, values in ((TailSelection, {"source": "Portal"}), (LogCollectionPlan, {"source": "Portal"})):
        with pytest.raises(ValidationError):
            model.model_validate({**values, "codes": "9003"})
        assert "codes" not in model.model_fields


@pytest.mark.parametrize("metadata", ["bad", "-9003", "0" * 256 + "1", True])
def test_retained_decode_revalidates_applied_code_metadata(metadata):
    search = query()
    payload = {
        "id": "a" * 32,
        "kind": "logs",
        "source": "Portal",
        "checked_at": search.to_time.isoformat(),
        "report": {
            "checked_at": search.to_time.isoformat(),
            "from_time": search.from_time.isoformat(),
            "to_time": search.to_time.isoformat(),
            "scope": "Private",
            "patterns": [],
            "result": {"target": "Portal"},
            "applied_codes": metadata,
        },
    }
    with pytest.raises(ValidationError):
        StoredCollection.model_validate_json(json.dumps(payload))


def test_absent_legacy_metadata_stays_empty_and_is_not_inferred_from_retained_event_codes():
    search = query()
    report = LogInspection(
        checked_at=search.to_time,
        from_time=search.from_time,
        to_time=search.to_time,
        scope="Private",
        result={"target": "Portal", "logs": [project_log(row(search), "Portal", search, 1)]},
        patterns=[],
    )
    payload = report.model_dump(mode="json")
    del payload["applied_codes"]
    assert LogInspection.model_validate_json(json.dumps(payload)).applied_codes == ""
    payload["applied_codes"] = " 009003 "
    assert LogInspection.model_validate_json(json.dumps(payload)).applied_codes == "9003"
