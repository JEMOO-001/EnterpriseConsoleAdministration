"""Compare broad sharing labels on observed links, without testing effective access."""

from app.content.models import DependencyEdge, DependencyNode, DependencySharingCheck


def review_sharing(nodes: list[DependencyNode], edges: list[DependencyEdge]) -> list[DependencySharingCheck]:
    by_key = {node.key: node for node in nodes}
    checks = []
    seen: set[tuple[str, str]] = set()
    for edge in edges:
        pair = (edge.source, edge.target)
        if pair in seen:
            continue
        seen.add(pair)
        source, target = by_key.get(edge.source), by_key.get(edge.target)
        state, reason = "unknown", "metadata_unavailable"
        if (
            source is not None
            and target is not None
            and source.state == target.state == "observed"
            and source.item is not None
            and target.item is not None
            and source.item.sharing != "unknown"
            and target.item.sharing != "unknown"
        ):
            parent, child = source.item.sharing, target.item.sharing
            if child == "public":
                state, reason = "compatible", "public_dependency"
            elif parent == "org" and child == "org":
                state, reason = "compatible", "organization_dependency"
            elif parent == "public":
                state, reason = "review", "public_audience_gap"
            elif parent == "org" and child in ("private", "shared"):
                state, reason = "review", "organization_audience_gap"
            else:
                reason = "group_or_private_audience"
        checks.append(
            DependencySharingCheck(source=edge.source, target=edge.target, state=state, reason=reason)
        )
    return checks
