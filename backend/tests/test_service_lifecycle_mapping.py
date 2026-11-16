"""Explicit FeatureServer-to-MapServer lifecycle mapping preserves current native evidence fences."""

import asyncio
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.clients.sharing import SharingError
from app.inventory.registry import TargetRegistry
from app.performance.service_lifecycle import _validate_service
from app.performance.service_probe_config import ConfiguredServiceProbe, ServiceProbeRegistry
from tests.operations_support import browser, ok, persisted_text, sign_in, sign_out
from tests.test_performance_service_api import FEATURE, MAP, PRIVATE, SERVER, SERVER_TOKEN, query_calls
from tests.test_performance_service_api import peer as peer
from tests.test_service_lifecycle_api import (
    ENDPOINT,
    REGISTRATIONS,
    assert_private,
    lifecycle_console,
    native_lifecycle,
    probe_count,
)


def configured(**changes):
    return {**FEATURE, "lifecycle_admin_kind": "MapServer", **changes}


def metadata(probe, extensions):
    return {
        "serviceName": probe["service_path"][-1],
        "type": "MapServer",
        "extensions": extensions,
        "capabilities": "",
        "private": PRIVATE,
    }


def extension(enabled=True):
    return {"typeName": "FeatureServer", "enabled": enabled, "properties": {"url": PRIVATE, "user": PRIVATE}}


def mapped_native(peer, probe, *, enabled=True):
    # The fixed synthetic reply mirrors only the explicitly declared admin kind.
    admin, lifecycle = native_lifecycle(peer, {**probe, "service_kind": "MapServer"})
    peer.overrides[admin] = lambda request: ok(metadata(probe, [extension(enabled)]))
    return admin, lifecycle


def test_optional_mapping_preserves_public_query_target_and_default_mapserver_behavior():
    assert ConfiguredServiceProbe(**FEATURE).lifecycle_admin_kind is None
    assert ConfiguredServiceProbe(**MAP).lifecycle_admin_kind is None
    mapped = ConfiguredServiceProbe(**configured())
    assert mapped.service_kind == "FeatureServer" and mapped.lifecycle_admin_kind == "MapServer"
    assert mapped.layer_segments == ("rest", "services", "Synthetic", "PrivateRoads", "FeatureServer", "0")
    _validate_service(ConfiguredServiceProbe(**MAP), {"serviceName": "PrivateRoads", "type": "MapServer"})


@pytest.mark.parametrize(
    "invalid", ["FeatureServer", "mapserver", "", "https://outside.invalid", True, 1, {}]
)
def test_invalid_mapping_cannot_become_a_destination_or_coerced_kind(invalid):
    with pytest.raises(ValidationError) as error:
        ConfiguredServiceProbe(**configured(lifecycle_admin_kind=invalid))
    assert "input_value" not in str(error.value)


@pytest.mark.parametrize("bypass", ["copy", "construct"])
def test_prebuilt_models_are_revalidated_before_a_mapping_can_enter_the_registry(bypass):
    if bypass == "copy":
        model = ConfiguredServiceProbe(**configured()).model_copy(
            update={"lifecycle_admin_kind": "FeatureServer"}
        )
    else:
        model = ConfiguredServiceProbe.model_construct(**configured(lifecycle_admin_kind="FeatureServer"))
    with pytest.raises(ValidationError):
        ServiceProbeRegistry([model], TargetRegistry([SERVER]))


@pytest.mark.parametrize("enabled", [True, "true"])
def test_extension_admission_accepts_documented_enabled_forms_at_exact_list_bound(enabled):
    probe = ConfiguredServiceProbe(**configured())
    entries = [
        {"typeName": "KmlServer", "enabled": PRIVATE, "properties": {"credential": PRIVATE}}
        for _ in range(63)
    ] + [extension(enabled)]
    _validate_service(probe, metadata(configured(), entries))


@pytest.mark.parametrize(
    "entries",
    [
        None,
        {},
        [],
        [extension(False)],
        [extension("false")],
        [extension(1)],
        [extension("TRUE")],
        [extension(" true")],
        [extension(None)],
        [extension(), extension()],
        [{"typeName": "featureserver", "enabled": True}],
        [extension(), None],
        [extension(), {"typeName": "", "enabled": True}],
        [extension(), {"typeName": "Invalid\nName"}],
        [extension(), {"typeName": "NonAsciié"}],
        [extension(), {"typeName": "x" * 81}],
        [extension()] + [{"typeName": "Other"} for _ in range(64)],
    ],
)
def test_malformed_disabled_or_ambiguous_extension_evidence_refuses_the_complete_service(entries):
    with pytest.raises(SharingError):
        _validate_service(ConfiguredServiceProbe(**configured()), metadata(configured(), entries))


@pytest.mark.parametrize("path", [("PrivateRoads",), ("Synthetic", "PrivateRoads")])
@pytest.mark.parametrize("enabled", [True, "true"])
def test_explicit_mapping_reads_only_same_declared_admin_path_under_existing_eight_call_fence(
    peer, isolated_operation_storage, path, enabled
):
    probe = configured(service_path=path)
    admin, lifecycle = mapped_native(peer, probe, enabled=enabled)
    peer.overrides[lifecycle] = lambda request: ok(
        {
            "lifecycleinfos": [
                {"type": "created", "timestamp": 0, "user": PRIVATE},
                {"type": "edited", "timestamp": 253402300799999, "path": PRIVATE},
            ],
            "lastmodified": 0,
        }
    )

    async def run():
        async with lifecycle_console(probe) as env, browser(env.app) as client:
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params={"probe": probe["key"]})
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["probe"] == probe["key"] and result["source"] == probe["source"]
            assert result["events"][0]["reported_at"] == result["last_modified_at"] == "1970-01-01T00:00:00Z"
            assert datetime.fromisoformat(result["events"][1]["reported_at"]) == datetime(
                9999, 12, 31, 23, 59, 59, 999000, tzinfo=UTC
            )
            assert result["history_coverage"] == result["physical_continuity"] == "not_established"
            assert "lifecycle_admin_kind" not in result and "extensions" not in result
            attempted = peer.calls[before:]
            assert [request.url.path for request in attempted] == [
                "/portal/sharing/rest/portals/self",
                "/portal/sharing/rest/portals/org1/servers",
                "/portal/sharing/rest/generateToken",
                admin,
                lifecycle,
                admin,
                "/portal/sharing/rest/portals/self",
                "/portal/sharing/rest/portals/org1/servers",
            ]
            assert all(".FeatureServer" not in request.url.path for request in attempted)
            assert not query_calls(peer) and await probe_count(env.app) == 0
            for request in attempted:
                if request.url.path in (admin, lifecycle):
                    assert request.method == "GET" and dict(request.url.params) == {"f": "json"}
                    assert request.headers["x-esri-authorization"] == f"Bearer {SERVER_TOKEN}"
                    assert not request.headers.get("cookie") and not request.content
            trace = await client.get("/api/traces/" + response.headers["x-console-trace-id"])
            assert trace.status_code == 200 and trace.json()["trace"]["status"] == "succeeded"
            assert len(trace.json()["steps"]) == 8
            assert_private(response)
            assert_private(trace)
            assert all(
                value not in persisted_text(isolated_operation_storage)
                for value in (PRIVATE, SERVER_TOKEN, "PrivateRoads")
            )

    asyncio.run(run())


@pytest.mark.parametrize("extra", [{}, {"lifecycle_admin_kind": None}])
def test_absent_or_explicit_null_feature_mapping_never_guesses_a_native_admin_target(peer, extra):
    probe = {**FEATURE, **extra}

    async def run():
        async with lifecycle_console(probe) as env, browser(env.app) as client:
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params={"probe": probe["key"]})
            assert (
                response.status_code == 503
                and response.json()["code"] == "SERVICE_LIFECYCLE_UNSUPPORTED_KIND"
            )
            assert len(peer.calls) == before and "events" not in response.json()
            assert_private(response)

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["before", "after"])
def test_missing_or_revoked_feature_extension_withholds_lifecycle_without_fallback(peer, phase):
    probe = configured()
    admin, lifecycle = mapped_native(peer, probe)
    seen = 0

    def reply(request):
        nonlocal seen
        seen += 1
        if phase == "before":
            return ok({"serviceName": "PrivateRoads", "type": "MapServer"})
        return ok(metadata(probe, [extension(seen == 1)]))

    peer.overrides[admin] = reply

    async def run():
        async with lifecycle_console(probe) as env, browser(env.app) as client:
            await sign_in(client)
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params={"probe": probe["key"]})
            assert (
                response.status_code == 503
                and response.json()["code"] == "SERVICE_LIFECYCLE_SOURCE_NOT_VERIFIED"
            ), response.text
            attempted = peer.calls[before:]
            assert len(attempted) == (4 if phase == "before" else 6)
            assert len([request for request in attempted if request.url.path == lifecycle]) == (
                0 if phase == "before" else 1
            )
            assert "events" not in response.json() and not query_calls(peer)
            assert_private(response)

    asyncio.run(run())


def test_revoked_mapping_after_native_response_is_a_current_configuration_refusal(peer):
    probe = configured()
    _, lifecycle = mapped_native(peer, probe)

    async def run():
        async with lifecycle_console(probe) as env, browser(env.app) as client:
            await sign_in(client)
            original = peer.overrides[lifecycle]

            def changed(request):
                env.settings.service_probes = [
                    env.settings.service_probes[0].model_copy(update={"lifecycle_admin_kind": None})
                ]
                return original(request)

            peer.overrides[lifecycle] = changed
            response = await client.get(ENDPOINT, params={"probe": probe["key"]})
            assert (
                response.status_code == 409
                and response.json()["code"] == "SERVICE_LIFECYCLE_CONFIGURATION_CHANGED"
            ), response.text
            assert "events" not in response.json() and not query_calls(peer)
            assert_private(response)

    asyncio.run(run())


def test_mapped_feature_events_still_require_final_registration_identity(peer):
    probe = configured()
    _, lifecycle = mapped_native(peer, probe)
    original = peer.overrides[REGISTRATIONS]
    seen = 0

    def changed(request):
        nonlocal seen
        seen += 1
        return (
            original(request)
            if seen == 1
            else ok(
                {
                    "servers": [
                        {
                            "id": "replacement-registration",
                            "url": SERVER.public_url,
                            "adminUrl": SERVER.admin_url,
                        }
                    ]
                }
            )
        )

    peer.overrides[REGISTRATIONS] = changed

    async def run():
        async with lifecycle_console(probe) as env, browser(env.app) as client:
            await sign_in(client)
            response = await client.get(ENDPOINT, params={"probe": probe["key"]})
            assert (
                response.status_code == 503
                and response.json()["code"] == "SERVICE_LIFECYCLE_SOURCE_NOT_VERIFIED"
            ), response.text
            assert len([request for request in peer.calls if request.url.path == lifecycle]) == 1
            assert "events" not in response.json() and not query_calls(peer)
            assert_private(response)

    asyncio.run(run())


def test_signout_during_mapped_native_read_withholds_events_and_releases_resources(peer):
    probe = configured()
    _, lifecycle = mapped_native(peer, probe)

    async def run():
        async with lifecycle_console(probe) as env, browser(env.app) as client:
            await sign_in(client)
            reached, release = asyncio.Event(), asyncio.Event()
            original = peer.overrides[lifecycle]

            async def held(request):
                reached.set()
                await release.wait()
                return original(request)

            peer.overrides[lifecycle] = held
            task = asyncio.create_task(client.get(ENDPOINT, params={"probe": probe["key"]}))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    await sign_out(client)
                    release.set()
                    response = await task
                assert response.status_code == 401 and "events" not in response.json()
                assert not query_calls(peer)
                assert_private(response)
                assert env.app.state.connections._request_gate._value == 8
                assert env.app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
