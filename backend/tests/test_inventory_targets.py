import pytest

from app.inventory.targets import TrustedTarget


@pytest.mark.parametrize(
    ("configured", "reported", "canonical"),
    [
        ("https://GIS.EXAMPLE:443/arcgis/", "https://gis.example/arcgis", "https://gis.example/arcgis"),
        (
            "https://gis.internal:6443/arcgis/admin",
            "https://GIS.internal:6443/arcgis/admin/",
            "https://gis.internal:6443/arcgis/admin",
        ),
        (
            "https://[2001:db8::1]:6443/arcgis",
            "https://[2001:0db8::1]:6443/arcgis",
            "https://[2001:db8::1]:6443/arcgis",
        ),
        ("https://127.0.0.1/", "https://127.0.0.1", "https://127.0.0.1"),
    ],
)
def test_exact_configured_target_match(configured, reported, canonical):
    target = TrustedTarget(configured)
    assert target.base_url == canonical
    assert target.matches(reported)


@pytest.mark.parametrize(
    "reported",
    [
        "http://gis.example/arcgis",
        "https://gis.example:6443/arcgis",
        "https://gis.example.attacker.test/arcgis",
        "https://attacker.test/arcgis",
        "https://gis.example/arcgis2",
        "https://gis.example/ArcGIS",
        "https://gis.example/arcgis/admin",
        "https://gis.example/arcgis/../admin",
        "https://gis.example/arcgis/%2e%2e/admin",
        "https://gis.example/arcgis?token=sentinel",
        "https://gis.example@attacker.test/arcgis",
    ],
)
def test_discovery_cannot_expand_configured_trust(reported):
    assert not TrustedTarget("https://gis.example/arcgis").matches(reported)


@pytest.mark.parametrize(
    "value",
    [
        "",
        " https://gis.example/arcgis",
        "https://gis.example\n/arcgis",
        "https://gis.example\t/arcgis",
        "https://gis.example/arcgis#",
        "https://gis.example/arcgis?",
        "https://user:secret@gis.example/arcgis",
        "https://@gis.example/arcgis",
        "https://gis.example:0/arcgis",
        "https://gis.example:65536/arcgis",
        "https://gis.example:/arcgis",
        "https://gis.example\\attacker/arcgis",
        "https://gis.example/arcgis//admin",
        "https://gis.example/./arcgis",
        "https://gis.example/arcgis/..",
        "https://gis.example/%252fadmin",
        "https://gis.example./arcgis",
        "https://bad_host/arcgis",
        "https://-bad.example/arcgis",
        "https://gis.example/arcgis;admin",
        "https://例.example/arcgis",
        "https://[::1]attacker.test/arcgis",
        "https://gis.example/" + "a" * 2048,
    ],
)
def test_ambiguous_configuration_is_rejected_without_echoing_input(value):
    with pytest.raises(ValueError) as caught:
        TrustedTarget(value)
    assert str(caught.value) == "Inventory target must be a plain HTTPS base URL."


def test_endpoint_encodes_one_segment_and_stays_under_exact_base():
    target = TrustedTarget("https://gis.internal:6443/arcgis/admin")
    assert target.endpoint("services", "My Folder", "Roads.MapServer", "status") == (
        "https://gis.internal:6443/arcgis/admin/services/My%20Folder/Roads.MapServer/status"
    )
    assert target.endpoint("services", "اسم") == (
        "https://gis.internal:6443/arcgis/admin/services/%D8%A7%D8%B3%D9%85"
    )
    assert target.endpoint("services", "name?token=secret#fragment") == (
        "https://gis.internal:6443/arcgis/admin/services/name%3Ftoken%3Dsecret%23fragment"
    )


@pytest.mark.parametrize(
    "segment",
    [
        "",
        ".",
        "..",
        "../admin",
        "a/b",
        "a\\b",
        "%2f",
        "%252e",
        "\x00",
        "\x7f",
        "a" * 257,
        "https://attacker.test",
    ],
)
def test_endpoint_rejects_traversal_and_unbounded_segments(segment):
    with pytest.raises(ValueError):
        TrustedTarget("https://gis.example/arcgis").endpoint("services", segment)


def test_endpoint_requires_a_bounded_number_of_segments():
    target = TrustedTarget("https://gis.example/arcgis")
    with pytest.raises(ValueError):
        target.endpoint()
    with pytest.raises(ValueError):
        target.endpoint(*(["a"] * 17))
