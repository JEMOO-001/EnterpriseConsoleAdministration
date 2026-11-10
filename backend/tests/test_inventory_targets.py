import pytest

from app.inventory.registry import InventoryTarget, TargetRegistry
from app.inventory.targets import TrustedTarget

PUBLIC = "https://server.test/arcgis"
ADMIN = "https://admin.test:6443/arcgis/admin"


def server(admin_url: str = ADMIN, public_url: str = PUBLIC) -> InventoryTarget:
    return InventoryTarget(
        key="hosting", kind="server", label="Hosting", public_url=public_url, admin_url=admin_url
    )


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


@pytest.mark.parametrize(
    "reported",
    [
        "https://admin.test:6443/arcgis",
        "https://admin.test:6443/arcgis/",
        "https://ADMIN.test:6443/arcgis",
        "https://admin.test:6443/arcgis/admin",
        "https://admin.test:6443/arcgis/admin/",
    ],
)
def test_reported_admin_accepts_the_documented_site_base_and_the_legacy_api_root(reported):
    target = server()
    assert target.admin_site == TrustedTarget("https://admin.test:6443/arcgis")
    assert target.reported_admin(reported)
    assert TargetRegistry([target]).server(PUBLIC, reported) is target
    # Requests still use the configured API root, never the comparison base.
    assert target.admin.endpoint("services") == "https://admin.test:6443/arcgis/admin/services"


@pytest.mark.parametrize(
    "reported",
    [
        "http://admin.test:6443/arcgis",
        "https://admin.test/arcgis",
        "https://admin.test:7443/arcgis",
        "https://other.test:6443/arcgis",
        "https://admin.test.attacker.test:6443/arcgis",
        "https://admin.test:6443",
        "https://admin.test:6443/server",
        "https://admin.test:6443/ArcGIS",
        "https://admin.test:6443/arcgis2",
        "https://admin.test:6443/arcgis/Admin",
        "https://admin.test:6443/arcgis/admin/extra",
        "https://admin.test:6443/arcgis/admin/admin",
        "https://admin.test:6443/arcgis/admin/..",
        "https://admin.test:6443/arcgis%2Fadmin",
        "https://admin.test:6443/arcgis/%61dmin",
        "https://user:secret@admin.test:6443/arcgis",
        "https://admin.test:6443/arcgis?token=sentinel",
        "https://admin.test:6443/arcgis#admin",
        " https://admin.test:6443/arcgis",
        None,
        6443,
        ["https://admin.test:6443/arcgis"],
    ],
)
def test_reported_admin_rejects_other_origins_ports_contexts_encodings_and_credentials(reported):
    target = server()
    assert not target.reported_admin(reported)
    assert TargetRegistry([target]).server(PUBLIC, reported) is None


@pytest.mark.parametrize(
    ("configured", "site"),
    [
        ("https://admin.test:6443/arcgis", None),
        ("https://admin.test:6443/admin", None),
        ("https://admin.test:6443/arcgis/ADMIN", None),
        ("https://admin.test:6443/arcgis/administrator", None),
        ("https://admin.test:6443/web/arcgis/admin", "https://admin.test:6443/web/arcgis"),
    ],
)
def test_only_a_single_terminal_lowercase_admin_with_a_context_derives_a_site_base(configured, site):
    target = server(configured)
    assert target.admin_site == (TrustedTarget(site) if site else None)
    # Without a derived site base, only the exact configured root matches.
    assert target.reported_admin(configured)
    stripped = configured.rsplit("/", 1)[0]
    assert target.reported_admin(stripped) is (site is not None)


def test_documented_site_base_never_overrides_a_public_mismatch_or_a_gateway():
    target = server()
    registry = TargetRegistry([target])
    assert registry.server("https://other.test/arcgis", "https://admin.test:6443/arcgis") is None
    assert registry.server(PUBLIC, None) is None
    gateway = InventoryTarget(key="edge", kind="gateway", label="Edge", public_url=PUBLIC)
    assert gateway.admin_site is None and not gateway.reported_admin("https://server.test")
