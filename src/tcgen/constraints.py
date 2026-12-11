"""Regex-based extraction of testable rules from one acceptance criterion.

Each function looks for one kind of rule and returns a small dataclass (or None).
The rule-based generator turns these into test cases with ISTQB techniques.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_UNITS = r"characters|chars|digits|EGP|USD|EUR|\$|kg|g|tons?|birds|items|years|%"
LENGTH_UNITS = {"characters", "chars", "digits"}
CURRENCIES = {"EGP", "USD", "EUR", "$"}

_SUBJECT = re.compile(
    r"^(?:the\s+)?(?P<name>[a-z][a-z0-9 /'-]*?)\s*(?:\((?P<unit>[^)]*)\))?\s+"
    r"(?:is|are|must|should|shall|cannot|can't|can|accepts?|may)\b",
    re.I,
)
_BETWEEN = re.compile(
    rf"(?:between|from)\s+(?P<min>{_NUMBER})\s*(?P<u1>{_UNITS})?\s+(?:and|to)\s+"
    rf"(?P<max>{_NUMBER})\s*(?P<unit>{_UNITS})?",
    re.I,
)
_DASH = re.compile(rf"(?P<min>{_NUMBER})\s*[-–]\s*(?P<max>{_NUMBER})\s*(?P<unit>{_UNITS})?", re.I)
_MIN = re.compile(
    rf"(?:at least|minimum(?: of)?|min\.?|no less than|not be less than)\s+"
    rf"(?P<min>{_NUMBER})\s*(?P<unit>{_UNITS})?",
    re.I,
)
_MAX = re.compile(
    rf"(?:at most|maximum(?: of)?|max\.?|up to|no more than|not more than|"
    rf"(?:must\s+|cannot\s+|can't\s+|not\s+)?exceed(?:s|ing)?)\s+(?P<max>{_NUMBER})\s*(?P<unit>{_UNITS})?",
    re.I,
)
_PRECISION = re.compile(r"(?P<n>\d+)\s+decimal\s+places?|(?P<whole>whole numbers?|integers?)", re.I)
_ONE_OF = re.compile(r"\bone of\s*:?\s*(?P<values>[^.;]+)", re.I)
_REQUIRED = re.compile(
    r"\b(?:is|are)\s+(?:required|mandatory)\b|\b(?:must not|cannot|can't)\s+be\s+(?:empty|blank)\b",
    re.I,
)
_FORMAT = re.compile(
    r"\b(?:must|should|shall)\s+be\s+(?:an?\s+)?valid\s+(?P<what>email|phone number|url)", re.I
)
_THRESHOLD = re.compile(
    r"\bafter\s+(?P<count>\d+)\s+(?P<event>(?:[\w-]+\s+){0,4}?)(?:attempts|times|tries|failures)\b"
    r"[,\s]*(?P<outcome>[^.;]*)",
    re.I,
)
_TIME_LIMIT = re.compile(
    r"\b(?P<kind>for|after|within)\s+(?P<amount>\d+)\s+(?P<unit>seconds?|minutes?|hours?|days?)\b",
    re.I,
)
_DATE_RULE = re.compile(
    r"\b(?:cannot|can't|must not|should not)\s+be\s+in\s+the\s+(?P<direction>future|past)\b", re.I
)
_MUST_DIFFER = re.compile(r"\bmust\s+(?:be\s+)?differ(?:ent)?\b", re.I)
_UNIQUE = re.compile(r"\bonly one\b|\bduplicates?\b|\bunique\b|\balready exists\b", re.I)
_QUOTED = re.compile(r"[\"“](?P<text>[^\"”]{3,})[\"”]")


@dataclass(frozen=True)
class NumericRange:
    field: str
    minimum: Decimal | None
    maximum: Decimal | None
    unit: str = ""

    @property
    def is_length(self) -> bool:
        return self.unit.lower() in LENGTH_UNITS


@dataclass(frozen=True)
class Threshold:
    count: int
    event: str
    outcome: str


@dataclass(frozen=True)
class TimeLimit:
    amount: int
    unit: str
    kind: str  # "for" = state lasts this long; "after"/"within" = deadline


def _number(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def field_name(text: str) -> tuple[str, str]:
    """Best-effort subject of a rule: 'Quantity (kg) is required' -> ('Quantity', 'kg')."""
    match = _SUBJECT.match(text.strip())
    if not match:
        return "the value", ""
    name = match["name"].strip()
    return name[0].upper() + name[1:], (match["unit"] or "").strip()


def numeric_range(text: str) -> NumericRange | None:
    if _PRECISION.search(text):
        return None  # "at most 2 decimal places" is a precision rule, not a range
    name, unit = field_name(text)
    for pattern in (_BETWEEN, _DASH):
        if match := pattern.search(text):
            unit = match["unit"] or match.groupdict().get("u1") or unit
            return NumericRange(name, _number(match["min"]), _number(match["max"]), unit or "")
    low, high = _MIN.search(text), _MAX.search(text)
    if not (low or high):
        return None
    unit = (high and high["unit"]) or (low and low["unit"]) or unit
    return NumericRange(
        name,
        _number(low["min"]) if low else None,
        _number(high["max"]) if high else None,
        unit or "",
    )


def precision(text: str) -> tuple[str, int] | None:
    """'Quantity accepts at most 1 decimal place' -> ('Quantity', 1)."""
    if match := _PRECISION.search(text):
        decimals = 0 if match["whole"] else int(match["n"])
        return field_name(text)[0], decimals
    return None


def allowed_values(text: str) -> list[str]:
    if match := _ONE_OF.search(text):
        parts = re.split(r",|\bor\b|\band\b", match["values"])
        return [part.strip(" '\"") for part in parts if part.strip(" '\"")]
    return []


def is_required(text: str) -> bool:
    return bool(_REQUIRED.search(text))


def format_rule(text: str) -> str | None:
    match = _FORMAT.search(text)
    return match["what"].lower() if match else None


def threshold(text: str) -> Threshold | None:
    if match := _THRESHOLD.search(text):
        event = re.sub(r"\bconsecutive\b", "", match["event"]).strip()
        return Threshold(int(match["count"]), event, match["outcome"].strip())
    return None


def time_limit(text: str) -> TimeLimit | None:
    if match := _TIME_LIMIT.search(text):
        return TimeLimit(int(match["amount"]), match["unit"].lower(), match["kind"].lower())
    return None


def date_rule(text: str) -> str | None:
    """Return 'future' or 'past': the direction that is NOT allowed."""
    match = _DATE_RULE.search(text)
    return match["direction"].lower() if match else None


def must_differ(text: str) -> bool:
    return bool(_MUST_DIFFER.search(text))


def requires_uniqueness(text: str) -> bool:
    return bool(_UNIQUE.search(text))


def quoted_messages(text: str) -> list[str]:
    return [match["text"] for match in _QUOTED.finditer(text)]
