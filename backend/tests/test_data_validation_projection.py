"""Closed projection of the documented validate responses; nothing native escapes."""

import pytest

from app.inventory.data_validation_models import ConfiguredDataStoreMachine
from app.inventory.data_validation_projection import project_machine, project_validate_all
from tests.data_validation_support import (
    MACHINE,
    NATIVE_MACHINE,
    OTHER_MACHINE,
    machine_body,
    private_free,
    selector,
)


def chosen(kind: str) -> ConfiguredDataStoreMachine:
    return ConfiguredDataStoreMachine.model_validate(selector(kind))


def facts(body: dict, kind: str) -> dict:
    result = project_machine(body, chosen(kind))
    private_free(result.model_dump_json())
    return result.model_dump(exclude_none=True)


def test_relational_selected_machine_facts_never_come_from_an_unrelated_row():
    assert facts(machine_body("relational"), "relational") == {
        "acknowledgement": "acknowledged",
        "association": "machine_listed",
        "role": "PRIMARY",
        "machine_status": "Started",
        "machine_health": "Healthy",
        "store_health": "HealthyWithWarning",
    }


@pytest.mark.parametrize("kind,role", [("graph", "PRIMARY"), ("object", "CLUSTER_MEMBER")])
def test_graph_and_object_representative_common_shape_projects_through_the_same_closed_policy(kind, role):
    # Representative machines[] inputs only; not documented native Graph/Object JSON.
    result = facts(machine_body(kind), kind)
    assert result["association"] == "machine_listed" and result["role"] == role


def test_a_unicode_name_that_folds_into_the_ascii_selector_withholds_the_carrier():
    # "ſ" (U+017F) casefolds to "s": without an ASCII identity it would match "dshost_01".
    folded = {
        "status": "success",
        "machines": [{"name": "Dſhost_01", "role": "PRIMARY", "status": "Started"}],
    }
    assert "Dſhost_01".casefold() == MACHINE
    assert facts(folded, "relational") == {"acknowledgement": "acknowledged", "association": "withheld"}


@pytest.mark.parametrize("kind", ["relational", "graph", "object", "spatiotemporal"])
def test_unavailable_or_foreign_carriers_naming_the_selection_withhold_under_any_declared_kind(kind):
    body = machine_body(kind)
    contradicted = {**body, "unavailableMachines": [NATIVE_MACHINE]}
    ack = "acknowledged" if "status" in body else "not_reported"
    assert facts(contradicted, kind) == {"acknowledgement": ack, "association": "withheld"}
    foreign = "machines" if kind == "spatiotemporal" else "nodes"
    crossed = {**body, foreign: [{"name": MACHINE.upper()}]}
    assert facts(crossed, kind)["association"] == "withheld"


@pytest.mark.parametrize("kind", ["relational", "graph", "object", "spatiotemporal"])
def test_a_missing_own_carrier_withholds_even_beside_an_unrelated_unavailable_list(kind):
    # Only the kind's own machines/nodes carrier can establish that the selection is not listed.
    own = "nodes" if kind == "spatiotemporal" else "machines"
    body = {key: value for key, value in machine_body(kind).items() if key != own}
    lone = {**body, "unavailableMachines": [OTHER_MACHINE], "datastore.overallhealth": "Healthy"}
    ack = "acknowledged" if "status" in body else "not_reported"
    assert facts(lone, kind) == {"acknowledgement": ack, "association": "withheld"}
    # The own carrier still distinguishes a genuinely unlisted selection.
    listed = {**lone, own: [{"name": OTHER_MACHINE}]}
    assert facts(listed, kind) == {"acknowledgement": ack, "association": "not_listed"}


def test_a_tile_cache_unavailable_list_alone_still_establishes_its_documented_association():
    assert facts({"unavailableMachines": [OTHER_MACHINE]}, "tile_cache") == {
        "acknowledgement": "not_reported",
        "association": "not_listed",
    }
    assert facts({"unavailableMachines": [NATIVE_MACHINE]}, "tile_cache")["association"] == (
        "reported_unavailable"
    )


def test_status_less_tile_cache_keeps_unavailable_association_without_inventing_machine_facts():
    assert facts(machine_body("tile_cache"), "tile_cache") == {
        "acknowledgement": "not_reported",
        "association": "reported_unavailable",
        "store_health": "Unhealthy",
    }


def test_spatiotemporal_nodes_never_yield_per_node_role_status_or_health():
    assert facts(machine_body("spatiotemporal"), "spatiotemporal") == {
        "acknowledgement": "not_reported",
        "association": "node_listed",
        "store_health": "Healthy",
        "cluster_status": "GREEN",
    }
    machines_only = {"machines": [{"name": NATIVE_MACHINE, "role": "PRIMARY"}], "clusterStatus": "GREEN"}
    assert facts(machines_only, "spatiotemporal") == {
        "acknowledgement": "not_reported",
        "association": "withheld",
    }
    lower = {**machine_body("spatiotemporal"), "clusterStatus": "green"}
    assert facts(lower, "spatiotemporal")["cluster_status"] == "unrecognized"


@pytest.mark.parametrize(
    "change",
    [
        # Contradiction: listed and reported unavailable.
        lambda body: {
            **body,
            "machines": [{"name": NATIVE_MACHINE.lower()}],
            "unavailableMachines": [MACHINE],
        },
        # Unavailable entries are strings only, never invented dictionaries.
        lambda body: {**body, "unavailableMachines": [{"name": NATIVE_MACHINE}]},
        # Casefold duplicates.
        lambda body: {**body, "unavailableMachines": [NATIVE_MACHINE, MACHINE]},
        # A malformed later row withholds instead of choosing a prefix.
        lambda body: {**body, "machines": [*body["machines"], "not-an-object"]},
        # Over the cap.
        lambda body: {**body, "machines": [{"name": f"h{index}"} for index in range(17)]},
    ],
)
def test_malformed_duplicate_contradictory_or_over_cap_carriers_withhold_every_associated_fact(change):
    result = facts(change(machine_body("tile_cache")), "tile_cache")
    assert result == {"acknowledgement": "not_reported", "association": "withheld"}


def test_unlisted_selection_withholds_store_and_cluster_facts():
    body = {**machine_body("relational"), "machines": [{"name": OTHER_MACHINE, "role": "PRIMARY"}]}
    assert facts(body, "relational") == {"acknowledgement": "acknowledged", "association": "not_listed"}
    assert facts({"status": "success"}, "relational") == {
        "acknowledgement": "acknowledged",
        "association": "withheld",
    }


def test_closed_vocabulary_is_exact_and_dotted_keys_are_literal():
    row = {
        "name": NATIVE_MACHINE,
        "role": "Primary",
        "status": "STARTED",
        "machine": {"overallhealth": "Healthy"},
    }
    body = {"status": "succeeded", "machines": [row], "datastore": {"overallhealth": "Healthy"}}
    assert facts(body, "relational") == {
        "acknowledgement": "unrecognized",
        "association": "machine_listed",
        "role": "unrecognized",
        "machine_status": "unrecognized",
        "machine_health": "not_reported",
        "store_health": "not_reported",
    }
    standby = {"machines": [{"name": NATIVE_MACHINE, "role": "STANDBY", "status": "Stopped"}]}
    assert facts(standby, "relational")["role"] == "STANDBY"


def test_validate_all_admits_only_its_acknowledgement():
    assert project_validate_all({"status": "success", "items": [MACHINE]}).model_dump(exclude_none=True) == {
        "acknowledgement": "acknowledged",
        "association": "not_applicable",
    }
    assert project_validate_all({}).acknowledgement == "not_reported"
    assert project_validate_all({"status": "partial"}).acknowledgement == "unrecognized"
