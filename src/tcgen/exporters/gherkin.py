"""Gherkin .feature output: one Scenario per test case, tagged for filtering."""

from tcgen.models import TestSuite


def _phrase(text: str) -> str:
    """'The balance is sufficient.' -> 'the balance is sufficient' (acronyms like 'API' stay)."""
    text = text.strip().rstrip(".")
    if len(text) > 1 and text[1].islower():
        text = text[0].lower() + text[1:]
    return text


# Steps that already start with a subject ("the customer confirms") are kept as they are;
# imperative steps ("Enter 9.99") become first person ("I enter 9.99"), the Gherkin habit.
_SUBJECTS = {"the", "a", "an", "they", "he", "she", "it", "we", "i", "user", "users", "all"}


def _step(text: str) -> str:
    phrase = _phrase(text)
    first_word = phrase.split(" ", 1)[0].lower()
    return phrase if first_word in _SUBJECTS else f"I {phrase}"


def _tag(text: str) -> str:
    return "@" + "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in text)


def to_feature(suite: TestSuite) -> bytes:
    lines = [
        f"Feature: {suite.title}",
        "  Generated test cases - review before adding to an automated suite.",
    ]
    for case in suite.cases:
        tags = [
            case.id,
            case.requirement_ref or "unlinked",
            case.priority.value.lower(),
            case.type.value,
            case.technique.value,
        ]
        lines += ["", "  " + " ".join(_tag(tag) for tag in tags), f"  Scenario: {case.title}"]
        for index, item in enumerate(case.preconditions):
            lines.append(f"    {'Given' if index == 0 else 'And'} {_phrase(item)}")
        for index, step in enumerate(case.steps):
            lines.append(f"    {'When' if index == 0 else 'And'} {_step(step)}")
        lines.append(f"    Then {_phrase(case.expected_result)}")
    return ("\n".join(lines) + "\n").encode("utf-8")
