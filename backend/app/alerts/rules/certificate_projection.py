"""Validate the exact saved producer contract before projecting historical expiry."""

import json
import re
from datetime import UTC, datetime

from app.alerts.rules.certificate_models import MAX_RESOURCES, CertificateEvidence
from app.inventory.certificate_expiry import expiry_band
from app.inventory.gateway_certificate import CERTIFICATE_SOURCE
from app.operations.records import Actor

TLS_SOURCE = "network/configured-gateway/tls"


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError("Non-JSON number.")


def body(payload, size):
    if not isinstance(payload, str) or len(payload.encode()) > size:
        raise ValueError("Unusable saved payload.")
    value = json.loads(payload, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    if type(value) is not dict:
        raise ValueError("Expected an object.")
    return value


def identifier(value):
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{32}", value) is None:
        raise ValueError("Unusable saved reference.")
    return value


def integer(value, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("Unusable saved integer.")
    return value


def instant(value):
    if (
        not isinstance(value, str)
        or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})",
            value,
        )
        is None
    ):
        raise ValueError("Unusable saved time.")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("Naive saved time.")
    return result.astimezone(UTC)


def job_link(row, checked_at):
    if (
        row.started_at is None
        or row.finished_at is None
        or not (row.created_at <= row.started_at <= row.finished_at <= checked_at)
    ):
        raise ValueError("Unusable job chronology.")
    value = body(row.result, 2048)
    identifier(value["snapshot_id"])
    observed = instant(value["checked_at"])
    integer(value["resources"], MAX_RESOURCES)
    integer(value["request_count"], 120)
    if type(value["limited"]) is not bool or not row.started_at <= observed <= row.finished_at:
        raise ValueError("Unusable job result.")
    return value


def report_resources(row, link, actor: Actor):
    value = body(row.report, 512 * 1024)
    if (
        value["id"] != row.id
        or row.id != link["snapshot_id"]
        or value["actor"] != actor.username
        or value["portal_url"] != actor.portal
        or instant(value["checked_at"]) != row.checked_at
        or row.checked_at != instant(link["checked_at"])
        or type(value["limited"]) is not bool
        or value["limited"] != link["limited"]
        or integer(value["request_count"], 120) != link["request_count"]
    ):
        raise ValueError("Unusable snapshot correlation.")
    resources = value["resources"]
    if type(resources) is not list or len(resources) != link["resources"]:
        raise ValueError("Unusable resource list.")
    keys = set()
    for resource in resources:
        if type(resource) is not dict:
            raise ValueError("Unusable resource.")
        key = resource.get("key")
        if not isinstance(key, str) or not 1 <= len(key) <= 256 or key in keys:
            raise ValueError("Unusable or duplicate resource key.")
        keys.add(key)
    return resources


def resource_evidence(resource, collected_at, finished_at):
    if resource.get("category") != "gateways":
        return None
    target = resource["target"]
    if not isinstance(target, str) or re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", target) is None:
        raise ValueError("Unusable configured target key.")
    if resource["key"] != "gateway:" + target:
        raise ValueError("Unusable gateway identity.")
    unknown = CertificateEvidence(
        target=target, observed_at=None, valid_from=None, valid_until=None, band="unknown"
    )
    observations = resource["observations"]
    if type(observations) is not list or len(observations) > 20:
        return unknown
    sources = {}
    for observation in observations:
        if type(observation) is not dict:
            return unknown
        source = observation.get("source")
        if not isinstance(source, str) or len(source) > 128 or source in sources:
            return unknown
        sources[source] = observation
    certificate, tls = sources.get(CERTIFICATE_SOURCE), sources.get(TLS_SOURCE)
    if certificate is None:
        return unknown
    read_at = instant(certificate["checked_at"])
    if not collected_at <= read_at <= finished_at:
        return unknown
    unknown = unknown.model_copy(update={"observed_at": read_at})
    if certificate.get("availability") != "observed" or tls is None:
        return unknown
    if (
        tls.get("health") != "healthy"
        or tls.get("availability") != "observed"
        or tls.get("failure") is not None
        or not collected_at <= instant(tls["checked_at"]) <= read_at
    ):
        return unknown
    facts = resource["facts"]
    if type(facts) is not dict or len(facts) > 128:
        return unknown
    start, end = instant(facts["TLS valid from"]), instant(facts["TLS valid until"])
    if not start <= read_at < end:
        return unknown
    band = expiry_band(end - read_at)
    expected = {
        "normal": ("healthy", None),
        "warning": ("degraded", "CERTIFICATE_EXPIRY_WARNING"),
        "critical": ("degraded", "CERTIFICATE_EXPIRY_CRITICAL"),
    }[band]
    if (certificate.get("health"), certificate.get("failure")) != expected:
        return unknown
    return CertificateEvidence(
        target=target, observed_at=read_at, valid_from=start, valid_until=end, band=band
    )
