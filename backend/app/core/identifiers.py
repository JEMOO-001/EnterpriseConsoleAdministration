"""Small pure value helpers shared by configuration shapes and evidence projections.

Only the standard library lives here, so feature modules and ``app.core`` alike can
import these without creating a dependency cycle.
"""

import hashlib
import re

_IDENTIFIER = re.compile(r"[0-9a-f]{32}")


def scalar_text(value: str) -> bool:
    """A projected native string must be encodable as UTF-8. JSON escapes can carry lone
    surrogates; valid escaped pairs have already become one scalar during JSON decoding."""
    return not any(0xD800 <= ord(char) <= 0xDFFF for char in value)


def selected_id(value: object) -> str:
    if type(value) is not str or not _IDENTIFIER.fullmatch(value):
        raise ValueError("An exact canonical item or group identifier is required.")
    return value


def text(value: object, maximum: int = 256) -> str:
    if (
        type(value) is not str
        or not 1 <= len(value) <= maximum
        or not value.isprintable()
        or not scalar_text(value)
        or value.strip() != value
    ):
        raise ValueError("Required native text is unavailable.")
    return value


def opaque_reference(value: object, target: str, kind: str) -> str | None:
    """Private correlation label, never the raw machine name or request identifier."""
    if not isinstance(value, str) or not value or len(value) > 256 or not value.isprintable():
        return None
    digest = hashlib.sha256(f"{target}:{kind}:{value}".encode()).hexdigest()[:16]
    return f"{kind}-{digest}"
