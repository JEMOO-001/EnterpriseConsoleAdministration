"""Bounded positive native code selections; ranges are never expanded."""

import re
from dataclasses import dataclass

MAX_CODE_CHARACTERS = 256
MAX_CODE_TERMS = 16
MAX_LOG_CODE = 999_999
_TERM = re.compile(r" *([0-9]+) *(?:- *([0-9]+) *)?")
_INVALID = "Log codes require at most 16 positive codes or increasing ranges within 1–999999."


@dataclass(frozen=True)
class LogCodeSelection:
    canonical: str
    intervals: tuple[tuple[int, int], ...]

    @property
    def has_ranges(self) -> bool:
        return "-" in self.canonical

    def matches(self, value: object) -> bool:
        return (
            type(value) is int
            and 1 <= value <= MAX_LOG_CODE
            and any(start <= value <= end for start, end in self.intervals)
        )

    def native_codes(self, *, portal: bool) -> list[str] | list[int]:
        if not self.canonical:
            return []
        if portal:
            return self.canonical.split(",")
        if self.has_ranges:
            raise ValueError("Server log codes support exact positive codes only.")
        return [start for start, _ in self.intervals]


def parse_log_codes(value: object) -> LogCodeSelection:
    # Bound the original input, including repetitions and leading zeroes, before normalization.
    if type(value) is not str or len(value) > MAX_CODE_CHARACTERS:
        raise ValueError(_INVALID)
    if not value.strip(" "):
        return LogCodeSelection("", ())
    terms = value.split(",")
    if len(terms) > MAX_CODE_TERMS:
        raise ValueError(_INVALID)
    canonical, intervals = [], []
    for term in terms:
        match = _TERM.fullmatch(term)
        if match is None:
            raise ValueError(_INVALID)
        start = int(match[1])
        end = int(match[2]) if match[2] is not None else start
        if not 1 <= start <= end <= MAX_LOG_CODE:
            raise ValueError(_INVALID)
        canonical.append(f"{start}-{end}" if match[2] is not None else str(start))
        intervals.append((start, end))
    return LogCodeSelection(",".join(canonical), tuple(intervals))
