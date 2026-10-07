"""Input rules for directory lookups: literal search text and single-segment usernames."""

MAX_USERNAME = 128
_FORBIDDEN = frozenset("/?#%")


def literal_query(text: str) -> str:
    """Blank text searches everything visible; other text is one quoted phrase, never Portal query
    syntax, so it cannot add OR clauses or field filters that widen or redirect the search."""
    text = text.strip()
    if not text:
        return "*"
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def normalize_username(value: str) -> str:
    """Return the trimmed username or raise ValueError.

    Built-in and enterprise names (Unicode, "@", ".", "-", "_", DOMAIN\\name) are accepted.
    Control and format characters, path/query/fragment/percent characters, and dot segments
    are rejected, so the name always stays one encoded path segment.
    """
    username = value.strip()
    if (
        not 0 < len(username) <= MAX_USERNAME
        or username in (".", "..")
        or not username.isprintable()
        or any(character in _FORBIDDEN for character in username)
    ):
        raise ValueError("Invalid Portal username.")
    return username
