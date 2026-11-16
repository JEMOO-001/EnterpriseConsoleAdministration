"""Administration reads and Console-side webhook records.

Licensing is read-only and comes only from the latest saved enterprise inventory
run -- never a live Portal read, and never invented counts. Webhooks are durable
Console-side delivery definitions: creating one stores the definition (and only
a SHA-256 digest of any secret), and testing one records the payload that would
be sent, without sending anything or changing Portal.
"""

from fastapi import APIRouter, Request, Response

from app.administration.models import (
    LicenseEntitlement,
    LicensingSummary,
    Webhook,
    WebhookCreate,
    WebhookDelivery,
    WebhooksPage,
    WebhookTestRequest,
    WebhookTestResult,
)
from app.administration.webhooks import DRY_RUN_NOTE, WebhookStore
from app.api.operations import Changer, DatabaseOps, Reader, record_id, request_body
from app.inventory.snapshots import SnapshotService
from app.operations.policy import not_found

router = APIRouter(prefix="/api", tags=["administration"])
INPUT_ERROR = "Check the webhook name, URL, events, or test event and try again."
NOT_COLLECTED = (
    "No enterprise inventory run has been saved for this operator yet. "
    "Run an enterprise inventory collection first; license counts are reported from that saved run, never invented."
)


@router.get("/administration/licensing", response_model=LicensingSummary)
async def licensing(lease: Reader, operations: DatabaseOps) -> LicensingSummary:
    report = await SnapshotService(operations.database).latest(operations.actor(lease))
    lease.confirm()
    if report is None:
        return LicensingSummary(
            status="not_collected",
            checked_at=None,
            complete=None,
            summary={},
            entitlements=[],
            notes=[NOT_COLLECTED],
        )
    catalog = next((item for item in report.catalogs if item.category == "licenses"), None)
    if catalog is None:
        return LicensingSummary(
            status="not_collected",
            checked_at=report.checked_at,
            complete=None,
            summary={},
            entitlements=[],
            notes=[
                "The latest saved inventory run did not include a license catalog. "
                "Run an enterprise inventory collection first."
            ],
        )
    resources = [resource for resource in report.resources if resource.category == "licenses"]
    summary = next(
        (resource.facts for resource in resources if resource.key == "Portal:licenses:summary"),
        {},
    )
    return LicensingSummary(
        status="collected",
        checked_at=report.checked_at,
        complete=catalog.complete,
        summary=summary,
        entitlements=[
            LicenseEntitlement(name=resource.name, facts=resource.facts)
            for resource in resources
            if resource.key != "Portal:licenses:summary"
        ],
        notes=[
            "License facts are from the latest saved enterprise inventory run, as Portal reported them. "
            "They are not a live license check and no capacity or usability verdict is derived."
        ],
    )


def _store(operations: DatabaseOps) -> WebhookStore:
    return WebhookStore(operations.database)


@router.post("/webhooks", response_model=Webhook, status_code=201)
async def create_webhook(request: Request, lease: Changer, operations: DatabaseOps) -> Webhook:
    body = await request_body(request, WebhookCreate)
    webhook = await _store(operations).create(operations.actor(lease), body)
    lease.confirm()
    return webhook


@router.get("/webhooks", response_model=WebhooksPage)
async def list_webhooks(lease: Reader, operations: DatabaseOps) -> WebhooksPage:
    webhooks = await _store(operations).list_for(operations.actor(lease))
    lease.confirm()
    return WebhooksPage(webhooks=webhooks, total=len(webhooks))


@router.get("/webhooks/{webhook_id}", response_model=Webhook)
async def get_webhook(webhook_id: str, lease: Reader, operations: DatabaseOps) -> Webhook:
    webhook = await _store(operations).get(operations.actor(lease), record_id(webhook_id))
    lease.confirm()
    if webhook is None:
        raise not_found()
    return webhook


@router.get("/webhooks/{webhook_id}/deliveries", response_model=list[WebhookDelivery])
async def webhook_deliveries(
    webhook_id: str, lease: Reader, operations: DatabaseOps
) -> list[WebhookDelivery]:
    found = await _store(operations).get(operations.actor(lease), record_id(webhook_id))
    if found is None:
        raise not_found()
    result = await _store(operations).deliveries_for(operations.actor(lease), webhook_id)
    lease.confirm()
    return result


@router.post("/webhooks/{webhook_id}/test", response_model=WebhookTestResult)
async def test_webhook(
    webhook_id: str, request: Request, lease: Changer, operations: DatabaseOps
) -> WebhookTestResult:
    body = await request_body(request, WebhookTestRequest)
    _, delivery = await _store(operations).test(operations.actor(lease), record_id(webhook_id), body.event)
    lease.confirm()
    return WebhookTestResult(delivery=delivery, note=DRY_RUN_NOTE)


@router.delete("/webhooks/{webhook_id}", status_code=204)
async def delete_webhook(webhook_id: str, lease: Changer, operations: DatabaseOps) -> Response:
    deleted = await _store(operations).delete(operations.actor(lease), record_id(webhook_id))
    lease.confirm()
    if not deleted:
        raise not_found()
    return Response(status_code=204)
