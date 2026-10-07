from app.content.models import AccessReport, AccessStep
from app.dependencies.service import DependencyService


class AccessService:
    """Explain sharing prerequisites, without impersonating a user or probing data services."""

    def __init__(self, dependencies: DependencyService):
        self._dependencies = dependencies

    async def investigate(self, item_id: str, username: str | None = None) -> AccessReport:
        username = username.strip() or None if username else None
        report = await self._dependencies.inspect(item_id)
        paths = self._dependencies.paths(report)
        titles = {node.key: node.item.title if node.item else node.target for node in report.nodes}
        steps = []
        for node in report.nodes:
            finding = "unknown"
            evidence = node.message
            next_step = "Inspect this reference with a permitted Portal identity; missing and protected items may look alike."
            if node.kind == "url":
                next_step = "Check the referenced endpoint using the intended user's session. External URLs are not fetched by the Console."
            elif node.item:
                sharing = node.item.sharing
                if sharing == "public":
                    finding = "sharing_allows"
                    evidence = "The observed item is shared with everyone. This does not establish access to its service or dependencies."
                    next_step = "Continue through its dependencies and check service security if the application still fails."
                elif username and node.item.owner.casefold() == username.casefold():
                    finding = "sharing_allows"
                    evidence = "The supplied username matches the item owner. This evaluates the ownership rule, not a signed-in request."
                    next_step = "Verify the user's account/session and continue through the dependencies."
                elif not username and sharing in ("org", "shared", "private"):
                    finding = "sharing_blocks"
                    evidence = (
                        f"The observed item has {sharing} sharing, which does not grant anonymous access."
                    )
                    next_step = (
                        "Review the intended audience and sharing/group settings before changing permissions."
                    )
                else:
                    evidence = f"Observed sharing: {sharing}. The supplied user's memberships, privileges, and session have not been verified."
                    next_step = "Verify the user's organization and group memberships with authorized access."
            steps.append(
                AccessStep(
                    node_key=node.key,
                    title=titles[node.key],
                    path=[titles[key] for key in paths.get(node.key, [node.key])],
                    finding=finding,
                    evidence=evidence,
                    next_step=next_step,
                )
            )
        incomplete = (
            report.truncated
            or bool(report.warnings)
            or any(node.data_status in ("unavailable", "unsupported") for node in report.nodes)
        )
        verdict = "sharing_consistent"
        if any(step.finding == "sharing_blocks" for step in steps):
            verdict = "blocked_by_sharing"
        elif incomplete or any(step.finding == "unknown" for step in steps):
            verdict = "incomplete"
        limitations = [
            "This is a sharing-prerequisite inspection, not a live test of effective user access.",
            "Group memberships, account state, custom code, app resources, and service security are not tested.",
            *report.warnings,
        ]
        if username:
            limitations.append(
                "The username is an investigation subject, not an authenticated identity or impersonation token."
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
        )
