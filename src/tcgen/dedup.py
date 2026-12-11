"""Remove near-identical test cases (LLMs often repeat themselves with small wording changes)."""

import re
from difflib import SequenceMatcher

from tcgen.models import TestCaseDraft

SIMILARITY_THRESHOLD = 0.9

# Concrete test data: numbers and quoted values. Two cases that use different data
# are different tests even if the wording is almost the same (e.g. "minimum (10)"
# vs "maximum (50,000)"), so they are never merged.
_DATA = re.compile(r"\d+(?:[.,]\d+)*|'[^']*'|\"[^\"]*\"")


def _text(case: TestCaseDraft) -> str:
    return " | ".join([case.title, *case.preconditions, *case.steps, case.expected_result])


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _data(text: str) -> list[str]:
    return sorted(_DATA.findall(text.lower()))


def is_near_duplicate(
    a: TestCaseDraft, b: TestCaseDraft, threshold: float = SIMILARITY_THRESHOLD
) -> bool:
    text_a, text_b = _text(a), _text(b)
    if _data(text_a) != _data(text_b):
        return False
    return SequenceMatcher(None, _normalise(text_a), _normalise(text_b)).ratio() >= threshold


def deduplicate(
    cases: list[TestCaseDraft], threshold: float = SIMILARITY_THRESHOLD
) -> tuple[list[TestCaseDraft], int]:
    """Keep the first of every group of near-duplicates. Returns (kept, number removed)."""
    kept: list[TestCaseDraft] = []
    for case in cases:
        if not any(is_near_duplicate(case, other, threshold) for other in kept):
            kept.append(case)
    return kept, len(cases) - len(kept)
