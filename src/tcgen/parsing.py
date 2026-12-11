"""Turn a free-text / Markdown user story into a title, narrative and acceptance criteria.

Supported input styles (they can be mixed):
- an "Acceptance Criteria" (or "Rules", "Validation", "Scenarios") section with
  bullet or numbered items, each item optionally written as "Given ..., when ..., then ...";
- Gherkin-style blocks ("Scenario:" followed by Given/When/Then/And lines);
- plain text with no headings, where every bullet or line becomes a criterion.
"""

import re
from dataclasses import dataclass, field

from tcgen.models import AcceptanceCriterion

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(?P<text>.+?)\s*#*\s*$")
_CRITERIA_HEADING = re.compile(r"acceptance|criteria|rules|validation|scenarios?", re.I)
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?P<text>.+)$")
_SCENARIO = re.compile(r"^\s*scenario(?: outline)?\s*:\s*(?P<name>.*)$", re.I)
_GHERKIN_STEP = re.compile(r"^\s*(?P<kw>given|when|then|and|but)\b\s*(?P<text>.+)$", re.I)
_INLINE_GWT = re.compile(
    r"^(?:given\s+(?P<given>.+?),?\s+)?when\s+(?P<when>.+?),?\s+then\s+(?P<then>.+?)\.?$",
    re.I,
)
_NARRATIVE = re.compile(r"^\s*(?:as an?|i want|so that)\b", re.I)
# Words that show a phrase is a full condition ("balance is sufficient"), not a noun.
_CLAUSE_VERB = re.compile(r"\b(?:is|are|was|were|has|have|had|does|do|can|not|exceeds?)\b", re.I)


@dataclass
class Story:
    title: str
    narrative: str = ""
    criteria: list[AcceptanceCriterion] = field(default_factory=list)
    text: str = ""  # the original story, passed unchanged to LLM prompts


def parse_story(text: str) -> Story:
    lines = text.strip().splitlines()
    if not lines:
        raise ValueError("The user story is empty.")

    title, body = _split_title(lines)
    criteria_lines, narrative_lines = _split_sections(body)
    items = _collect_items(criteria_lines)
    criteria = [_to_criterion(f"AC-{n}", item) for n, item in enumerate(items, start=1)]
    narrative = " ".join(line.strip() for line in narrative_lines if line.strip())
    return Story(title=title, narrative=narrative, criteria=criteria, text=text.strip())


def _clean(text: str) -> str:
    text = re.sub(r"[*_`]{1,2}(.+?)[*_`]{1,2}", r"\1", text)  # strip bold/italic/code marks
    return re.sub(r"\s+", " ", text).strip()


def _split_title(lines: list[str]) -> tuple[str, list[str]]:
    for index, line in enumerate(lines):
        if line.strip():
            heading = _HEADING.match(line)
            title = heading["text"] if heading else line
            return _clean(title)[:120], lines[index + 1 :]
    return "Untitled story", []


def _split_sections(lines: list[str]) -> tuple[list[str], list[str]]:
    """Return (criteria lines, narrative lines).

    If any heading looks like a criteria heading, only those sections are criteria.
    Otherwise every list item / Gherkin line in the story is treated as a criterion.
    """
    criteria: list[str] = []
    narrative: list[str] = []
    in_criteria = False
    saw_criteria_heading = False
    for line in lines:
        heading = _HEADING.match(line)
        if heading:
            in_criteria = bool(_CRITERIA_HEADING.search(heading["text"]))
            saw_criteria_heading |= in_criteria
            continue
        (criteria if in_criteria else narrative).append(line)

    if saw_criteria_heading:
        return criteria, [line for line in narrative if not _LIST_ITEM.match(line)]

    structured = [
        line
        for line in lines
        if _LIST_ITEM.match(line) or _SCENARIO.match(line) or _GHERKIN_STEP.match(line)
    ]
    if structured:
        prose = [line for line in narrative if line not in structured]
        return structured, prose
    # Plain prose only: keep the "As a ... I want ... so that ..." part as narrative
    # and treat every other sentence as a criterion.
    prose = " ".join(line.strip() for line in narrative if line.strip())
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", prose) if s]
    story_part = [s for s in sentences if _NARRATIVE.match(s)]
    return [s for s in sentences if s not in story_part], story_part


def _collect_items(lines: list[str]) -> list[str | list[tuple[str, str]]]:
    """Group lines into criteria.

    A list item becomes a string; a Gherkin scenario becomes a list of (keyword, text)
    pairs whose first element is ("scenario", name).
    """
    items: list[str | list[tuple[str, str]]] = []
    scenario: list[tuple[str, str]] | None = None
    in_list_item = False
    for raw in lines:
        line = raw.strip()
        if not line:
            in_list_item = False
            continue
        if in_list_item and raw[:1].isspace() and not _LIST_ITEM.match(raw):
            items[-1] += " " + line  # indented continuation of a wrapped list item
            continue
        in_list_item = False
        if match := _SCENARIO.match(line):
            scenario = [("scenario", match["name"])]
            items.append(scenario)
        elif _INLINE_GWT.match(_clean(line)):
            scenario = None
            items.append(line)  # a one-line "Given ..., when ..., then ..."
        elif match := _GHERKIN_STEP.match(line):
            keyword = match["kw"].lower()
            # Steps without a "Scenario:" line, or a new Given after a Then, start a scenario.
            if scenario is None or (keyword == "given" and any(k == "then" for k, _ in scenario)):
                scenario = [("scenario", "")]
                items.append(scenario)
            scenario.append((keyword, match["text"]))
        elif match := _LIST_ITEM.match(line):
            scenario = None
            in_list_item = True
            items.append(match["text"])
        else:
            scenario = None
            items.append(line)
    return items


def _to_criterion(criterion_id: str, item: str | list[tuple[str, str]]) -> AcceptanceCriterion:
    if isinstance(item, list):
        return _scenario_criterion(criterion_id, item)

    text = _clean(item)
    match = _INLINE_GWT.match(text)
    if not match:
        return AcceptanceCriterion(id=criterion_id, text=text)
    return AcceptanceCriterion(
        id=criterion_id,
        text=text,
        given=split_conditions(match["given"]) if match["given"] else [],
        when=[match["when"].strip()],
        then=[match["then"].strip()],
    )


def _scenario_criterion(criterion_id: str, steps: list[tuple[str, str]]) -> AcceptanceCriterion:
    parts: dict[str, list[str]] = {"given": [], "when": [], "then": []}
    current = "given"
    for keyword, text in steps[1:]:
        if keyword in parts:
            current = keyword
        parts[current].append(_clean(text))
    name = _clean(steps[0][1])
    summary = " ".join(
        f"{key.capitalize()} {'; '.join(values)}." for key, values in parts.items() if values
    )
    text = f"{name}: {summary}" if name else summary
    return AcceptanceCriterion(id=criterion_id, text=text, **parts)


def split_conditions(text: str) -> list[str]:
    """Split 'A is true and B is not exceeded' into two conditions.

    Only splits when every part reads like a clause, so 'a user with name and email'
    stays one condition.
    """
    parts = [part.strip(" ,") for part in re.split(r",?\s+and\s+", text.strip(), flags=re.I)]
    if len(parts) > 1 and all(_CLAUSE_VERB.search(part) for part in parts):
        return parts
    return [text.strip(" ,")]
