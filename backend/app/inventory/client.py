"""Session-bound outbound requests for inventory reads and federated server-token exchange.

Every request targets a backend-configured TrustedTarget through individual path segments; no
caller supplies a URL. Redirects are never followed and the injected HTTP client keeps its
verified TLS context. The Portal session credential is sent only to the configured Portal;
any other target receives exactly the credential its caller supplies, or none.
"""

import asyncio
import inspect
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from hmac import compare_digest
from typing import NoReturn

import httpx
from pydantic import SecretStr

from app.clients.observer import RequestObserver, RequestSpan, arcgis_error_code, unobserved
from app.clients.sharing import PortalAuthenticationError, SharingError, read_json
from app.inventory.credentials import InventoryCredential
from app.inventory.targets import TrustedTarget

log = logging.getLogger("enterprise_console.inventory")

_TEMPLATE = re.compile(r"[A-Za-z0-9_.{}-]+(?:/[A-Za-z0-9_.{}-]+){0,15}")
_SERVER_TOKEN = re.compile(r"[\x21-\x7e]{1,4096}")
BeforeNativeDispatch = Callable[[], Awaitable[Callable[[], None] | None]]

_PERMISSION = "The target refused this request for the identity used."
_NOT_FOUND = "The target reported that the requested resource was not found."
_CREDENTIAL = "The target rejected or required a credential; the Portal session is unaffected."
_REDIRECT = "The target answered with a redirect, which the Console does not follow."
_SERVER = "The target returned a server error."
_UNEXPECTED = "The target did not return the expected response."
_ARCGIS = "ArcGIS returned an error inside the response."
_INVALID = "The target returned an unexpected JSON response."
_OBJECT = "The target returned an unexpected object structure."
_LIMIT = "The target response exceeded the inspection size limit."
_TIMEOUT = "The request did not finish within its time limit. Check connectivity and retry."
_CONNECTION = "A verified connection to the target could not be established."
_UNUSABLE_TOKEN = "Portal did not return a usable server token."

# Codes are those SharingError classification already understands; with the recorded HTTP
# status, NOT_VISIBLE distinguishes permission (401/403) from not found (404).
_REFUSALS = {
    401: ("NOT_VISIBLE", _PERMISSION, 403),
    403: ("NOT_VISIBLE", _PERMISSION, 403),
    404: ("NOT_VISIBLE", _NOT_FOUND, 404),
}


@dataclass(frozen=True)
class Exchange:
    """A JSON object that passed every check, with the facts of the exchange that produced it."""

    body: dict
    http_status: int
    duration_ms: int


class InventoryRequestError(SharingError):
    """A safe inventory request failure: fixed text and integer facts only, never a URL,
    a credential, or upstream response text."""

    def __init__(
        self,
        code: str,
        message: str,
        status: int = 502,
        *,
        http_status: int | None = None,
        arcgis_code: int | None = None,
        duration_ms: int = 0,
    ):
        super().__init__(code, message, status)
        self.http_status = http_status
        self.arcgis_code = arcgis_code
        self.duration_ms = duration_ms


class ConfirmedInventoryCredential:
    """One read's additional admission fence, retaining the original session owner."""

    def __init__(self, session: InventoryCredential, confirm: Callable[[], None]):
        self._session, self._confirm = session, confirm

    @property
    def session(self) -> InventoryCredential:
        """The wrapped credential, for ownership comparison without unwrapping."""
        return self._session

    def confirm(self) -> None:
        self._session.confirm()
        self._confirm()

    def token(self) -> SecretStr:
        self.confirm()
        return self._session.token()

    def reject(self) -> None:
        self._session.reject()


def _credential_owner(credential: InventoryCredential) -> InventoryCredential:
    while isinstance(credential, ConfirmedInventoryCredential):
        credential = credential.session
    return credential


def _final_native_confirmation(confirm: Callable[[], None]) -> None:
    message = "Native intent must return a synchronous final confirmation or None."
    if (
        not callable(confirm)
        or inspect.iscoroutinefunction(confirm)
        or inspect.iscoroutinefunction(confirm.__call__)
    ):
        raise ValueError(message)
    result = confirm()
    if result is not None:
        if inspect.iscoroutine(result):
            result.close()
        raise ValueError(message)


def _segments(segments: tuple[str, ...]) -> tuple[str, ...]:
    # A string would be spread into one segment per character.
    if not isinstance(segments, tuple):
        raise ValueError("Inventory endpoints take a tuple of path segments.")
    return segments


def _template(template: str) -> str:
    # Operation trace steps store the template in a 96-character column.
    if not isinstance(template, str) or len(template) > 96 or not _TEMPLATE.fullmatch(template):
        raise ValueError("Inventory requests are recorded under a fixed endpoint template.")
    return template


def _query(params: dict | None) -> dict:
    params = dict(params or {})
    if any(not isinstance(key, str) or key.lower() in ("f", "token") for key in params):
        raise ValueError("Inventory request parameters cannot set the format or a credential.")
    return {"f": "json", **params}


def _trusted(target: TrustedTarget) -> TrustedTarget:
    if not isinstance(target, TrustedTarget):
        raise TypeError("Inventory requests require a configured TrustedTarget.")
    return target


def _log_settings_form(fields: dict, *, server: bool, before_dispatch: BeforeNativeDispatch) -> dict:
    required = {"logLevel", "logDir", "maxLogFileAge"}
    if server:
        required.add("maxErrorReportsCount")
    if not callable(before_dispatch) or not isinstance(fields, dict) or set(fields) != required:
        raise ValueError("A complete fixed native logging form is required.")
    return fields.copy()


def _log_settings_acknowledgement(body: dict) -> None:
    if body.get("status") != "success":
        raise ValueError("A native success acknowledgement is required.")


_SELECTED_ID = re.compile(r"[0-9a-f]{32}")


def _sharing_form(
    operation: str,
    username: str,
    item_id: str,
    group_id: str,
    *,
    existing_groups: tuple[str, ...] = (),
) -> dict:
    """One fixed owner share/unshare form; no audience flag is ever reconstructed.

    The Console shares a verified item with one exact ordinary group, added
    to the groups the item is already shared with: the form sends the union
    (observed groups first, then the new group), so the share keeps the
    existing groups whether Portal adds to the list or replaces it. Everyone
    and org stay false and confirmItemControl stays false because the
    evidence subset requires a group with no update capability. Unshare sends
    only the exact group. The caller supplies no URL, body field or audience
    value.
    """
    if operation not in ("share", "unshare"):
        raise ValueError("A fixed owner sharing operation is required.")
    if (
        type(username) is not str
        or not 1 <= len(username) <= 128
        or username.strip() != username
        or not username.isprintable()
        or not _SELECTED_ID.fullmatch(item_id)
        or not _SELECTED_ID.fullmatch(group_id)
        or type(existing_groups) is not tuple
        or len(existing_groups) > 100
        or any(not _SELECTED_ID.fullmatch(entry) for entry in existing_groups)
        or len(set(existing_groups)) != len(existing_groups)
    ):
        raise ValueError("A verified owner, item and group are required for sharing.")
    if operation == "share":
        if group_id in existing_groups:
            raise ValueError("A share target already shared cannot be shared again.")
        form = {"groups": ",".join((*existing_groups, group_id))}
        form.update({"everyone": "false", "org": "false", "confirmItemControl": "false"})
        return form
    if existing_groups:
        raise ValueError("An unshare sends only the exact group.")
    return {"groups": group_id}


def _sharing_acknowledgement(operation: str, item_id: str, group_id: str) -> Callable[[dict], None]:
    """Shape-only check of a share/unshare receipt; refusal stays projectable.

    The target group listed under notSharedWith/notUnsharedFrom is a native
    refusal, not a malformed body, so it must not raise here: the dispatch
    service projects accepted/refused from the admitted body. Anything else
    that does not fit the documented response shape is invalid.
    """
    refused_key = "notSharedWith" if operation == "share" else "notUnsharedFrom"

    def validate(body: dict) -> None:
        refused = body.get(refused_key)
        if (
            body.get("itemId") != item_id
            or type(refused) is not list
            or any(type(entry) is not str for entry in refused)
        ):
            raise ValueError("A native sharing receipt for this item and group is required.")

    return validate


_DATA_ROOTS = frozenset(("enterpriseDatabases", "nosqlDatabases", "cloudStores"))


def _validation_request(
    target: TrustedTarget, token: SecretStr, before_dispatch: BeforeNativeDispatch
) -> None:
    _trusted(target)
    if not callable(before_dispatch):
        raise ValueError("A committed native intent hook is required.")
    if not isinstance(token, SecretStr) or not _SERVER_TOKEN.fullmatch(token.get_secret_value()):
        raise ValueError("A usable native Server credential is required.")


def _data_segment(value: object, root: bool = False) -> str:
    if root:
        if value not in _DATA_ROOTS or type(value) is not str:
            raise ValueError("A documented Data Store root is required.")
        return value
    if (
        type(value) is not str
        or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,252}", value)
        or ".." in value
    ):
        raise ValueError("A configured Data Store selector segment is invalid.")
    return value


def _error_code(body: dict) -> int | None:
    """The integer code of either ArcGIS error shape: Sharing {"error": {...}} or Server Admin
    {"status": "error", "code": ...}. Messages and details are never kept."""
    if "error" in body:
        return arcgis_error_code(body)
    code = body.get("code")
    return code if type(code) is int and 0 <= code <= 99_999 else None


def _unexpected_status(status: int) -> tuple[str, str, int]:
    if 300 <= status < 400:
        return "HTTP_RESPONSE", _REDIRECT, 502
    return "HTTP_RESPONSE", _SERVER if status >= 500 else _UNEXPECTED, 502


def _validated(validate: Callable[[dict], None], body: dict) -> None:
    try:
        validate(body)
    except SharingError:
        raise
    except Exception as error:
        log.debug("Response validator failed; reporting INVALID_RESPONSE: %s", type(error).__name__)
        # Any other validator exception can quote upstream values; only fixed text leaves.
        raise SharingError("INVALID_RESPONSE", _OBJECT) from None


def _elapsed(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


class InventoryClient:
    """Reads one verified session's inventory sources within fixed privacy and resource bounds.

    Each request records its observer step before waiting for the shared gate. One deadline covers
    admission, transport, and the body. The session is checked before waiting, after admission,
    and again after the observer step closes, so a result that outlives sign-out or expiry is
    withheld. Nothing is retried, and no credential is cached.
    """

    MAX_RESPONSE_BYTES = 2 * 1024 * 1024
    DEADLINE_SECONDS = 12.0
    # Only the two fixed Data Store validation POSTs use this bound; every other request keeps 12s.
    VALIDATION_DEADLINE_SECONDS = 60.0
    EXPIRY_MARGIN_SECONDS = 30
    GENERATE_TOKEN = "sharing/rest/generateToken"

    def __init__(
        self,
        http: httpx.AsyncClient,
        portal: TrustedTarget,
        session: InventoryCredential,
        referer: str,
        gate: asyncio.Semaphore,
        observer: RequestObserver | None = None,
        *,
        wall_clock: Callable[[], float] = time.time,
        strict_json: bool = False,
        transport_trace: Callable[[str, object], Awaitable[None]] | None = None,
    ):
        self._http = http
        self._portal = _trusted(portal)
        self._session = session
        self._referer = referer
        self._gate = gate
        self._observer = observer
        if type(strict_json) is not bool:
            raise ValueError("Native JSON mode must be an explicit Boolean.")
        self._strict_json = strict_json
        self._wall_clock = wall_clock
        self._transport_trace = transport_trace

    @property
    def portal_target(self) -> TrustedTarget:
        """Immutable configured Portal identity for private admission fingerprints."""
        return self._portal

    @property
    def session(self) -> InventoryCredential:
        """The session credential this client authenticates with."""
        return self._session

    def shares_credential(self, other: "InventoryClient") -> bool:
        """Private ownership comparison, preserving request-local confirmation wrappers."""
        return isinstance(other, InventoryClient) and _credential_owner(self.session) is _credential_owner(
            other.session
        )

    def with_confirmation(
        self, confirm: Callable[[], None], *, strict_json: bool | None = None
    ) -> "InventoryClient":
        """A request-local guard checked by the same transport before/after admission."""
        return InventoryClient(
            self._http,
            self._portal,
            ConfirmedInventoryCredential(self._session, confirm),
            self._referer,
            self._gate,
            self._observer,
            wall_clock=self._wall_clock,
            strict_json=self._strict_json if strict_json is None else strict_json,
            transport_trace=self._transport_trace,
        )

    async def portal_read(
        self,
        segments: tuple[str, ...],
        template: str,
        *,
        params: dict | None = None,
        validate: Callable[[dict], None] | None = None,
    ) -> Exchange:
        """GET a configured Portal resource with the session's live Portal credential."""
        url = self._portal.endpoint(*_segments(segments))
        return await self._send(
            "GET", url, _template(template), params=_query(params), validate=validate, portal_credential=True
        )

    async def read(
        self,
        target: TrustedTarget,
        segments: tuple[str, ...],
        template: str,
        *,
        token: SecretStr | None = None,
        params: dict | None = None,
        validate: Callable[[dict], None] | None = None,
    ) -> Exchange:
        """GET a configured target with exactly the supplied credential; None reads anonymously.

        The Portal session credential is refused here: a server receives only its exchanged token.
        """
        url = _trusted(target).endpoint(*_segments(segments))
        template, query = _template(template), _query(params)
        if token is not None and self._is_portal_credential(token):
            raise ValueError("The Portal session credential is sent only through portal_read.")
        return await self._send("GET", url, template, params=query, token=token, validate=validate)

    async def exchange(self, server_public: TrustedTarget) -> SecretStr:
        """Exchange the live Portal token for one federated server's token (Portal generateToken).

        server_public is the server's registered public URL. The result is neither cached nor stored.
        """
        result = await self._send(
            "POST",
            self._portal.endpoint("sharing", "rest", "generateToken"),
            self.GENERATE_TOKEN,
            form={"serverUrl": _trusted(server_public).base_url},
            validate=self._check_server_token,
            portal_credential=True,
        )
        return SecretStr(result.body["token"])

    async def portal_log_settings_edit(
        self, fields: dict, *, before_dispatch: BeforeNativeDispatch
    ) -> Exchange:
        """Internal fixed POST; the caller must commit authorized intent before dispatch."""
        return await self._send(
            "POST",
            self._portal.endpoint("portaladmin", "logs", "settings", "edit"),
            "portaladmin/logs/settings/edit",
            form=_log_settings_form(fields, server=False, before_dispatch=before_dispatch),
            portal_credential=True,
            validate=_log_settings_acknowledgement,
            before_dispatch=before_dispatch,
        )

    async def portal_share_item(
        self,
        username: str,
        item_id: str,
        group_id: str,
        *,
        existing_groups: tuple[str, ...] = (),
        before_dispatch: BeforeNativeDispatch,
    ) -> Exchange:
        """Internal fixed owner share POST; the caller must commit authorized intent before dispatch.

        POST sharing/rest/content/users/{username}/items/{item_id}/share with
        the union of the item's observed groups and the new group, and no
        broader audience. ``username`` is the item owner (the signed-in user,
        or the owner an administrator shares for). Documented response:
        {"notSharedWith": [...], "itemId": ...}; a listed group is a native
        refusal, projected by the caller.
        """
        return await self._send(
            "POST",
            self._portal.endpoint("sharing", "rest", "content", "users", username, "items", item_id, "share"),
            "sharing/rest/content/users/{userName}/items/{itemId}/share",
            form=_sharing_form("share", username, item_id, group_id, existing_groups=existing_groups),
            portal_credential=True,
            validate=_sharing_acknowledgement("share", item_id, group_id),
            before_dispatch=before_dispatch,
        )

    async def portal_member_post(self, segments: tuple[str, ...], template: str, form: dict) -> Exchange:
        """One fixed member-administration POST built by the people service (never by a caller).

        The service passes only its own constant path segments and a flat string form; the
        response must acknowledge success ({"success": true} or {"status": "success"}).
        """
        if not segments or segments[0] not in ("sharing", "portaladmin"):
            raise ValueError("Member administration uses the Portal sharing or portaladmin API only.")

        def acknowledged(body: dict) -> None:
            results = body.get("results")
            if isinstance(results, list) and results:
                if any(
                    not isinstance(r, dict) or not (r.get("status") is True or r.get("success") is True)
                    for r in results
                ):
                    raise SharingError(
                        "ARCGIS_ERROR", "Portal reported that it did not apply the change.", 502
                    )
                return
            if (
                body.get("success") is not True
                and body.get("status") != "success"
                and "notAdded" not in body
                and "notRemoved" not in body
                and "notUpdated" not in body
            ):
                raise SharingError("ARCGIS_ERROR", "Portal did not acknowledge the change.", 502)

        return await self._send(
            "POST",
            self._portal.endpoint(*segments),
            template,
            form={key: str(value) for key, value in form.items()},
            portal_credential=True,
            validate=acknowledged,
        )

    async def portal_unshare_item(
        self, username: str, item_id: str, group_id: str, *, before_dispatch: BeforeNativeDispatch
    ) -> Exchange:
        """Internal fixed owner unshare POST; the caller must commit authorized intent before dispatch.

        POST sharing/rest/content/users/{username}/items/{item_id}/unshare with one exact
        group. ``username`` is the item owner (the signed-in user, or the owner an
        administrator shares for). Documented response: {"notUnsharedFrom": [...], "itemId": ...}; a listed
        group is a native refusal, projected by the caller.
        """
        return await self._send(
            "POST",
            self._portal.endpoint(
                "sharing", "rest", "content", "users", username, "items", item_id, "unshare"
            ),
            "sharing/rest/content/users/{userName}/items/{itemId}/unshare",
            form=_sharing_form("unshare", username, item_id, group_id),
            portal_credential=True,
            validate=_sharing_acknowledgement("unshare", item_id, group_id),
            before_dispatch=before_dispatch,
        )

    async def server_log_settings_edit(
        self,
        target: TrustedTarget,
        token: SecretStr,
        fields: dict,
        *,
        before_dispatch: BeforeNativeDispatch,
    ) -> Exchange:
        """Internal fixed Server POST; no Portal credential, URL or body override."""
        url = _trusted(target).endpoint("logs", "settings", "edit")
        form = _log_settings_form(fields, server=True, before_dispatch=before_dispatch)
        if not isinstance(token, SecretStr) or not _SERVER_TOKEN.fullmatch(token.get_secret_value()):
            raise ValueError("A usable native Server credential is required.")
        if self._is_portal_credential(token):
            raise ValueError("The Portal credential cannot be sent to a Server.")
        return await self._send(
            "POST",
            url,
            "serveradmin/logs/settings/edit",
            form=form,
            token=token,
            validate=_log_settings_acknowledgement,
            before_dispatch=before_dispatch,
        )

    async def server_validate_all_data_items(
        self, target: TrustedTarget, token: SecretStr, *, before_dispatch: BeforeNativeDispatch
    ) -> Exchange:
        """Internal fixed Server POST; native fanout over every registered data item."""
        _validation_request(target, token, before_dispatch)
        if self._is_portal_credential(token):
            raise ValueError("The Portal credential cannot be sent to a Server.")
        return await self._send(
            "POST",
            target.endpoint("data", "validateAllDataItems"),
            "serveradmin/data/validateAllDataItems",
            form={},
            token=token,
            before_dispatch=before_dispatch,
            deadline=self.VALIDATION_DEADLINE_SECONDS,
        )

    async def server_validate_data_store_machine(
        self,
        target: TrustedTarget,
        token: SecretStr,
        root: str,
        item: str,
        machine: str,
        *,
        before_dispatch: BeforeNativeDispatch,
    ) -> Exchange:
        """Internal fixed Server POST for one configured item path and machine name."""
        _validation_request(target, token, before_dispatch)
        segments = ("data", "items", _data_segment(root, True), _data_segment(item), "machines")
        segments += (_data_segment(machine), "validate")
        if self._is_portal_credential(token):
            raise ValueError("The Portal credential cannot be sent to a Server.")
        return await self._send(
            "POST",
            target.endpoint(*segments),
            "serveradmin/data/items/{root}/{item}/machines/{machine}/validate",
            form={},
            token=token,
            before_dispatch=before_dispatch,
            deadline=self.VALIDATION_DEADLINE_SECONDS,
        )

    async def _send(
        self,
        method: str,
        url: str,
        template: str,
        *,
        params: dict | None = None,
        form: dict | None = None,
        token: SecretStr | None = None,
        portal_credential: bool = False,
        validate: Callable[[dict], None] | None = None,
        before_dispatch: BeforeNativeDispatch | None = None,
        deadline: float | None = None,
    ) -> Exchange:
        self._session.confirm()
        observe = self._observer.request if self._observer else unobserved
        span: RequestSpan | None = None
        started = time.perf_counter()
        try:
            # Transport exceptions reach the observer unchanged, so TLS and network failures keep
            # their own classification; they are converted to safe errors only afterwards.
            async with observe(method, template) as span:
                started = time.perf_counter()
                status, body = await self._transfer(
                    method, url, span, params, form, token, portal_credential, before_dispatch, deadline
                )
                self._check_body(body, span, portal_credential)
                if validate:
                    _validated(validate, body)
        except SharingError as error:
            raise self._failure(error.code, error.message, error.status, span, started) from None
        except httpx.TimeoutException:
            raise self._failure("TIMEOUT", _TIMEOUT, 504, span, started) from None
        except httpx.RequestError:
            raise self._failure("CONNECTION", _CONNECTION, 503, span, started) from None
        # Checked after the observer recorded the step: a late result is withheld, not returned.
        self._session.confirm()
        return Exchange(body, status, _elapsed(started))

    async def _transfer(
        self,
        method: str,
        url: str,
        span: RequestSpan,
        params: dict | None,
        form: dict | None,
        token: SecretStr | None,
        portal_credential: bool,
        before_dispatch: BeforeNativeDispatch | None = None,
        deadline: float | None = None,
    ) -> tuple[int, object]:
        # Private: only the fixed validation POSTs pass their own class bound.
        if deadline not in (None, self.VALIDATION_DEADLINE_SECONDS):
            raise ValueError("Request deadlines are fixed by the operation.")
        try:
            async with asyncio.timeout(deadline or self.DEADLINE_SECONDS), self._gate:
                self._session.confirm()
                final_confirmation = None
                if before_dispatch is not None:
                    final_confirmation = await before_dispatch()
                    if final_confirmation is not None and not callable(final_confirmation):
                        raise ValueError(
                            "Native intent must return a synchronous final confirmation or None."
                        )
                    # Deliver pending cancellation after committed intent, before native send.
                    await asyncio.sleep(0)
                # Admission can outlast the session; the Portal credential is read only now.
                if portal_credential:
                    token = self._session.token()
                else:
                    self._session.confirm()
                options = self._options(token, params, form)
                if deadline is not None:
                    # The fixed validation POSTs also override the shared probe transport
                    # timeout. Ordinary reads/exchanges retain the client's own defaults.
                    options["timeout"] = deadline
                if final_confirmation is not None:
                    # Request-local lease/send fence after cancellation and credential
                    # checks, immediately before bytes can leave. It governs sending,
                    # not whether a later response may be audited safely.
                    _final_native_confirmation(final_confirmation)
                span.exchange_started = True
                async with self._http.stream(method, url, follow_redirects=False, **options) as response:
                    # Recorded first, so header facts survive a failed or oversized body.
                    status = span.http_status = response.status_code
                    if status != 200:
                        self._refuse(status, portal_credential, _unexpected_status(status))
                    return status, await self._read(response)
        except TimeoutError:
            raise SharingError("TIMEOUT", _TIMEOUT, 504) from None

    def _options(self, token: SecretStr | None, params: dict | None, form: dict | None) -> dict:
        # httpx maintains a cookie jar on the shared client. Backend token reads must never
        # inherit an upstream cookie from another operator or target response.
        headers = {"Accept": "application/json", "Referer": self._referer, "Cookie": ""}
        extensions = {"extensions": {"trace": self._transport_trace}} if self._transport_trace else {}
        if form is not None:
            # Native POSTs take their credential in the body only: no header or query.
            return {
                "headers": headers,
                "data": {"f": "json", "token": token.get_secret_value(), **form},
                **extensions,
            }
        if token is not None:
            headers["X-Esri-Authorization"] = f"Bearer {token.get_secret_value()}"
        return {"headers": headers, "params": params, **extensions}

    async def _read(self, response: httpx.Response) -> object:
        try:
            return await read_json(response, self.MAX_RESPONSE_BYTES, strict=self._strict_json)
        except SharingError as error:
            # read_json describes the Portal; inventory targets include federated servers.
            raise SharingError(error.code, _LIMIT if error.code == "RESPONSE_LIMIT" else _INVALID) from None
        except RecursionError:
            raise SharingError("INVALID_RESPONSE", _INVALID) from None

    def _check_body(self, body: object, span: RequestSpan, portal_credential: bool) -> None:
        # HTTP 200 does not establish success: ArcGIS reports failures inside the body.
        if isinstance(body, dict) and ("error" in body or body.get("status") == "error"):
            span.arcgis_code = _error_code(body)
            self._refuse(span.arcgis_code, portal_credential, ("ARCGIS_ERROR", _ARCGIS, 502))
        if not isinstance(body, dict):
            raise SharingError("INVALID_RESPONSE", _OBJECT)

    def _refuse(self, code: int | None, portal_credential: bool, otherwise: tuple[str, str, int]) -> NoReturn:
        if code in (498, 499):
            if portal_credential:
                # Portal rejected the session's own token: the owning session ends now.
                self._session.reject()
                raise PortalAuthenticationError()
            # A server or anonymous rejection says nothing about the Portal session.
            raise SharingError("NOT_VISIBLE", _CREDENTIAL, 403)
        raise SharingError(*_REFUSALS.get(code, otherwise))

    def _check_server_token(self, body: dict) -> None:
        token, expires = body.get("token"), body.get("expires")
        if (
            not isinstance(token, str)
            or not _SERVER_TOKEN.fullmatch(token)
            or body.get("ssl") is not True
            or type(expires) is not int
            or expires <= (self._wall_clock() + self.EXPIRY_MARGIN_SECONDS) * 1000
            # An echoed Portal token is not a server credential and is never sent to a server.
            or self._is_portal_credential(SecretStr(token))
        ):
            raise SharingError("INVALID_RESPONSE", _UNUSABLE_TOKEN)

    def _is_portal_credential(self, token: SecretStr) -> bool:
        try:
            live = self._session.token()
        except PortalAuthenticationError:
            # Nothing to compare; the session checks around every request withhold the result.
            return False
        return compare_digest(token.get_secret_value().encode(), live.get_secret_value().encode())

    @staticmethod
    def _failure(
        code: str, message: str, status: int, span: RequestSpan | None, started: float
    ) -> InventoryRequestError:
        return InventoryRequestError(
            code,
            message,
            status,
            http_status=span.http_status if span else None,
            arcgis_code=span.arcgis_code if span else None,
            duration_ms=_elapsed(started),
        )
