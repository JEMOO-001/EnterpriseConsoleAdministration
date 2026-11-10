"""Bounded presence checks, not a content-quality score or permission test.

Only fixed field/state pairs leave this projection. Description HTML, media URLs,
credits and licence text are neither exported nor fetched by these checks.
"""

from app.clients.sharing import scalar_text
from app.content.models import ItemMetadataCheck

_FIELDS = (
    ("title", "title"),
    ("tags", "tags"),
    ("summary", "snippet"),
    ("description", "description"),
    ("thumbnail", "thumbnail"),
    ("credits", "accessInformation"),
    ("terms", "licenseInfo"),
)


def review_metadata(body: dict) -> tuple[ItemMetadataCheck, ...]:
    checks = []
    for field, source in _FIELDS:
        state = "unknown"
        if source in body:
            value = body[source]
            if value is None:
                state = "missing"
            elif field == "tags":
                if isinstance(value, list) and len(value) <= 50:
                    if not value:
                        state = "missing"
                    elif all(isinstance(tag, str) and tag.strip() and scalar_text(tag) for tag in value):
                        state = "provided"
            elif isinstance(value, str) and scalar_text(value):
                state = "provided" if value.strip() else "missing"
        checks.append(ItemMetadataCheck(field=field, state=state))
    return tuple(checks)
