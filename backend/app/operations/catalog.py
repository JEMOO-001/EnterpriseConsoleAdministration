"""The allowlisted vocabulary of operation records and the classification of failures.

Records store these codes, fixed sentences, integer HTTP/ArcGIS codes, and validated 32-hex
targets. Upstream error text is never stored or shown: a safe classification is preferred to
repeating a message that could contain a secret or a private subject.
"""

import asyncio
import ssl
from enum import StrEnum

import httpx
from fastapi.exceptions import RequestValidationError

from app.auth.errors import ConsoleAuthError
from app.clients import endpoints
from app.clients.observer import RequestSpan
from app.clients.sharing import PortalAuthenticationError, SharingError
from app.operations.errors import ErrorClass as ErrorClass
from app.operations.errors import OperationsError
from app.storage.database import StorageUnavailable


class Operation(StrEnum):
    CONTENT_SEARCH = "content.search"
    CONTENT_DETAIL = "content.detail"
    CONTENT_SHARING = "content.sharing"
    CONTENT_VALIDATION = "content.validation"
    CONTENT_SHARING_MATRIX = "content.sharing_matrix"
    GROUP_SHARING_IMPACT = "content.group_sharing_impact"
    GROUP_SHARING_DEPENDENCIES = "content.group_sharing_dependencies"
    GROUP_SHARING_PREVIEW = "content.group_sharing_preview"
    GROUP_SHARING_APPLY = "content.group_sharing_apply"
    GROUP_SHARING_RECOVERY = "content.group_sharing_recovery"
    GROUP_SHARING_APPROVAL = "content.group_sharing_approval"
    GROUP_SHARING_APPROVAL_REVOKE = "content.group_sharing_approval_revoke"
    DEPENDENCIES_INSPECT = "dependencies.inspect"
    REFERENCE_INDEX_BATCH = "references.index_batch"
    REFERENCE_LOOKUP = "references.lookup"
    REFERENCE_URL_LOOKUP = "references.url_lookup"
    REFERENCE_REFRESH = "references.refresh"
    ACCESS_INVESTIGATE = "access.investigate"
    ACCESS_USER_TRACE = "access.user_trace"
    DIRECTORY_USERS = "directory.users"
    DIRECTORY_USER = "directory.user_detail"
    DIRECTORY_GROUPS = "directory.groups"
    DIRECTORY_GROUP = "directory.group"
    DIRECTORY_GROUP_MEMBERS = "directory.group_members"
    DIRECTORY_ROLES = "directory.roles"
    DIRECTORY_ORGANIZATION = "directory.organization"
    DIRECTORY_IDENTITY_PROVIDERS = "directory.identity_providers"
    INVESTIGATION_TIMELINE = "monitoring.investigation_timeline"
    INVENTORY_COLLECT = "inventory.collect"
    LOGS_QUERY = "logs.query"
    MONITORING_REPORTS = "monitoring.reports"
    MONITORING_REPORT = "monitoring.report"
    MONITORING_LOG_SETTINGS = "monitoring.log_settings"
    LOG_DEBUG_PREVIEW = "monitoring.log_debug_preview"
    LOG_DEBUG_APPLY = "monitoring.log_debug_apply"
    LOG_DEBUG_RECHECK = "monitoring.log_debug_recheck"
    DATA_VALIDATION_PREVIEW = "inventory.data_validation_preview"
    DATA_VALIDATION_APPLY = "inventory.data_validation_apply"
    PORTAL_HEALTH = "jobs.portal_health"
    ENTERPRISE_INVENTORY = "jobs.enterprise_inventory"
    MONITORING_COLLECTION = "jobs.monitoring_collection"
    METRIC_COLLECTION = "jobs.metric_collection"
    PERFORMANCE_INFORMATION = "performance.portal_information"
    PERFORMANCE_SEARCH = "performance.portal_search"
    PERFORMANCE_SERVER_INFORMATION = "performance.server_information"
    PERFORMANCE_SERVICE_EMPTY_COUNT = "performance.service_empty_count"
    PERFORMANCE_SERVICE_LIFECYCLE = "performance.service_lifecycle"
    PERFORMANCE_OBSERVED_SERVICE_QUERY = "performance.observed_service_query"


# Signed-in Console reads that record a trace. Anonymous reads, sign-in, public health
# overviews, and reads of operation history itself are deliberately not recorded.
LOG_DEBUG_OPERATIONS = frozenset(
    (
        Operation.LOG_DEBUG_PREVIEW,
        Operation.LOG_DEBUG_APPLY,
        Operation.LOG_DEBUG_RECHECK,
    )
)
LOG_DEBUG_EDIT_ENDPOINTS = frozenset(
    (
        "portaladmin/logs/settings/edit",
        "serveradmin/logs/settings/edit",
    )
)
LOG_DEBUG_RECOVERY = (
    "Read the saved logging action and recheck its evidence. Do not repeat the native edit; "
    "an interrupted request may already have reached the source."
)
DATA_VALIDATION_OPERATIONS = frozenset((Operation.DATA_VALIDATION_PREVIEW, Operation.DATA_VALIDATION_APPLY))
# Governed sharing mutations are recorded traces, not reads.
GROUP_SHARING_MUTATION_OPERATIONS = frozenset(
    (
        Operation.GROUP_SHARING_PREVIEW,
        Operation.GROUP_SHARING_APPLY,
        Operation.GROUP_SHARING_RECOVERY,
        Operation.GROUP_SHARING_APPROVAL,
        Operation.GROUP_SHARING_APPROVAL_REVOKE,
    )
)
DATA_VALIDATION_ENDPOINTS = frozenset(
    (
        "serveradmin/data/validateAllDataItems",
        "serveradmin/data/items/{root}/{item}/machines/{machine}/validate",
    )
)
DATA_VALIDATION_RECOVERY = (
    "Read the saved Data Store validation status. Do not repeat the request: the Server may "
    "have started or finished the validation, and the Console never retries it."
)
# Signed-in reads that receive the operator's own private reverse-reference index.
REFERENCE_OPERATIONS = frozenset(
    (
        Operation.REFERENCE_INDEX_BATCH,
        Operation.REFERENCE_LOOKUP,
        Operation.REFERENCE_REFRESH,
        Operation.REFERENCE_URL_LOOKUP,
    )
)
READ_OPERATIONS = frozenset(
    operation
    for operation in Operation
    if not operation.startswith("jobs.")
    and operation not in LOG_DEBUG_OPERATIONS
    and operation not in DATA_VALIDATION_OPERATIONS
    and operation not in GROUP_SHARING_MUTATION_OPERATIONS
)

OPERATION_TITLES = {
    Operation.PERFORMANCE_INFORMATION: "Portal information performance probe",
    Operation.PERFORMANCE_SEARCH: "Portal search performance probe",
    Operation.PERFORMANCE_SERVER_INFORMATION: "Configured Server information performance probe",
    Operation.PERFORMANCE_SERVICE_EMPTY_COUNT: "Configured service empty-count performance probe",
    Operation.PERFORMANCE_SERVICE_LIFECYCLE: "Current configured MapServer lifecycle markers",
    Operation.PERFORMANCE_OBSERVED_SERVICE_QUERY: "Observed service query cohort capture",
    Operation.CONTENT_SEARCH: "Content search",
    Operation.CONTENT_DETAIL: "Item details",
    Operation.CONTENT_SHARING: "Visible item group sharing",
    Operation.CONTENT_VALIDATION: "Content validation",
    Operation.CONTENT_SHARING_MATRIX: "Content sharing matrix",
    Operation.GROUP_SHARING_IMPACT: "Read-only group sharing impact inspection",
    Operation.GROUP_SHARING_DEPENDENCIES: "Read-only share-with-dependencies plan",
    Operation.GROUP_SHARING_PREVIEW: "Save governed group sharing preview",
    Operation.GROUP_SHARING_APPLY: "Apply governed group sharing change",
    Operation.GROUP_SHARING_RECOVERY: "Save governed group sharing recovery preview",
    Operation.GROUP_SHARING_APPROVAL: "Record in-Console group sharing approval",
    Operation.GROUP_SHARING_APPROVAL_REVOKE: "Revoke in-Console group sharing approval",
    Operation.DEPENDENCIES_INSPECT: "Dependency inspection",
    Operation.REFERENCE_INDEX_BATCH: "Reverse-reference index batch",
    Operation.REFERENCE_LOOKUP: "Reverse-reference lookup",
    Operation.REFERENCE_URL_LOOKUP: "URL reference check over indexed sources",
    Operation.REFERENCE_REFRESH: "Refresh indexed item references",
    Operation.ACCESS_INVESTIGATE: "Access investigation",
    Operation.ACCESS_USER_TRACE: "Access trace for a named user",
    Operation.DIRECTORY_USERS: "User search",
    Operation.DIRECTORY_USER: "User profile",
    Operation.DIRECTORY_GROUPS: "Group search",
    Operation.DIRECTORY_GROUP: "Group details",
    Operation.DIRECTORY_GROUP_MEMBERS: "Group members",
    Operation.DIRECTORY_ROLES: "Custom roles",
    Operation.DIRECTORY_ORGANIZATION: "Portal organization summary",
    Operation.DIRECTORY_IDENTITY_PROVIDERS: "Portal identity providers",
    Operation.PORTAL_HEALTH: "Portal health collection",
    Operation.INVENTORY_COLLECT: "Enterprise inventory collection",
    Operation.ENTERPRISE_INVENTORY: "Enterprise inventory collector",
    Operation.MONITORING_COLLECTION: "Private monitoring collector",
    Operation.METRIC_COLLECTION: "Private native metric collector",
    Operation.LOGS_QUERY: "Log inspection",
    Operation.MONITORING_REPORTS: "Existing usage report catalog",
    Operation.MONITORING_REPORT: "Existing usage report inspection",
    Operation.MONITORING_LOG_SETTINGS: "Current native logging settings",
    Operation.INVESTIGATION_TIMELINE: "Unified item investigation timeline",
    Operation.LOG_DEBUG_PREVIEW: "Preview temporary detailed logging",
    Operation.LOG_DEBUG_APPLY: "Apply temporary detailed logging",
    Operation.LOG_DEBUG_RECHECK: "Recheck temporary logging evidence",
    Operation.DATA_VALIDATION_PREVIEW: "Preview Data Store validation",
    Operation.DATA_VALIDATION_APPLY: "Request Data Store validation",
}

STEP_NAMES = {
    endpoints.SEARCH: "Search Portal content",
    endpoints.ITEM: "Read item metadata",
    endpoints.ITEM_DATA: "Read item configuration",
    endpoints.ITEM_GROUPS: "Read item group sharing",
    endpoints.USERS: "Search users",
    endpoints.USER: "Read user profile",
    endpoints.GROUPS: "Search groups",
    endpoints.GROUP: "Read group",
    endpoints.GROUP_MEMBERS: "Read group members",
    endpoints.ROLES: "Read custom roles",
    endpoints.ORGANIZATION: "Read Portal organization",
    endpoints.OTHER: "Portal Sharing API request",
    endpoints.PORTAL_HEALTH: "Portal health endpoint",
    endpoints.SHARING_INFO: "Sharing API information",
    endpoints.SHARING_ROOT: "Sharing API root information",
    "sharing/rest/portals/{portalId}/servers": "Discover federated servers",
    "sharing/rest/generateToken": "Exchange a server-scoped credential",
    "portaladmin/logs/settings": "Read current Portal logging settings",
    "serveradmin/logs/settings": "Read current Server logging settings",
    "portaladmin/logs/settings/edit": "Apply fixed temporary Portal logging settings",
    "serveradmin/logs/settings/edit": "Apply fixed temporary Server logging settings",
    "sharing/rest/community/self": "Verify backend collector identity",
    "portaladmin/machines": "Read Portal machine catalog",
    "portaladmin/machines/status/{machine}": "Inspect Portal machine readiness",
    "portaladmin/{certificateScope}/sslCertificates": "Read Portal certificate catalog",
    "portaladmin/{certificateScope}/sslCertificates/{alias}": "Inspect Portal certificate validity",
    "server/rest/info/healthcheck": "Inspect Server request readiness",
    "server/rest/info": "Read configured Server information",
    "service/rest/services/{service}/{type}/{layer}": "Verify configured service layer query capability",
    "service/rest/services/{service}/{type}/{layer}/query": "Run fixed configured service empty-count query",
    "serveradmin/services": "Read Server service catalog",
    "serveradmin/services/{folder}": "Read a service folder",
    "serveradmin/services/{service}": "Read safe service settings",
    "serveradmin/services/{service}/status": "Inspect service runtime",
    "serveradmin/services/{service}/lifecycleinfos": "Read current configured service lifecycle markers",
    "serveradmin/machines": "Read Server machine catalog",
    "serveradmin/machines/{machine}/status": "Inspect Server machine runtime",
    "serveradmin/machines/{machine}/sslcertificates": "Read Server certificate catalog",
    "serveradmin/machines/{machine}/sslcertificates/{alias}": "Inspect Server certificate validity",
    "serveradmin/data/findItems": "Inspect data registrations",
    "serveradmin/data/validateAllDataItems": "Request validation of every registered data item",
    "serveradmin/data/items/{root}/{item}/machines/{machine}/validate": "Request configured Data Store machine validation",
    "network/configured-gateway/dns": "Resolve a configured gateway",
    "network/configured-gateway/tls": "Inspect a configured gateway TLS connection",
    "portaladmin/logs/query": "Query Portal logs",
    "serveradmin/logs/query": "Query Server logs",
    "serveradmin/usagereports": "Read existing usage report catalog",
    "serveradmin/usagereports/{report}": "Read existing usage report definition",
    "serveradmin/usagereports/{report}/data": "Read existing usage report data",
}


# (what happened, how to recover) for each class; fixed text only.
GUIDANCE: dict[ErrorClass, tuple[str, str]] = {
    ErrorClass.NETWORK: (
        "The Portal request timed out or a connection could not be established.",
        "Check connectivity from the Console host to the configured Portal; read-only requests can be retried.",
    ),
    ErrorClass.TLS: (
        "A verified TLS connection to the Portal could not be established.",
        "Check the Portal certificate chain and the certificates trusted by the Console host.",
    ),
    ErrorClass.AUTH_TOKEN: (
        "Portal rejected the signed-in session token.",
        "Sign in again. The Console does not renew or retry rejected credentials.",
    ),
    ErrorClass.SESSION_ENDED: (
        "The Console session ended before the operation finished; its result was withheld.",
        "Sign in again and repeat the operation.",
    ),
    ErrorClass.PERMISSION: (
        "Required access was unavailable for this identity.",
        "Check the identity's required privileges, current source read grants and access rules.",
    ),
    ErrorClass.NOT_FOUND: (
        "Portal reported that the requested resource was not found.",
        "Check the identifier; the resource may have been deleted.",
    ),
    ErrorClass.NOT_VISIBLE: (
        "The resource is not visible to this identity; missing and protected resources look alike.",
        "Check the identifier and the identity's access to the resource.",
    ),
    ErrorClass.PORTAL_API_ERROR: (
        "ArcGIS returned an error inside the response body.",
        "Review the identity's permissions and the Portal logs; HTTP 200 alone does not establish success.",
    ),
    ErrorClass.SERVER_ERROR: (
        "The Portal returned a server error.",
        "Inspect Portal and gateway logs, then retry.",
    ),
    ErrorClass.HTTP_RESPONSE: (
        "The Portal returned an unexpected HTTP response; redirects are not followed.",
        "Verify the endpoint and the Web Adaptor rules.",
    ),
    ErrorClass.INVALID_RESPONSE: (
        "The Portal response did not match the expected structure.",
        "Check for a sign-in page or a proxy response at this endpoint.",
    ),
    ErrorClass.RESPONSE_LIMIT: (
        "The Portal response exceeded the Console size limit.",
        "Narrow the request, or check for an unexpected proxy response.",
    ),
    ErrorClass.VALIDATION: (
        "The request input was rejected before any Portal request was sent.",
        "Correct the input and try again.",
    ),
    ErrorClass.TIMEOUT: (
        "The operation exceeded its time budget.",
        "Retry later, and check Portal responsiveness if this repeats.",
    ),
    ErrorClass.CANCELLED: (
        "The operation was cancelled before it finished.",
        "Start a new run if the result is still needed.",
    ),
    ErrorClass.INTERRUPTED: (
        "The operation stopped before it finished because its request or the Console process ended.",
        "Repeat the operation; read-only work is safe to run again.",
    ),
    ErrorClass.STORAGE: (
        "Operation storage was unavailable.",
        "Check the Console database in self-health.",
    ),
    ErrorClass.CONSOLE_INTERNAL: (
        "The Console failed while handling this operation.",
        "Inspect the Console server log for this trace ID.",
    ),
    ErrorClass.SOURCE_UNVERIFIED: (
        "The required current source admission could not be verified; the requested result was withheld.",
        "Check the configured source, current registration and required access/capabilities, then retry.",
    ),
}

_SHARING_CODES = {
    "SERVICE_LIFECYCLE_SERVICE_NOT_VERIFIED": ErrorClass.SOURCE_UNVERIFIED,
    "PROBE_ADMISSION_TIMEOUT": ErrorClass.TIMEOUT,
    # The item sharing service's own observation budget, not a native transport timeout.
    "ITEM_SHARING_TIMEOUT": ErrorClass.TIMEOUT,
    # A reverse-reference operation's own expired observation budget (lookup, batch before a
    # verified page, refresh, URL check); a native transport TIMEOUT stays NETWORK below.
    "REFERENCE_OBSERVATION_TIMEOUT": ErrorClass.TIMEOUT,
    "NOT_VISIBLE": ErrorClass.NOT_VISIBLE,
    "TIMEOUT": ErrorClass.NETWORK,
    "CONNECTION": ErrorClass.NETWORK,
    "ARCGIS_ERROR": ErrorClass.PORTAL_API_ERROR,
    "HTTP_RESPONSE": ErrorClass.HTTP_RESPONSE,
    "INVALID_RESPONSE": ErrorClass.INVALID_RESPONSE,
    "RESPONSE_LIMIT": ErrorClass.RESPONSE_LIMIT,
    "INVALID_INPUT": ErrorClass.VALIDATION,
}

# Failure codes that clients report without raising (health probes and ArcGIS error bodies).
_REPORTED_FAILURES = {
    "PROBE_ADMISSION_TIMEOUT": ErrorClass.TIMEOUT,
    "TLS": ErrorClass.TLS,
    "TIMEOUT": ErrorClass.NETWORK,
    "CONNECTION": ErrorClass.NETWORK,
    "PERMISSION": ErrorClass.PERMISSION,
    "AUTH_REQUIRED": ErrorClass.PERMISSION,
    "HTTP_SERVER": ErrorClass.SERVER_ERROR,
    "HTTP_RESPONSE": ErrorClass.HTTP_RESPONSE,
    "INVALID_RESPONSE": ErrorClass.INVALID_RESPONSE,
    "UNEXPECTED_STATUS": ErrorClass.INVALID_RESPONSE,
    "RESPONSE_LIMIT": ErrorClass.RESPONSE_LIMIT,
    "ARCGIS_ERROR": ErrorClass.PORTAL_API_ERROR,
}


def _tls_failure(error: BaseException) -> bool:
    seen = 0
    while error is not None and seen < 8:
        if isinstance(error, ssl.SSLError):
            return True
        error, seen = error.__cause__ or error.__context__, seen + 1
    return False


def classify_span(span: RequestSpan, error: BaseException | None) -> ErrorClass | None:
    """None when the exchange succeeded; otherwise the class of its failure."""

    if isinstance(error, OperationsError) and error.code in (
        "LOG_CONTEXT_SOURCE_NOT_VERIFIED",
        "LOG_SETTINGS_SOURCE_NOT_VERIFIED",
        "SERVICE_LIFECYCLE_SOURCE_NOT_VERIFIED",
        "SERVICE_LIFECYCLE_CONFIGURATION_CHANGED",
        "SERVICE_LIFECYCLE_UNAVAILABLE",
        "SERVICE_LIFECYCLE_UNSUPPORTED_KIND",
        "SERVICE_LIFECYCLE_CLOCK_CHANGED",
    ):
        return ErrorClass.SOURCE_UNVERIFIED
    if isinstance(error, OperationsError) and error.code == "SERVICE_LIFECYCLE_TIMEOUT":
        return ErrorClass.TIMEOUT
    if span.failure == "ARCGIS_ERROR":
        return ErrorClass.AUTH_TOKEN if span.arcgis_code in (498, 499) else ErrorClass.PORTAL_API_ERROR
    if error is None:
        if span.failure is None:
            return None
        return _REPORTED_FAILURES.get(span.failure, ErrorClass.CONSOLE_INTERNAL)
    if isinstance(error, PortalAuthenticationError):
        rejected = span.http_status is not None or span.arcgis_code is not None
        return ErrorClass.AUTH_TOKEN if rejected else ErrorClass.SESSION_ENDED
    if isinstance(error, SharingError):
        if error.code == "NOT_VISIBLE" and span.http_status in (401, 403):
            return ErrorClass.PERMISSION
        if error.code == "NOT_VISIBLE" and span.http_status == 404:
            return ErrorClass.NOT_FOUND
        if error.code == "HTTP_RESPONSE" and (span.http_status or 0) >= 500:
            return ErrorClass.SERVER_ERROR
        return _SHARING_CODES.get(error.code, ErrorClass.CONSOLE_INTERNAL)
    if isinstance(error, httpx.ConnectError) and _tls_failure(error):
        return ErrorClass.TLS
    if isinstance(error, httpx.RequestError):
        return ErrorClass.NETWORK
    if isinstance(error, asyncio.CancelledError):
        return ErrorClass.CANCELLED
    return ErrorClass.CONSOLE_INTERNAL


def classify_operation(error: BaseException) -> ErrorClass:
    """The class of an exception that ended a recorded Console operation."""
    # Policy repositories depend on this catalog through record models.

    if isinstance(error, OperationsError) and error.code in (
        "SERVER_SOURCE_NOT_VERIFIED",
        "SERVICE_PROBE_NOT_VERIFIED",
        "LOG_CONTEXT_SOURCE_NOT_VERIFIED",
        "LOG_SETTINGS_SOURCE_NOT_VERIFIED",
        "SERVICE_LIFECYCLE_SOURCE_NOT_VERIFIED",
        "SERVICE_LIFECYCLE_CONFIGURATION_CHANGED",
        "SERVICE_LIFECYCLE_UNAVAILABLE",
        "SERVICE_LIFECYCLE_UNSUPPORTED_KIND",
        "SERVICE_LIFECYCLE_CLOCK_CHANGED",
        "DATA_VALIDATION_NATIVE_AUTHORITY_UNVERIFIED",
        "DATA_VALIDATION_SELECTION_UNVERIFIED",
        "DATA_VALIDATION_CONFIGURATION_CHANGED",
        "DATA_VALIDATION_ADMISSION_EXPIRED",
        # Known reverse-reference refresh refusals: the selected source is not in the current
        # index, or its current configuration could not be fully checked. Nothing was replaced.
        "REFERENCE_SOURCE_NOT_INDEXED",
        "REFERENCE_SOURCE_INCOMPLETE",
        # Saved-index admission conflicts/limits are expected refusals. They may follow native
        # observation, so do not classify them as no-request input validation.
        "REFERENCE_INDEX_CHANGED",
        "REFERENCE_INDEX_EXISTS",
        "REFERENCE_INDEX_CAPACITY",
        "REFERENCE_INDEX_BLOCKED",
        "REFERENCE_INDEX_CLOCK_CHANGED",
        "REFERENCE_REFRESH_LIMIT",
    ):
        return ErrorClass.SOURCE_UNVERIFIED
    if isinstance(error, OperationsError) and error.code in (
        "DATA_VALIDATION_ADMISSION_TIMEOUT",
        "DATA_VALIDATION_REQUEST_TIMEOUT",
        "SERVER_PROBE_ADMISSION_TIMEOUT",
        "SERVICE_PROBE_ADMISSION_TIMEOUT",
        "LOG_CONTEXT_TIMEOUT",
        "LOG_SETTINGS_TIMEOUT",
        "SERVICE_LIFECYCLE_TIMEOUT",
    ):
        return ErrorClass.TIMEOUT
    if isinstance(error, OperationsError) and error.code in (
        "HISTORY_SERIES_NOT_VISIBLE",
        "HISTORY_SOURCE_NOT_VISIBLE",
        "REFERENCE_SOURCE_NOT_VISIBLE",
    ):
        return ErrorClass.NOT_VISIBLE
    if isinstance(error, PortalAuthenticationError):
        return ErrorClass.SESSION_ENDED
    if isinstance(error, SharingError):
        return _SHARING_CODES.get(error.code, ErrorClass.CONSOLE_INTERNAL)
    if isinstance(error, RequestValidationError) or (
        isinstance(error, ConsoleAuthError) and error.status == 422
    ):
        return ErrorClass.VALIDATION
    if isinstance(error, StorageUnavailable):
        return ErrorClass.STORAGE
    if isinstance(error, asyncio.CancelledError):
        return ErrorClass.INTERRUPTED
    return ErrorClass.CONSOLE_INTERNAL


def classify_reported(failure: str | None) -> ErrorClass | None:
    return None if failure is None else _REPORTED_FAILURES.get(failure, ErrorClass.CONSOLE_INTERNAL)


def failure_message(error_class: ErrorClass, http_status: int | None, arcgis_code: int | None) -> str:
    """Fixed text; only the integer HTTP status and ArcGIS error code vary."""
    if arcgis_code is not None:
        return f"ArcGIS returned error {arcgis_code} inside an HTTP {http_status or 200} response."
    return GUIDANCE[error_class][0]
