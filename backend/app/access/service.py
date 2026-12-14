from typing import Literal

from app.access.evidence import MembershipEvidence, MembershipEvidenceService
from app.clients.sharing import SharingError
from app.content.models import (
    AccessGroup,
    AccessReport,
    AccessStep,
    AccessSubject,
    PortalItem,
    SelectedGroupMembership,
)
from app.dependencies.service import DependencyService
from app.directory.query import normalize_username

PREREQUISITE_ONLY = (
    "This satisfies a sharing prerequisite only; privileges, account state, sessions, "
    "and service security are not tested."
)
VERIFY_SESSION = "Verify the user's account/session and continue through the dependencies."


def _probe_outcome(state: str) -> Literal["responding", "blocked", "not_checked"]:
    """Dependency-node state as a service-probe outcome for a URL node."""
    if state == "observed":
        return "responding"
    if state == "unavailable":
        return "blocked"
    return "not_checked"


class AccessService:
    """Explain sharing prerequisites, without impersonating a user or probing data services."""

    def __init__(self, dependencies: DependencyService, evidence: MembershipEvidenceService | None = None):
        self._dependencies = dependencies
        self._evidence = evidence

    @staticmethod
    def _subject(username: str | None) -> str | None:
        """Blank means a public investigation; anything else must be one valid Portal username."""
        if username is None or not username.strip():
            return None
        try:
            return normalize_username(username)
        except ValueError:
            raise SharingError("INVALID_INPUT", "Enter a valid Portal username.", 422) from None

    async def investigate(self, item_id: str, username: str | None = None) -> AccessReport:
        username = self._subject(username)
        report = await self._dependencies.inspect(item_id)
        paths = self._dependencies.paths(report)
        titles = {node.key: node.item.title if node.item else node.target for node in report.nodes}
        evidence = None
        if username and self._evidence:
            candidates = {
                node.item.id: node.item
                for node in report.nodes
                if node.item
                and node.item.sharing != "public"
                and node.item.owner.casefold() != username.casefold()
            }
            evidence = await self._evidence.collect(username, list(candidates.values()))
        steps = []
        for node in report.nodes:
            finding = "unknown"
            message = node.message
            next_step = "Inspect this reference with a permitted Portal identity; missing and protected items may look alike."
            matched: list[AccessGroup] = []
            if node.kind == "url":
                # The dependency inspection probed this address when a
                # probe was wired in: the outcome is the step's evidence,
                # not a sharing finding. A responding address needs no
                # sharing change; a blocked one is a service problem, not
                # a sharing problem; an unchecked one still needs a
                # session check.
                if node.state == "observed":
                    next_step = "No change is needed for this address: the service answered when checked."
                elif node.state == "unavailable":
                    next_step = (
                        "Check the service itself: it did not answer when checked. Sharing is not the cause."
                    )
                else:
                    next_step = "Check the referenced endpoint using the intended user's session."
            elif node.item:
                sharing = node.item.sharing
                if sharing == "public":
                    finding = "sharing_allows"
                    message = "The observed item is shared with everyone. This does not establish access to its service or dependencies."
                    next_step = "Continue through its dependencies and check service security if the application still fails."
                elif username and node.item.owner.casefold() == username.casefold():
                    finding = "sharing_allows"
                    message = "The supplied username matches the item owner. This evaluates the ownership rule, not a signed-in request."
                    next_step = VERIFY_SESSION
                elif not username and sharing in ("org", "shared", "private"):
                    finding = "sharing_blocks"
                    message = (
                        f"The observed item has {sharing} sharing, which does not grant anonymous access."
                    )
                    next_step = (
                        "Review the intended audience and sharing/group settings before changing permissions."
                    )
                elif evidence is not None:
                    finding, message, next_step, matched = self._membership_finding(node.item, evidence)
                else:
                    message = f"Observed sharing: {sharing}. The supplied user's memberships, privileges, and session have not been verified."
                    next_step = "Verify the user's organization and group memberships with authorized access."
            shared = evidence.item_groups.get(node.item.id) if evidence and node.item else None
            steps.append(
                AccessStep(
                    node_key=node.key,
                    title=titles[node.key],
                    path=[titles[key] for key in paths.get(node.key, [node.key])],
                    finding=finding,
                    evidence=message,
                    next_step=next_step,
                    observed_sharing=node.item.sharing if node.item else None,
                    item_type=node.item.item_type if node.item else None,
                    matched_groups=matched,
                    group_evidence=shared.status if shared else "not_checked",
                    groups_truncated=shared.truncated if shared else False,
                    service_probe=_probe_outcome(node.state) if node.kind == "url" else None,
                )
            )
        incomplete = (
            report.truncated
            or bool(report.warnings)
            or any(node.data_status in ("unavailable", "unsupported") for node in report.nodes)
            # A disabled account cannot sign in; that is not a sharing block, but sharing is not the whole answer.
            or (evidence is not None and (evidence.disabled is True or evidence.timed_out))
        )
        verdict = "sharing_consistent"
        if any(step.finding == "sharing_blocks" for step in steps):
            verdict = "blocked_by_sharing"
        elif incomplete or any(
            # A URL step the probe settled — answered or did not answer —
            # is not an unknown sharing finding: the check finished.
            step.finding == "unknown" and step.service_probe not in ("responding", "blocked")
            for step in steps
        ):
            verdict = "incomplete"
        limitations = [
            "This is a sharing-prerequisite inspection, not a live test of effective user access.",
            "Reported memberships and account state are compared as Portal shows them to the signed-in "
            "identity; privileges, custom code, app resources, and service security are not tested."
            if evidence is not None
            else "Group memberships, account state, custom code, app resources, and service security are not tested.",
            *report.warnings,
        ]
        if evidence is not None and evidence.disabled is True:
            limitations.append(
                "Portal reports this account as disabled, so it cannot sign in; sharing results are shown for reference."
            )
        subject = None
        if username:
            limitations.append(
                "The username is an investigation subject, not an authenticated identity or impersonation token."
            )
            subject = (
                evidence.subject()
                if evidence is not None
                else AccessSubject(
                    username=username,
                    status="not_checked",
                    notes=["Account state and memberships are compared only in a signed-in Console session."],
                )
            )
        return AccessReport(
            item_id=item_id,
            audience="named_user" if username else "public",
            username=username,
            verdict=verdict,
            steps=steps,
            limitations=limitations,
            checked_at=report.checked_at,
            scope=report.scope,
            subject=subject,
        )

    async def group_membership(self, username: str, group_id: str) -> SelectedGroupMembership:
        """Return only what the signed-in operator was told about one named user's group list."""
        subject = self._subject(username)
        if subject is None:
            raise SharingError("INVALID_INPUT", "Enter a valid Portal username.", 422)
        if self._evidence is None:
            return SelectedGroupMembership(
                username=subject,
                group_id=group_id,
                state="unavailable",
            )
        return await self._evidence.group_membership(subject, group_id)

    @staticmethod
    def _membership_finding(
        item: PortalItem, evidence: MembershipEvidence
    ) -> tuple[str, str, str, list[AccessGroup]]:
        """A positive overlap allows the prerequisite; every negative stays unknown, because hidden
        shares, unreported memberships, and privileges can still grant access."""
        if item.sharing == "org" and evidence.org_match:
            return (
                "sharing_allows",
                "The observed item has org sharing and Portal reports the user in this Portal's organization. "
                + PREREQUISITE_ONLY,
                VERIFY_SESSION,
                [],
            )
        matched = evidence.matched_groups(item.id)
        if matched:
            return (
                "sharing_allows",
                f"The item is shared with {len(matched)} group(s) listed in the user's reported memberships. "
                + PREREQUISITE_ONLY,
                VERIFY_SESSION,
                matched,
            )
        reasons = [f"Observed sharing: {item.sharing}."]
        if item.sharing == "private":
            reasons.append(
                "Private sharing is not granted through memberships; privileges were not evaluated."
            )
        elif evidence.status != "observed":
            reasons.append("The user's profile and memberships were not available.")
        else:
            if item.sharing == "org" and evidence.org_match is None:
                reasons.append(
                    "The user's organization could not be compared with this Portal's organization."
                )
            elif item.sharing == "org":
                reasons.append("The user's reported organization differs from this Portal's organization.")
            shared = evidence.item_groups.get(item.id)
            if not evidence.memberships:
                reasons.append("No usable group memberships were reported for the user.")
            elif shared is None:
                reasons.append("The item's group sharing was not checked.")
            elif shared.status == "unavailable":
                reasons.append(
                    f"The item's group sharing could not be observed ({shared.failure_code})."
                    if shared.failure_code
                    else "The item's group sharing did not complete within the time budget."
                )
            else:
                reasons.append(
                    "None of the item's groups visible to the signed-in identity appear in the user's "
                    "reported memberships."
                )
                if shared.truncated or evidence.memberships_truncated:
                    reasons.append("Group lists were bounded.")
        reasons.append("Hidden shares, unreported memberships, and privileges can still grant access.")
        return (
            "unknown",
            " ".join(reasons),
            "Confirm the user's memberships and the item's full sharing with an identity that can see them.",
            [],
        )
