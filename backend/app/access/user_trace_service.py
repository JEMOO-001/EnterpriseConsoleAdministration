"""Reshape an access investigation into a per-user trace through one item and its dependencies.

The trace reuses AccessService.investigate for the dependency walk and the
membership evidence, then answers, node by node, how the named user reaches
each item: directly (owner), via a group, via the organization, via everyone
(public), or not at all as observed. The first node with no observed route is
the cut point: everything past it is unreachable through sharing, so the flow
cuts there.
"""

from app.access.service import AccessService
from app.access.user_trace_models import UserAccessTrace, UserTraceStep
from app.content.models import AccessReport, AccessStep, AccessSubject

ORG_DIFFERS = "differs from this Portal's organization"


class UserAccessTraceService:
    """Compose a UserAccessTrace from the production access investigation."""

    def __init__(self, access: AccessService) -> None:
        self._access = access

    async def trace(self, item_id: str, username: str) -> UserAccessTrace:
        report = await self._access.investigate(item_id, username)
        subject = report.subject
        name = report.username or username
        steps = [self._classify(step, name, subject) for step in report.steps]
        cut = next((index for index, step in enumerate(steps) if step.access == "none"), None)
        if cut is not None:
            step = steps[cut]
            steps[cut] = step.model_copy(
                update={
                    "is_cut": True,
                    "sentence": f"{step.sentence} This is where the flow cuts.",
                }
            )
        if cut is not None:
            verdict = "blocked"
        elif report.verdict == "sharing_consistent":
            verdict = "can_reach"
        else:
            verdict = "incomplete"
        return UserAccessTrace(
            item_id=item_id,
            username=name,
            verdict=verdict,
            cut_node_key=steps[cut].node_key if cut is not None else None,
            cut_title=steps[cut].title if cut is not None else None,
            steps=steps,
            subject=subject,
            limitations=self._limitations(report),
            checked_at=report.checked_at,
            scope=report.scope,
        )

    @staticmethod
    def _limitations(report: AccessReport) -> list[str]:
        notes = [
            "A 'cannot reach' step means no sharing route was observed; hidden shares, "
            "unreported memberships, and privileges can still grant access.",
            "This trace checks sharing prerequisites only; it does not test sign-in, "
            "service security, or effective access.",
            *report.limitations,
        ]
        if any(step.service_probe == "blocked" for step in report.steps):
            notes.append(
                "A service address that did not answer was checked directly; "
                "sharing does not explain that result."
            )
        return notes

    def _classify(self, step: AccessStep, username: str, subject: AccessSubject | None) -> UserTraceStep:
        kind = "url" if step.node_key.startswith("url:") else "item"
        access, how, detail = self._route(step, subject)
        return UserTraceStep(
            node_key=step.node_key,
            item_id=step.node_key if kind == "item" else None,
            title=step.title,
            depth=max(0, len(step.path) - 1),
            path=list(step.path),
            kind=kind,
            access=access,
            how=how,
            how_detail=detail,
            sentence=self._sentence(step, username, access, how, subject),
            next_step=self._next_step(step, username, access, how),
            matched_groups=list(step.matched_groups),
            observed_sharing=step.observed_sharing,
            item_type=step.item_type,
        )

    @staticmethod
    def _route(step: AccessStep, subject: AccessSubject | None) -> tuple[str, str, str]:
        """How the user reaches this node, from the investigation's finding and evidence."""
        if step.node_key.startswith("url:"):
            if step.service_probe == "responding":
                return "allows", "unknown", "Service address answered when checked"
            if step.service_probe == "blocked":
                return "none", "unknown", "Service address did not answer when checked"
            return "unknown", "unknown", "External address — not checked"
        if step.finding == "sharing_allows":
            return UserAccessTraceService._allowed_route(step)
        if step.finding == "sharing_blocks":
            return "none", "none", "No sharing route was found"
        return UserAccessTraceService._unresolved_route(step, subject)

    @staticmethod
    def _allowed_route(step: AccessStep) -> tuple[str, str, str]:
        if step.observed_sharing == "public":
            return "allows", "everyone", "Shared with everyone"
        if step.matched_groups:
            titles = _group_phrase(step.matched_groups)
            return "allows", "group", f"Shared with {titles}"
        if step.observed_sharing == "org":
            return "allows", "org", "Shared with the whole organization"
        # The only remaining way an investigation allows a node is ownership.
        return "allows", "direct", "Owned by the investigated user"

    @staticmethod
    def _unresolved_route(step: AccessStep, subject: AccessSubject | None) -> tuple[str, str, str]:
        """A negative stays unknown unless the evidence actually settled it.

        Private items have no group route at all, and a group-shared or
        org-shared item whose visible groups and the user's reported
        memberships were both observed with no overlap has no observed route.
        Anything else — unavailable evidence, bounded lists, an uncompared
        organization — is unknown, not a denial.
        """
        settled = (
            subject is not None
            and subject.status == "observed"
            and step.group_evidence == "observed"
            and not step.groups_truncated
            and not subject.groups_truncated
        )
        sharing = step.observed_sharing
        if sharing is None:
            return "unknown", "unknown", "Sharing could not be checked"
        if sharing == "private" and subject is not None and subject.status == "observed":
            return "none", "none", "No sharing route was found"
        if sharing == "shared" and settled:
            return "none", "none", "No sharing route was found"
        if sharing == "org" and settled and ORG_DIFFERS in step.evidence:
            return "none", "none", "No sharing route was found"
        return "unknown", "unknown", "Sharing could not be checked"

    @staticmethod
    def _sentence(
        step: AccessStep, username: str, access: str, how: str, subject: AccessSubject | None
    ) -> str:
        title = step.title
        if step.node_key.startswith("url:"):
            if step.service_probe == "responding":
                return (
                    f"{title} is an external service address and it answered when checked, "
                    f"so {username} can reach the service itself."
                )
            if step.service_probe == "blocked":
                return (
                    f"{title} is an external service address and it did not answer when checked, "
                    f"so {username} cannot use it."
                )
            return (
                f"{title} is an external address, so the Console does not check "
                f"whether {username} can reach it."
            )
        if access == "allows":
            if how == "everyone":
                return f"{username} can open {title}: it is shared with everyone."
            if how == "direct":
                return f"{username} owns {title}, so {username} can open it."
            if how == "org":
                return (
                    f"{username} can open {title}: it is shared with the whole "
                    f"organization, and {username} is in this organization."
                )
            return (
                f"{username} can open {title}: it is shared with "
                f"{_group_phrase(step.matched_groups)}, and {username} is a member."
            )
        if access == "none":
            return (
                f"{username} cannot reach {title} through sharing: no sharing route was found for {username}."
            )
        return (
            f"It is not clear whether {username} can open {title}: "
            f"{UserAccessTraceService._unknown_reason(step, subject)}"
        )

    @staticmethod
    def _unknown_reason(step: AccessStep, subject: AccessSubject | None) -> str:
        if step.observed_sharing is None:
            return "Portal did not show this item to the signed-in operator, so its sharing is unknown."
        if subject is None or subject.status != "observed" or subject.group_count is None:
            return "Portal did not report the account or memberships, so the check could not be finished."
        if step.groups_truncated or subject.groups_truncated:
            return "The group lists were cut off at the Console's limit, so a matching group may have been missed."
        if step.group_evidence == "unavailable":
            return "The groups this item is shared with were not visible, so the check could not be finished."
        if step.observed_sharing == "org":
            return "The organizations could not be compared, so organization sharing could not be checked."
        return "Sharing for this item could not be fully checked."

    @staticmethod
    def _next_step(step: AccessStep, username: str, access: str, how: str) -> str:
        title = step.title
        if step.node_key.startswith("url:"):
            if access == "allows":
                return f"No change is needed for {title}: the service answered when checked."
            if access == "none":
                return (
                    f"Check the service itself: {title} did not answer when checked. "
                    "Sharing is not the cause."
                )
            return step.next_step
        if access == "allows":
            return (
                f"No sharing change is needed for {title}. If {username} still cannot "
                "open it, the problem is not this item's sharing."
            )
        if access == "none":
            if step.observed_sharing == "private":
                return f"Share {title} with a group {username} belongs to."
            if step.observed_sharing == "shared":
                return (
                    f"Add {username} to one of the groups {title} is shared with, "
                    f"or share {title} with a group {username} already belongs to."
                )
            if step.observed_sharing == "org":
                return (
                    f"Share {title} with a group {username} belongs to — "
                    f"organization sharing does not cover {username}."
                )
            return (
                f"Share {title} with a group {username} belongs to, or add {username} "
                "to a group it is already shared with."
            )
        return step.next_step


def _group_phrase(groups: list) -> str:
    titles = [group.title for group in groups]
    if len(titles) == 1:
        return f"the {titles[0]} group"
    if len(titles) == 2:
        return f"the {titles[0]} and {titles[1]} groups"
    joined = ", ".join(titles[:-1])
    return f"the {joined}, and {titles[-1]} groups"
