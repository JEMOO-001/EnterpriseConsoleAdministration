"""A current exact registration gates exchange and real downstream reader composition."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest

from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.monitoring.logs.log_models import LogQuery
from app.monitoring.logs.log_reader import ArcGISLogReader
from app.monitoring.sources import MonitoringSourceResolver
from tests.test_inventory_client import (
    NOW,
    PORTAL,
    PORTAL_TOKEN,
    PUBLIC,
    REFERER,
    SERVER,
    SERVER_TOKEN,
    Recorder,
    Session,
    issued,
)

CONFIGURED = InventoryTarget(
    key="hosting",
    kind="server",
    label="Hosting Server",
    public_url=PUBLIC.base_url,
    admin_url=SERVER.base_url,
)
REGISTRATION = {"id": "registered-server", "url": PUBLIC.base_url, "adminUrl": SERVER.base_url}


async def resolve(
    *, key="hosting", registered=None, organization=None, credential=None, session=None, read_logs=False
):
    lease = session or Session()
    calls = []
    observations = []
    gate = asyncio.Semaphore(4)
    recorder = Recorder(gate)

    async def peer(request):
        calls.append(request)
        if request.url.host == "gis.example":
            assert read_logs and request.url.path == "/server/logs/query"
            assert request.headers["X-Esri-Authorization"] == "Bearer " + SERVER_TOKEN
            return httpx.Response(200, json={"logMessages": [], "hasMore": False})
        assert request.url.host == "portal.example"
        if request.url.path.endswith("generateToken"):
            assert request.method == "POST" and "X-Esri-Authorization" not in request.headers
            form = parse_qs(request.content.decode())
            assert form["token"] == [PORTAL_TOKEN] and form["serverUrl"] == [PUBLIC.base_url]
            body = credential if credential is not None else issued()
        else:
            assert (
                request.method == "GET"
                and request.headers["X-Esri-Authorization"] == "Bearer " + PORTAL_TOKEN
            )
            body = (
                (organization if organization is not None else {"id": "fixture-org"})
                if request.url.path.endswith("/self")
                else (registered if registered is not None else {"servers": [REGISTRATION]})
            )
        body = body(request) if callable(body) else body
        return httpx.Response(200, content=json.dumps(body), headers={"Content-Type": "application/json"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
        client = InventoryClient(http, PORTAL, lease.lease, REFERER, gate, recorder, wall_clock=lambda: NOW)
        source = await MonitoringSourceResolver(client, TargetRegistry([CONFIGURED])).resolve(
            key, observations
        )
        result = None
        if source and read_logs:
            now = datetime.now(UTC)
            result = await ArcGISLogReader(client).read(
                LogQuery(from_time=now - timedelta(minutes=5), to_time=now),
                key,
                target=source.target,
                token=source.token,
            )
    return source, result, calls, observations, recorder


def test_exact_current_registration_exchange_and_log_read_share_real_client_and_trace():
    source, result, calls, observations, recorder = asyncio.run(resolve(read_logs=True))
    assert source.target == SERVER and result.complete and not result.logs
    assert len(calls) == len(recorder.steps) == 4 and len(observations) == 3
    assert all(item.health == "unknown" for item in observations)
    assert SERVER_TOKEN not in repr(source)
    assert PORTAL_TOKEN not in json.dumps([item.model_dump(mode="json") for item in observations])


def test_unconfigured_key_does_not_contact_even_portal():
    source, _, calls, observations, _ = asyncio.run(resolve(key="unknown"))
    assert source is None and not calls and observations[0].availability == "not_configured"


@pytest.mark.parametrize(
    "changes",
    [
        {"url": "https://attacker.test/arcgis"},
        {"adminUrl": "https://attacker.test/admin"},
        {"url": PUBLIC.base_url + "/suffix"},
        {"adminUrl": SERVER.base_url + "?token=private"},
        {"adminUrl": None},
        {"id": "../escape"},
        {"id": "\ud800"},
    ],
)
def test_mismatched_or_unusable_registration_never_exchanges_or_contacts_server(changes):
    source, _, calls, observations, _ = asyncio.run(
        resolve(registered={"servers": [{**REGISTRATION, **changes}]})
    )
    assert source is None and len(calls) == 2
    assert all(request.url.host == "portal.example" and request.method == "GET" for request in calls)
    assert observations[-1].failure == "REGISTRATION_UNVERIFIED"


@pytest.mark.parametrize("rows", [[], [REGISTRATION, REGISTRATION], [REGISTRATION] * 101, "not a list"])
def test_missing_ambiguous_oversized_or_malformed_catalog_does_not_expand_authority(rows):
    source, _, calls, observations, _ = asyncio.run(resolve(registered={"servers": rows}))
    assert source is None and len(calls) == 2 and observations[-1].availability == "unavailable"


def test_http200_denial_records_safe_actual_facts_without_downstream_contact():
    source, _, calls, observations, recorder = asyncio.run(
        resolve(registered={"error": {"code": 403, "message": PORTAL_TOKEN}})
    )
    assert source is None and len(calls) == len(recorder.steps) == 2
    assert (observations[-1].http_status, observations[-1].arcgis_code) == (200, 403)
    assert PORTAL_TOKEN not in observations[-1].model_dump_json()


def test_expired_server_credential_does_not_reject_portal_or_contact_server():
    session = Session()
    source, _, calls, observations, _ = asyncio.run(
        resolve(credential=issued(expires=int(NOW * 1000)), session=session)
    )
    assert source is None and len(calls) == 3 and session.live
    assert observations[-1].failure == "INVALID_RESPONSE"


@pytest.mark.parametrize("identifier", ["\ud800", "org\ufeffhidden"])
def test_unprintable_json_org_identifier_is_safe_unavailable_evidence_before_path_build(identifier):
    source, _, calls, observations, _ = asyncio.run(resolve(organization={"id": identifier}))
    assert source is None and len(calls) == 1
    assert observations[-1].failure == "INVALID_RESPONSE"


def test_invalid_id_duplicate_matching_base_pair_still_prevents_exchange():
    source, _, calls, observations, _ = asyncio.run(
        resolve(
            registered={
                "servers": [REGISTRATION, {**REGISTRATION, "id": None}],
            }
        )
    )
    assert source is None and len(calls) == 2
    assert observations[-1].failure == "REGISTRATION_UNVERIFIED"


def test_trusted_target_rejects_unencodable_segments_with_safe_value_error():
    with pytest.raises(ValueError, match="invalid path segment"):
        SERVER.endpoint("services", "\ud800")


def test_signout_during_exchange_withholds_source_and_prevents_downstream_contact():
    session = Session()

    def end(_):
        session.sign_out()
        return issued()

    with pytest.raises(PortalAuthenticationError):
        asyncio.run(resolve(credential=end, session=session, read_logs=True))
