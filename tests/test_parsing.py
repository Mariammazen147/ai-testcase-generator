from decimal import Decimal

import pytest

from tcgen import constraints as rules
from tcgen.parsing import parse_story, split_conditions

MARKDOWN_STORY = """\
# Login with lockout

As a customer, I want to log in
so that I can see my account.

## Notes
- This bullet is a note, not a criterion.

## Acceptance Criteria
1. Given a registered user, when they submit valid credentials, then the dashboard opens.
2. Password is required and must be 8-64 characters long.
- **Email** must be a valid email address
  and is case-insensitive.
"""


def test_markdown_story_with_criteria_section():
    story = parse_story(MARKDOWN_STORY)
    assert story.title == "Login with lockout"
    assert story.narrative == "As a customer, I want to log in so that I can see my account."
    assert [c.id for c in story.criteria] == ["AC-1", "AC-2", "AC-3"]

    first = story.criteria[0]
    assert first.given == ["a registered user"]
    assert first.when == ["they submit valid credentials"]
    assert first.then == ["the dashboard opens"]
    # Markdown emphasis is stripped and wrapped lines are joined.
    assert story.criteria[2].text == (
        "Email must be a valid email address and is case-insensitive."
    )


def test_gherkin_scenarios_become_criteria():
    story = parse_story(
        """Feature: Transfer
Scenario: Enough balance
  Given the balance is 500
  And the daily limit is not reached
  When the user transfers 100
  Then the transfer succeeds
  And a reference is shown
Scenario: Not enough balance
  Given the balance is 50
  When the user transfers 100
  Then the transfer is rejected
"""
    )
    assert story.title == "Feature: Transfer"
    first, second = story.criteria
    assert first.given == ["the balance is 500", "the daily limit is not reached"]
    assert first.then == ["the transfer succeeds", "a reference is shown"]
    assert first.text.startswith("Enough balance: Given the balance is 500;")
    assert second.when == ["the user transfers 100"]


def test_gherkin_steps_without_scenario_lines_are_split_on_new_given():
    story = parse_story("Title\nGiven a\nWhen b\nThen c\nGiven d\nWhen e\nThen f\n")
    assert [c.given for c in story.criteria] == [["a"], ["d"]]


def test_plain_prose_is_split_into_sentences():
    story = parse_story(
        "Stock entry\nAs a clerk I want to log stock. Zone is required. "
        "Quantity must be between 1 and 5000."
    )
    assert story.narrative == "As a clerk I want to log stock."
    assert [c.text for c in story.criteria] == [
        "Zone is required.",
        "Quantity must be between 1 and 5000.",
    ]


def test_bullets_without_heading_are_criteria():
    story = parse_story("Story title\n\nSome context.\n\n- Rule one is here\n- Rule two\n")
    assert [c.text for c in story.criteria] == ["Rule one is here", "Rule two"]
    assert story.narrative == "Some context."


def test_empty_story_is_rejected():
    with pytest.raises(ValueError):
        parse_story("   \n  ")


def test_split_conditions_only_splits_full_clauses():
    assert split_conditions("the balance is sufficient and the limit is not exceeded") == [
        "the balance is sufficient",
        "the limit is not exceeded",
    ]
    assert split_conditions("a user with name and email") == ["a user with name and email"]


# --- constraint extraction ------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Quantity (kg) is required", ("Quantity", "kg")),
        ("The transfer amount must be positive", ("Transfer amount", "")),
        ("Entry date cannot be in the future", ("Entry date", "")),
        ("Something completely different", ("the value", "")),
    ],
)
def test_field_name(text, expected):
    assert rules.field_name(text) == expected


@pytest.mark.parametrize(
    "text, low, high, unit",
    [
        ("Amount must be between 10 and 50,000 EGP.", "10", "50000", "EGP"),
        ("Age must be from 18 to 65 years", "18", "65", "years"),
        ("Password must be 8-64 characters long", "8", "64", "characters"),
        ("Weight must be at least 0.5 kg", "0.5", None, "kg"),
        ("The daily total must not exceed 100,000 EGP", None, "100000", "EGP"),
        ("Name accepts up to 50 characters", None, "50", "characters"),
    ],
)
def test_numeric_range(text, low, high, unit):
    found = rules.numeric_range(text)
    assert found.minimum == (Decimal(low) if low else None)
    assert found.maximum == (Decimal(high) if high else None)
    assert found.unit == unit


def test_numeric_range_ignores_decimal_place_rules_and_plain_text():
    assert rules.numeric_range("Amount accepts at most 2 decimal places") is None
    assert rules.numeric_range("Zone is required") is None


def test_precision_rules():
    assert rules.precision("Quantity accepts at most 1 decimal place") == ("Quantity", 1)
    assert rules.precision("Birds count must be a whole number") == ("Birds count", 0)
    assert rules.precision("Zone is required") is None


def test_other_rules():
    text = "Product category must be one of Electronics, Clothing or Groceries."
    assert rules.allowed_values(text) == [
        "Electronics",
        "Clothing",
        "Groceries",
    ]
    assert rules.is_required("Zone is required.")
    assert rules.is_required("Name cannot be empty")
    assert rules.format_rule("Email must be a valid email address") == "email"
    assert rules.format_rule("they submit a valid email and password") is None
    assert rules.threshold("After 3 failed attempts, the card is blocked.") == rules.Threshold(
        3, "failed", "the card is blocked"
    )
    assert rules.time_limit("locked for 15 minutes") == rules.TimeLimit(15, "minutes", "for")
    assert rules.date_rule("Date cannot be in the past") == "past"
    assert rules.must_differ("Source and destination must be different")
    assert rules.requires_uniqueness("Only one entry per day is allowed")
    assert rules.quoted_messages('shows "Entry already exists"') == ["Entry already exists"]
