"""Offline generator: applies ISTQB test design techniques to parsed acceptance criteria.

No model is needed. The output is a solid skeleton that a tester reviews and refines:
- Given/When/Then criteria   -> one scenario case (equivalence partitioning, valid class)
- several "and" conditions   -> decision table (collapsed: all true + each one false)
- numeric / length ranges    -> boundary value analysis (2-value) + a valid partition
- allowed value lists        -> equivalence partitioning (each valid value + one invalid)
- required / format rules    -> negative equivalence partitions
- "after N attempts"         -> state transition (N-1 vs N)
- time limits, date rules    -> boundary value analysis on time
- keyword catalogue          -> error guessing (security, double submit, session expiry)
"""

import re
from decimal import ROUND_HALF_UP, Decimal

from tcgen import constraints as rules
from tcgen.models import AcceptanceCriterion, CaseType, Priority, TestCaseDraft
from tcgen.models import Technique as T
from tcgen.parsing import Story

_NEGATIVE_WORDS = re.compile(
    r"\b(?:invalid|wrong|incorrect|reject\w*|error|denied|blocked|locked|fails?|failed|"
    r"insufficient|not|cannot|exceed\w*)\b",
    re.I,
)
_STATE_WORDS = re.compile(
    r"\b(?:locked|unlocked|blocked|suspended|activated|deactivated|pending|expired)\b", re.I
)
_OTHER_FIELDS_VALID = "All other fields contain valid values"


def _sentence(text: str) -> str:
    text = text.strip().rstrip(".")
    return text[:1].upper() + text[1:] + "." if text else text


def _short(text: str, limit: int = 100) -> str:
    text = text.strip().rstrip(".")
    if len(text) <= limit:
        return text[:1].upper() + text[1:]
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut[:1].upper() + cut[1:] + "..."


def _plural(n: int | Decimal, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def negate(condition: str) -> str | None:
    """'the limit is not exceeded' -> 'the limit is exceeded'; None if no simple negation."""
    for verb in ("is", "are"):
        if f" {verb} not " in condition:
            return condition.replace(f" {verb} not ", f" {verb} ", 1)
        if f" {verb} " in condition:
            return condition.replace(f" {verb} ", f" {verb} not ", 1)
    return None


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _case(
    ref: str | None,
    title: str,
    steps: list[str],
    expected: str,
    *,
    preconditions: list[str] | None = None,
    priority: Priority = Priority.MEDIUM,
    type: CaseType = CaseType.FUNCTIONAL,
    technique: T = T.EQUIVALENCE_PARTITIONING,
) -> TestCaseDraft:
    return TestCaseDraft(
        title=title,
        preconditions=preconditions or [],
        steps=steps,
        expected_result=expected,
        priority=priority,
        type=type,
        technique=technique,
        requirement_ref=ref,
    )


class RuleBasedGenerator:
    name = "rule-based"

    def generate(self, story: Story) -> list[TestCaseDraft]:
        precisions = dict(filter(None, (rules.precision(c.text) for c in story.criteria)))
        cases: list[TestCaseDraft] = []
        for criterion in story.criteria:
            cases.extend(self._cases_for(criterion, precisions))
        cases.extend(error_guessing_cases(story))
        return cases

    def _cases_for(
        self, criterion: AcceptanceCriterion, precisions: dict[str, int]
    ) -> list[TestCaseDraft]:
        text, ref = criterion.text, criterion.id
        field, _ = rules.field_name(text)
        cases: list[TestCaseDraft] = []

        if criterion.when and len(criterion.given) >= 2:
            cases += decision_table_cases(criterion)
        elif criterion.when:
            cases.append(scenario_case(criterion))

        if rules.is_required(text):
            cases.append(required_case(ref, field))
        if fmt := rules.format_rule(text):
            cases += format_cases(ref, field, fmt)
        if value_range := rules.numeric_range(text):
            decimals = _decimals_for(value_range, precisions)
            cases += boundary_cases(ref, value_range, decimals)
        if rules.is_required(text) and (fmt or (value_range and value_range.is_length)):
            cases.append(whitespace_case(ref, field))
        if precision := rules.precision(text):
            cases += precision_cases(ref, *precision)
        if values := rules.allowed_values(text):
            cases += allowed_value_cases(ref, field, values)
        if direction := rules.date_rule(text):
            cases += date_cases(ref, field, direction)
        if threshold := rules.threshold(text):
            cases += threshold_cases(ref, threshold)
        if limit := rules.time_limit(text):
            cases += time_limit_cases(criterion, limit)
        if rules.must_differ(text):
            cases.append(must_differ_case(ref, field))
        if rules.requires_uniqueness(text):
            cases.append(duplicate_case(criterion))

        return cases or [generic_case(criterion)]


# --- Equivalence partitioning / scenarios -------------------------------------------------


def scenario_case(criterion: AcceptanceCriterion) -> TestCaseDraft:
    when, then = "; ".join(criterion.when), " and ".join(criterion.then)
    negative = bool(_NEGATIVE_WORDS.search(then))
    return _case(
        criterion.id,
        _short(f"When {when}, {then}"),
        [_sentence(step) for step in criterion.when],
        _sentence(then),
        preconditions=[_sentence(g) for g in criterion.given],
        priority=Priority.HIGH,
        type=CaseType.NEGATIVE if negative else CaseType.FUNCTIONAL,
        technique=T.STATE_TRANSITION
        if _STATE_WORDS.search(criterion.text)
        else T.EQUIVALENCE_PARTITIONING,
    )


def generic_case(criterion: AcceptanceCriterion) -> TestCaseDraft:
    """Fallback for a criterion with no recognised pattern: one case to refine by hand."""
    return _case(
        criterion.id,
        _short(f"Verify: {criterion.text}"),
        [
            f"Set up the situation described in {criterion.id}",
            f"Exercise the behaviour: {criterion.text}",
            "Observe the system response",
        ],
        _sentence(criterion.text),
        preconditions=[f"Test data prepared for {criterion.id}"],
        priority=Priority.MEDIUM,
    )


def required_case(ref: str, field: str) -> TestCaseDraft:
    return _case(
        ref,
        f"{field}: empty value is rejected",
        [f"Leave '{field}' empty", "Submit the form"],
        f"Submission is blocked and a validation message says that {field} is required.",
        preconditions=[_OTHER_FIELDS_VALID],
        priority=Priority.HIGH,
        type=CaseType.NEGATIVE,
    )


def format_cases(ref: str, field: str, fmt: str) -> list[TestCaseDraft]:
    examples = {
        "email": [("missing '@'", "user.example.com"), ("missing domain", "user@")],
    }.get(fmt, [(f"invalid {fmt}", "not-a-valid-value")])
    return [
        _case(
            ref,
            f"{field}: invalid {fmt} format ({problem}) is rejected",
            [f"Enter '{value}' in '{field}'", "Submit the form"],
            f"The value is rejected with a message asking for a valid {fmt}.",
            preconditions=[_OTHER_FIELDS_VALID],
            priority=Priority.HIGH,
            type=CaseType.NEGATIVE,
        )
        for problem, value in examples
    ]


def allowed_value_cases(ref: str, field: str, values: list[str]) -> list[TestCaseDraft]:
    cases = [
        _case(
            ref,
            f"{field}: allowed value '{value}' is accepted",
            [f"Select '{value}' for '{field}'", "Submit the form"],
            f"The entry is saved with {field} = '{value}'.",
            preconditions=[_OTHER_FIELDS_VALID],
        )
        for value in values
    ]
    cases.append(
        _case(
            ref,
            f"{field}: value outside the allowed list is rejected",
            [
                f"Send a value that is not in the list ({', '.join(values)}), e.g. 'Other' "
                "(use the API or edit the request if the UI only offers a dropdown)",
                "Submit",
            ],
            f"The value is rejected; only {', '.join(values)} are accepted.",
            preconditions=[_OTHER_FIELDS_VALID],
            priority=Priority.HIGH,
            type=CaseType.NEGATIVE,
        )
    )
    return cases


def must_differ_case(ref: str, subject: str) -> TestCaseDraft:
    return _case(
        ref,
        f"{subject}: same value for both is rejected",
        [f"Choose the same value for both: {subject.lower()}", "Submit"],
        "The request is rejected with a message that the values must be different.",
        priority=Priority.HIGH,
        type=CaseType.NEGATIVE,
    )


def duplicate_case(criterion: AcceptanceCriterion) -> TestCaseDraft:
    messages = rules.quoted_messages(criterion.text)
    expected = "The duplicate is rejected and no second record is created"
    if messages:
        expected += f'; the message "{messages[0]}" is shown'
    return _case(
        criterion.id,
        "Duplicate record is rejected",
        [
            f"Create a valid record as described in {criterion.id}",
            "Create a second record with the same key values",
            "Submit",
        ],
        expected + ".",
        priority=Priority.HIGH,
        type=CaseType.NEGATIVE,
    )


# --- Decision table --------------------------------------------------------------------


def decision_table_cases(criterion: AcceptanceCriterion) -> list[TestCaseDraft]:
    """Collapsed decision table for an AND of conditions: all true, then each one false."""
    conditions, then = criterion.given, " and ".join(criterion.then)
    steps = [_sentence(step) for step in criterion.when]
    cases = [
        _case(
            criterion.id,
            _short(f"Decision table rule 1: all conditions true -> {then}"),
            steps,
            _sentence(then),
            preconditions=[_sentence(c) for c in conditions],
            priority=Priority.HIGH,
            technique=T.DECISION_TABLE,
        )
    ]
    for number, false_condition in enumerate(conditions, start=2):
        flipped = negate(false_condition) or f"NOT ({false_condition})"
        preconditions = [_sentence(flipped if c is false_condition else c) for c in conditions]
        cases.append(
            _case(
                criterion.id,
                _short(f"Decision table rule {number}: {flipped}"),
                steps,
                f"The action is not completed ('{then}' does not happen) and the user is told why.",
                preconditions=preconditions,
                priority=Priority.HIGH,
                type=CaseType.NEGATIVE,
                technique=T.DECISION_TABLE,
            )
        )
    return cases


# --- Boundary value analysis ---------------------------------------------------------------


def _decimals_for(value_range: rules.NumericRange, precisions: dict[str, int]) -> int:
    """Precision decides the boundary step: 10 EGP with 2 decimals -> 9.99 / 10.00."""
    if value_range.is_length:
        return 0
    name = value_range.field.lower()
    for field, decimals in precisions.items():
        if field.lower() in name or name in field.lower():
            return decimals
    written = [
        max(0, -n.as_tuple().exponent)
        for n in (value_range.minimum, value_range.maximum)
        if n is not None
    ]
    decimals = max(written, default=0)
    return max(decimals, 2) if value_range.unit in rules.CURRENCIES else decimals


def _value_text(
    value: Decimal, decimals: int, value_range: rules.NumericRange, with_unit: bool = True
) -> str:
    unit = f" {value_range.unit}" if value_range.unit and with_unit else ""
    return f"{value:,.{decimals}f}{unit}"


def _is_aggregate(field: str) -> bool:
    """'Total of transfers in one day' is not a form field: it is reached over many actions."""
    return bool(re.search(r"\b(?:total|sum|daily|per day|in one day)\b", field, re.I))


def boundary_cases(ref: str, value_range: rules.NumericRange, decimals: int) -> list[TestCaseDraft]:
    field, low, high = value_range.field, value_range.minimum, value_range.maximum
    step = Decimal(1).scaleb(-decimals)
    bounds = [_value_text(v, decimals, value_range, False) for v in (low, high) if v is not None]
    allowed = " to ".join(bounds) + (f" {value_range.unit}" if value_range.unit else "")
    if low is None:
        allowed = f"at most {allowed}"
    elif high is None:
        allowed = f"at least {allowed}"

    def enter(shown: str) -> str:
        if value_range.is_length:
            return f"Enter a value of {shown} in '{field}'"
        if _is_aggregate(field):
            return f"Arrange that the {field.lower()} reaches {shown} with this action"
        return f"Enter {shown} in '{field}'"

    points: list[tuple[str, Decimal, bool]] = []
    if low is not None:
        if not (value_range.is_length and low - step < 0):  # no "-1 characters"
            points.append(("just below the minimum", low - step, False))
        points.append(("minimum", low, True))
    if high is not None:
        points += [("maximum", high, True), ("just above the maximum", high + step, False)]

    cases = []
    for label, value, valid in points:
        shown = _value_text(value, decimals, value_range)
        cases.append(
            _case(
                ref,
                f"{field}: {label} ({shown}) is {'accepted' if valid else 'rejected'}",
                [enter(shown), "Submit"],
                "The value is accepted and the action completes."
                if valid
                else f"The value is rejected with a validation message (allowed: {allowed}).",
                preconditions=[_OTHER_FIELDS_VALID],
                priority=Priority.MEDIUM if valid else Priority.HIGH,
                type=CaseType.BOUNDARY,
                technique=T.BOUNDARY_VALUE_ANALYSIS,
            )
        )

    # One representative of the valid partition (equivalence partitioning).
    if low is not None and high is not None:
        middle = (low + high) / 2
    else:
        middle = (low * 2 or Decimal(10)) if low is not None else high / 2
    middle = middle.quantize(step, rounding=ROUND_HALF_UP)
    shown = _value_text(middle, decimals, value_range)
    cases.append(
        _case(
            ref,
            f"{field}: typical valid value ({shown}) is accepted",
            [enter(shown), "Submit"],
            "The value is accepted and the action completes.",
            preconditions=[_OTHER_FIELDS_VALID],
        )
    )
    if not (value_range.is_length or _is_aggregate(field)):
        cases.append(
            _case(
                ref,
                f"{field}: non-numeric input is rejected",
                [f"Enter 'abc' in '{field}'", "Submit"],
                "The value is rejected with a message that a number is required; nothing is saved.",
                preconditions=[_OTHER_FIELDS_VALID],
                type=CaseType.NEGATIVE,
                technique=T.ERROR_GUESSING,
            )
        )
    return cases


def precision_cases(ref: str, field: str, decimals: int) -> list[TestCaseDraft]:
    valid = "12" if decimals == 0 else "12." + "5" * decimals
    invalid = "12." + "5" * (decimals + 1)
    return [
        _case(
            ref,
            f"{field}: value with {_plural(decimals, 'decimal place')} ({valid}) is accepted",
            [f"Enter {valid} in '{field}'", "Submit"],
            "The value is accepted and stored without rounding.",
            preconditions=[_OTHER_FIELDS_VALID],
            type=CaseType.BOUNDARY,
            technique=T.BOUNDARY_VALUE_ANALYSIS,
        ),
        _case(
            ref,
            f"{field}: value with {decimals + 1} decimal places ({invalid}) is rejected",
            [f"Enter {invalid} in '{field}'", "Submit"],
            f"The value is rejected (at most {_plural(decimals, 'decimal place')}); it is not "
            "silently rounded.",
            preconditions=[_OTHER_FIELDS_VALID],
            priority=Priority.HIGH,
            type=CaseType.BOUNDARY,
            technique=T.BOUNDARY_VALUE_ANALYSIS,
        ),
    ]


def date_cases(ref: str, field: str, forbidden: str) -> list[TestCaseDraft]:
    outside = "tomorrow" if forbidden == "future" else "yesterday"
    return [
        _case(
            ref,
            f"{field}: today's date is accepted",
            [f"Set '{field}' to today's date", "Submit"],
            "The entry is accepted.",
            preconditions=[_OTHER_FIELDS_VALID],
            type=CaseType.BOUNDARY,
            technique=T.BOUNDARY_VALUE_ANALYSIS,
        ),
        _case(
            ref,
            f"{field}: {outside}'s date is rejected",
            [f"Set '{field}' to {outside}'s date", "Submit"],
            f"The entry is rejected with a message that {field} cannot be in the {forbidden}.",
            preconditions=[_OTHER_FIELDS_VALID],
            priority=Priority.HIGH,
            type=CaseType.BOUNDARY,
            technique=T.BOUNDARY_VALUE_ANALYSIS,
        ),
        _case(
            ref,
            f"{field}: impossible calendar date is rejected",
            [f"Enter 31/02 of the current year in '{field}'", "Submit"],
            "The date is rejected as invalid; nothing is saved.",
            preconditions=[_OTHER_FIELDS_VALID],
            type=CaseType.NEGATIVE,
            technique=T.ERROR_GUESSING,
        ),
    ]


def whitespace_case(ref: str, field: str) -> TestCaseDraft:
    return _case(
        ref,
        f"{field}: spaces-only input is treated as empty",
        [f"Enter only spaces in '{field}'", "Submit the form"],
        f"The value is rejected exactly like an empty {field}.",
        preconditions=[_OTHER_FIELDS_VALID],
        type=CaseType.NEGATIVE,
        technique=T.ERROR_GUESSING,
    )


# --- State transition and time limits ----------------------------------------------------------


def threshold_cases(ref: str, threshold: rules.Threshold) -> list[TestCaseDraft]:
    n, event, outcome = threshold.count, threshold.event, threshold.outcome
    state = re.sub(r"\s+(?:for|within)\s+\d+\s+\w+$", "", outcome)  # drop "for 15 minutes"
    return [
        _case(
            ref,
            f"{n - 1} {event} attempts do not trigger the transition",
            [f"Perform {n - 1} consecutive {event} attempts", "Check the resulting state"],
            _sentence(f"No transition yet: {negate(state) or 'NOT (' + state + ')'}"),
            priority=Priority.HIGH,
            technique=T.STATE_TRANSITION,
        ),
        _case(
            ref,
            f"{_ordinal(n)} {event} attempt triggers the transition",
            [f"Perform {n} consecutive {event} attempts", "Check the resulting state"],
            _sentence(outcome),
            priority=Priority.HIGH,
            technique=T.STATE_TRANSITION,
        ),
    ]


_SMALLER_UNIT = {"minute": "seconds", "hour": "minutes", "day": "hours"}


def _just_before(amount: int, unit: str) -> str:
    singular = unit.rstrip("s")
    if singular in _SMALLER_UNIT:
        smaller = _SMALLER_UNIT[singular]
        last = 23 if singular == "day" else 59
        return f"{amount - 1} {singular}s {last} {smaller}"
    return f"{amount - 1} {singular}s"


def time_limit_cases(criterion: AcceptanceCriterion, limit: rules.TimeLimit) -> list[TestCaseDraft]:
    """BVA on time: just before the limit vs. exactly at the limit."""
    ref, text = criterion.id, criterion.text
    before, at = _just_before(limit.amount, limit.unit), f"{limit.amount} {limit.unit}"
    if limit.kind == "for":
        # "the account is locked for 15 minutes": the state must last exactly that long.
        clause = text[: text.lower().index(f"for {limit.amount}")].rstrip(" ,")
        state = re.split(r",\s*", clause)[-1]
        expected_before = f"Still in effect: {state}."
        ended = negate(state)
        expected_at = (
            _sentence(f"{ended} any more; normal behaviour resumes")
            if ended
            else f"No longer in effect: {state}; normal behaviour resumes."
        )
    else:
        outcome = " and ".join(criterion.then) or text
        expected_before = f"The time rule is not triggered yet, so this does not happen: {outcome}."
        expected_at = _sentence(outcome)
    setup = f"Reach the situation in {ref}: {'; '.join(criterion.given) or text}"
    return [
        _case(
            ref,
            f"Just before the {at} limit ({before})",
            [setup, f"Wait {before}", "Try the action again"],
            expected_before,
            priority=Priority.HIGH,
            type=CaseType.BOUNDARY,
            technique=T.BOUNDARY_VALUE_ANALYSIS,
        ),
        _case(
            ref,
            f"Exactly at the {at} limit",
            [setup, f"Wait {at}", "Try the action again"],
            expected_at,
            priority=Priority.HIGH,
            type=CaseType.BOUNDARY,
            technique=T.BOUNDARY_VALUE_ANALYSIS,
        ),
    ]


# --- Error guessing (story-level keyword catalogue) ---------------------------------------------


def _find_ref(story: Story, pattern: re.Pattern[str]) -> str | None:
    """First criterion matching the pattern, preferring plain rules over scenarios."""
    ordered = sorted(story.criteria, key=lambda c: bool(c.when))
    return next((c.id for c in ordered if pattern.search(c.text)), None)


_CATALOGUE: list[tuple[re.Pattern[str], TestCaseDraft]] = [
    (
        re.compile(r"\bpassword\b", re.I),
        _case(
            None,
            "Password is masked and never exposed",
            [
                "Type a password in the password field",
                "Inspect the field, the page URL and the network request",
            ],
            "Characters are masked, and the password never appears in the URL, page source "
            "or logs.",
            priority=Priority.HIGH,
            type=CaseType.SECURITY,
            technique=T.ERROR_GUESSING,
        ),
    ),
    (
        re.compile(r"\b(?:email|username|log ?in|sign ?in)\b", re.I),
        _case(
            None,
            "SQL injection text in an input field is handled safely",
            ["Enter ' OR '1'='1' -- in the email/username field", "Enter any password", "Submit"],
            "Login is refused with the normal error message; no database error or stack "
            "trace is shown.",
            priority=Priority.HIGH,
            type=CaseType.SECURITY,
            technique=T.ERROR_GUESSING,
        ),
    ),
    (
        re.compile(r"\b(?:confirm|save|submit|transfer)\w*", re.I),
        _case(
            None,
            "Double-clicking the submit button processes the request only once",
            ["Fill the form with valid data", "Double-click the submit/confirm button quickly"],
            "Exactly one record/transaction is created; the button is disabled while the "
            "request is in progress.",
            type=CaseType.NEGATIVE,
            technique=T.ERROR_GUESSING,
        ),
    ),
    (
        re.compile(r"\blogged in\b", re.I),
        _case(
            None,
            "Expired session while the form is open",
            [
                "Open the form and fill it with valid data",
                "Let the session expire (or delete the session cookie)",
                "Submit",
            ],
            "The user is sent to the login page and no partial data is saved.",
            type=CaseType.NEGATIVE,
            technique=T.ERROR_GUESSING,
        ),
    ),
]


def error_guessing_cases(story: Story) -> list[TestCaseDraft]:
    full_text = " ".join([story.title, story.narrative, *(c.text for c in story.criteria)])
    cases = []
    for pattern, template in _CATALOGUE:
        if pattern.search(full_text):
            cases.append(template.model_copy(update={"requirement_ref": _find_ref(story, pattern)}))
    for criterion in story.criteria:
        for message in rules.quoted_messages(criterion.text):
            cases.append(
                _case(
                    criterion.id,
                    f'Message "{message}" is clear and well placed',
                    [f"Trigger the situation in {criterion.id}", "Read the message shown"],
                    "The text matches the specification exactly, is easy to understand, is shown "
                    "next to the related action and exposes no technical details.",
                    priority=Priority.LOW,
                    type=CaseType.USABILITY,
                    technique=T.ERROR_GUESSING,
                )
            )
    return cases
