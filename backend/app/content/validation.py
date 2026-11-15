"""Read-only content validation for one item: metadata presence, configuration readability,
and whether each extracted reference resolves.

Only the item's own metadata and configuration are read, plus one metadata read per distinct
referenced item, bounded below. External URL references are never fetched, so they are always
reported unverified. Nothing here tests service access, effective sharing, or another user's
session, and no raw Portal text is returned: every check detail is a fixed sentence.
"""

from datetime import UTC, datetime

from app.clients.sharing import SharingError
from app.content.models import ContentValidationReport, ValidationCheck
from app.content.service import ContentService

LIMITATIONS = (
    "Validation reads current metadata and configuration only; it does not test service, "
    "query, edit, or export access.",
    "External URL references are never contacted, so they are always reported unverified.",
    "A missing group in a sharing observation does not prove the item is unshared with it.",
)

# Distinct item references resolved per validation; further item references stay unverified.
MAX_RESOLVED_ITEM_REFERENCES = 10

_METADATA_DETAIL = {
    "title": ("Title", "Title is provided.", "Title is missing.", "Title could not be determined."),
    "tags": ("Tags", "Tags are provided.", "Tags are missing.", "Tags could not be determined."),
    "summary": (
        "Summary",
        "Summary is provided.",
        "Summary is missing.",
        "Summary could not be determined.",
    ),
    "description": (
        "Description",
        "Description is provided.",
        "Description is missing.",
        "Description could not be determined.",
    ),
    "thumbnail": (
        "Thumbnail",
        "Thumbnail is provided.",
        "Thumbnail is missing.",
        "Thumbnail could not be determined.",
    ),
    "credits": (
        "Credits",
        "Credits are provided.",
        "Credits are missing.",
        "Credits could not be determined.",
    ),
    "terms": (
        "Terms of use",
        "Terms of use are provided.",
        "Terms of use are missing.",
        "Terms of use could not be determined.",
    ),
}

_DATA_DETAIL = {
    "parsed": ("ok", "Configuration references were inspected."),
    "not_applicable": ("ok", "This item type has no configuration references to inspect."),
    "unsupported": ("unknown", "This item type is not supported by the configuration extractor."),
    "unavailable": ("unknown", "Configuration could not be read; references may be incomplete."),
}


class ContentValidationService:
    def __init__(self, content: ContentService):
        self._content = content

    async def validate(self, item_id: str) -> ContentValidationReport:
        detail = await self._content.detail(item_id)
        checks: list[ValidationCheck] = []
        for metadata in detail.metadata_checks or ():
            label, provided, missing, unknown = _METADATA_DETAIL[metadata.field]
            state, text = {
                "provided": ("ok", provided),
                "missing": ("attention", missing),
                "unknown": ("unknown", unknown),
            }[metadata.state]
            checks.append(ValidationCheck(subject=f"metadata:{metadata.field}", state=state, detail=text))
        state, text = _DATA_DETAIL[detail.data_status]
        checks.append(ValidationCheck(subject="configuration", state=state, detail=text))

        resolved: dict[str, bool] = {}
        beyond_bound: set[str] = set()
        resolved_count = broken_count = unverified_count = 0
        for reference in detail.references:
            subject = f"reference:{reference.kind}:{reference.path}"
            if reference.kind == "url":
                unverified_count += 1
                checks.append(
                    ValidationCheck(
                        subject=subject,
                        state="unknown",
                        detail="External URL reference was not contacted and is unverified.",
                    )
                )
                continue
            if reference.target in beyond_bound:
                unverified_count += 1
                checks.append(
                    ValidationCheck(
                        subject=subject,
                        state="unknown",
                        detail="Item reference was not resolved within the validation bound.",
                    )
                )
                continue
            if reference.target not in resolved:
                if len(resolved) >= MAX_RESOLVED_ITEM_REFERENCES:
                    beyond_bound.add(reference.target)
                    unverified_count += 1
                    checks.append(
                        ValidationCheck(
                            subject=subject,
                            state="unknown",
                            detail="Item reference was not resolved within the validation bound.",
                        )
                    )
                    continue
                try:
                    await self._content.item(reference.target)
                    resolved[reference.target] = True
                except SharingError:
                    resolved[reference.target] = False
            if resolved[reference.target]:
                resolved_count += 1
                checks.append(
                    ValidationCheck(
                        subject=subject, state="ok", detail="Referenced item metadata was observed."
                    )
                )
            else:
                broken_count += 1
                checks.append(
                    ValidationCheck(
                        subject=subject,
                        state="broken",
                        detail="Referenced item could not be read.",
                    )
                )
        if any(check.state == "broken" for check in checks) or any(
            check.state == "attention" for check in checks
        ):
            verdict = "needs_attention"
        elif any(check.state == "unknown" for check in checks):
            verdict = "incomplete"
        else:
            verdict = "ok"
        return ContentValidationReport(
            item_id=detail.item.id,
            item_title=detail.item.title,
            item_type=detail.item.item_type,
            sharing=detail.item.sharing,
            verdict=verdict,
            checks=checks,
            references_total=len(detail.references),
            references_resolved=resolved_count,
            references_broken=broken_count,
            references_unverified=unverified_count,
            scope=self._content.scope,
            checked_at=datetime.now(UTC),
            limitations=LIMITATIONS,
        )
