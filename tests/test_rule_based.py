from pathlib import Path

import pytest

from tcgen.generators.rule_based import RuleBasedGenerator, negate
from tcgen.models import CaseType, Priority, Technique
from tcgen.parsing import parse_story

EXAMPLES = Path(__file__).parent.parent / "examples"


def generate(text: str):
    return RuleBasedGenerator().generate(parse_story(text))


def titles(cases):
    return [case.title for case in cases]


def test_bva_uses_two_value_boundaries_with_currency_precision():
    cases = generate("Transfer\n- The amount must be between 10 and 50,000 EGP.")
    bva = [c for c in cases if c.technique is Technique.BOUNDARY_VALUE_ANALYSIS]
    assert [c.title for c in bva] == [
        "Amount: just below the minimum (9.99 EGP) is rejected",
        "Amount: minimum (10.00 EGP) is accepted",
        "Amount: maximum (50,000.00 EGP) is accepted",
        "Amount: just above the maximum (50,000.01 EGP) is rejected",
    ]
    assert all(c.type is CaseType.BOUNDARY for c in bva)
    # Invalid boundaries matter more than valid ones.
    assert [c.priority for c in bva] == [
        Priority.HIGH,
        Priority.MEDIUM,
        Priority.MEDIUM,
        Priority.HIGH,
    ]
    assert "Amount: typical valid value (25,005.00 EGP) is accepted" in titles(cases)
    assert "Amount: non-numeric input is rejected" in titles(cases)


def test_bva_step_follows_precision_rule_from_another_criterion():
    cases = generate(
        "Stock\n- Quantity (kg) must be between 1 and 5,000.\n"
        "- Quantity accepts at most 1 decimal place."
    )
    assert "Quantity: just below the minimum (0.9 kg) is rejected" in titles(cases)
    assert "Quantity: just above the maximum (5,000.1 kg) is rejected" in titles(cases)
    assert "Quantity: value with 2 decimal places (12.55) is rejected" in titles(cases)


def test_length_range_and_one_sided_ranges():
    cases = generate(
        "Signup\n- Password is required and must be 8-64 characters long.\n"
        "- Age must be at least 18.\n"
        "- Nickname accepts up to 20 characters."
    )
    found = titles(cases)
    assert "Password: just below the minimum (7 characters) is rejected" in found
    assert "Password: just above the maximum (65 characters) is rejected" in found
    assert "Password: spaces-only input is treated as empty" in found
    assert "Age: just below the minimum (17) is rejected" in found
    assert "Age: typical valid value (36) is accepted" in found
    assert "Nickname: just above the maximum (21 characters) is rejected" in found
    # No "below minimum" case when there is no minimum, and no length-0 nonsense.
    assert not any(t.startswith("Nickname: just below") for t in found)


def test_length_minimum_of_zero_has_no_negative_boundary():
    found = titles(generate("Note\n- Comment must be 0-200 characters."))
    assert not any("just below" in t for t in found)
    numeric = titles(generate("Stock\n- Stock must be at least 0 items."))
    assert "Stock: just below the minimum (-1 items) is rejected" in numeric
    assert "Stock: typical valid value (10 items) is accepted" in numeric


def test_required_field_and_format_give_negative_cases():
    cases = generate("Login\n- Email is required and must be a valid email address.")
    negative = [c for c in cases if c.type is CaseType.NEGATIVE]
    assert {c.title for c in negative} >= {
        "Email: empty value is rejected",
        "Email: invalid email format (missing '@') is rejected",
        "Email: invalid email format (missing domain) is rejected",
    }
    assert all(c.requirement_ref == "AC-1" for c in cases if c.title.startswith("Email"))


def test_given_when_then_becomes_scenario_case():
    (case, *_) = generate(
        "Login\n- Given a registered user, when they log in with valid credentials, "
        "then the dashboard is shown."
    )
    assert case.preconditions == ["A registered user."]
    assert case.steps == ["They log in with valid credentials."]
    assert case.expected_result == "The dashboard is shown."
    assert case.type is CaseType.FUNCTIONAL and case.priority is Priority.HIGH


def test_negative_outcome_is_classified_negative():
    (case, *_) = generate(
        "Login\n- Given the account is locked, when the user logs in, then login is rejected."
    )
    assert case.type is CaseType.NEGATIVE
    assert case.technique is Technique.STATE_TRANSITION


def test_decision_table_for_combined_conditions():
    cases = generate(
        "Transfer\n- Given the balance is sufficient and the daily limit is not exceeded, "
        "when the customer confirms, then the transfer is completed."
    )
    table = [c for c in cases if c.technique is Technique.DECISION_TABLE]
    assert len(table) == 3  # all true + each condition false
    assert table[1].preconditions == [
        "The balance is not sufficient.",
        "The daily limit is not exceeded.",
    ]
    assert table[2].preconditions[1] == "The daily limit is exceeded."
    assert table[2].type is CaseType.NEGATIVE


def test_threshold_gives_state_transition_and_time_boundaries():
    cases = generate(
        "Login\n- After 5 consecutive failed login attempts, the account is locked for 15 minutes."
    )
    found = titles(cases)
    assert "4 failed login attempts do not trigger the transition" in found
    assert "5th failed login attempt triggers the transition" in found
    assert "Just before the 15 minutes limit (14 minutes 59 seconds)" in found
    at_limit = next(c for c in cases if c.title == "Exactly at the 15 minutes limit")
    assert at_limit.expected_result.startswith("The account is not locked any more")


def test_deadline_time_limit_uses_then_clause():
    cases = generate(
        "Edit\n- Given an entry was saved, when the user edits it after 24 hours, "
        "then the change is rejected."
    )
    before = next(c for c in cases if c.title.startswith("Just before"))
    assert "23 hours 59 minutes" in before.title
    assert before.expected_result.endswith("this does not happen: the change is rejected.")


def test_allowed_values_dates_uniqueness_and_differ():
    found = titles(
        generate(
            "Form\n- Product category must be one of Electronics, Clothing or Groceries.\n"
            "- Entry date cannot be in the future.\n"
            '- Only one entry per day is allowed; a duplicate shows "Already exists".\n'
            "- Source and destination accounts must be different."
        )
    )
    assert "Product category: allowed value 'Clothing' is accepted" in found
    assert "Product category: value outside the allowed list is rejected" in found
    assert "Entry date: tomorrow's date is rejected" in found
    assert "Entry date: impossible calendar date is rejected" in found
    assert "Duplicate record is rejected" in found
    assert "Source and destination accounts: same value for both is rejected" in found
    assert 'Message "Already exists" is clear and well placed' in found


def test_past_date_rule():
    found = titles(generate("Booking\n- Travel date cannot be in the past."))
    assert "Travel date: yesterday's date is rejected" in found


def test_unrecognised_criterion_gets_one_generic_case():
    cases = generate("Story\n- The report looks nice.")
    assert len(cases) == 1
    assert cases[0].title == "Verify: The report looks nice"
    assert cases[0].requirement_ref == "AC-1"


def test_error_guessing_catalogue_links_to_best_criterion():
    cases = generate(
        "Login\n- Given a user, when they log in, then the dashboard opens.\n"
        "- Password is required."
    )
    masked = next(c for c in cases if c.title == "Password is masked and never exposed")
    assert masked.type is CaseType.SECURITY
    assert masked.requirement_ref == "AC-2"  # plain rules are preferred over scenarios


def test_negate():
    assert negate("the limit is not exceeded") == "the limit is exceeded"
    assert negate("the accounts are active") == "the accounts are not active"
    assert negate("payment succeeds") is None


@pytest.mark.parametrize("name", ["login_lockout", "money_transfer", "stock_receipt"])
def test_examples_cover_every_acceptance_criterion(name):
    story = parse_story((EXAMPLES / f"{name}.md").read_text())
    cases = RuleBasedGenerator().generate(story)
    covered = {case.requirement_ref for case in cases}
    assert {c.id for c in story.criteria} <= covered
    used = {case.technique for case in cases}
    assert Technique.BOUNDARY_VALUE_ANALYSIS in used and Technique.ERROR_GUESSING in used
