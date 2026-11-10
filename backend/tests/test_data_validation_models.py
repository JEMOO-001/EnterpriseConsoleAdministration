"""Operator-declared selector and grant configuration: fixed roots, strict segments, disabled default."""

import pytest
from pydantic import ValidationError

from app.inventory.data_validation_models import ROOTS, ConfiguredDataStoreMachine
from tests.data_validation_support import PORTAL, configured, selector


def test_default_configuration_is_disabled_with_no_grants_or_selectors():
    settings = configured(
        data_validation_enabled=False, data_validation_grants=[], data_validation_machines=[]
    )
    assert not settings.data_validation_enabled
    assert settings.data_validation_grants == [] and settings.data_validation_machines == []
    defaults = type(settings).model_fields
    assert defaults["data_validation_enabled"].default is False


def test_all_five_declared_kinds_use_the_documented_fixed_roots():
    assert ROOTS == {
        "relational": "enterpriseDatabases",
        "tile_cache": "nosqlDatabases",
        "spatiotemporal": "nosqlDatabases",
        "graph": "nosqlDatabases",
        "object": "cloudStores",
    }
    for kind, root in ROOTS.items():
        machine = ConfiguredDataStoreMachine.model_validate(selector(kind))
        assert machine.root == root and machine.path == f"/{root}/{machine.item_name}"
        # Item and machine names never serialize or appear in repr.
        assert "item_name" not in machine.model_dump() and machine.machine not in repr(machine)


@pytest.mark.parametrize("name", ["DS_HOST_01", "_svc", "host-a.example", "A"])
def test_legitimate_windows_and_underscore_names_are_accepted(name):
    assert (
        ConfiguredDataStoreMachine.model_validate({**selector("relational"), "machine": name}).machine == name
    )


@pytest.mark.parametrize(
    "value",
    [
        ".",
        "..",
        "a..b",
        "host\n",
        "host\r",
        " host",
        "host ",
        "a%2fb",
        "a/b",
        "a\\b",
        "a?b",
        "a#b",
        "",
        "x" * 300,
        7,
    ],
)
@pytest.mark.parametrize("field", ["item_name", "machine"])
def test_selector_segments_refuse_traversal_padding_encoding_and_non_strings(field, value):
    with pytest.raises(ValidationError):
        ConfiguredDataStoreMachine.model_validate({**selector("relational"), field: value})


def test_kind_root_text_cannot_be_configured_and_unknown_kinds_refuse():
    with pytest.raises(ValidationError):
        ConfiguredDataStoreMachine.model_validate({**selector("relational"), "root": "../admin"})
    with pytest.raises(ValidationError):
        ConfiguredDataStoreMachine.model_validate({**selector("relational"), "kind": "kubernetes"})


def test_settings_refuse_ambiguous_selectors_and_foreign_grants():
    duplicate = {**selector("graph", "copy"), "item_name": selector("graph")["item_name"].upper()}
    with pytest.raises(ValidationError):
        configured(data_validation_machines=[selector("graph"), duplicate])
    with pytest.raises(ValidationError):
        configured(data_validation_machines=[selector("graph"), {**selector("object"), "key": "graph"}])
    with pytest.raises(ValidationError):
        configured(data_validation_machines=[{**selector("graph"), "source": "unconfigured"}])
    with pytest.raises(ValidationError):
        configured(
            data_validation_grants=[
                {
                    "portal_url": "https://other.example/portal",
                    "username": "alice",
                    "source": "hosting",
                    "operation": "machine",
                }
            ]
        )
    with pytest.raises(ValidationError):
        configured(
            data_validation_grants=[
                {"portal_url": PORTAL, "username": "alice", "source": "gateway", "operation": "machine"}
            ]
        )
