import pytest
from pydantic import ValidationError

from tcgen.models import (
    AcceptanceCriterion,
    CaseType,
    DraftSuite,
    Priority,
    Technique,
    TestCase,
    TestCaseDraft,
    TestSuite,
)


def make_case(case_id: str, ref: str | None) -> TestCase:
    return TestCase(
        id=case_id, title="A case", steps=["Do it"], expected_result="Done", requirement_ref=ref
    )


def test_draft_normalises_llm_style_values():
    draft = TestCaseDraft(
        title="Amount above maximum",
        steps="Open the form\nEnter 50,000.01",
        preconditions="User is logged in",
        expected_result="Amount is rejected",
        priority="p1",
        type="Negative",
        technique="Boundary-Value Analysis",
    )
    assert draft.steps == ["Open the form", "Enter 50,000.01"]
    assert draft.preconditions == ["User is logged in"]
    assert draft.priority is Priority.HIGH
    assert draft.type is CaseType.NEGATIVE
    assert draft.technique is Technique.BOUNDARY_VALUE_ANALYSIS


@pytest.mark.parametrize("alias", ["BVA", "bva", "boundary value"])
def test_technique_aliases(alias):
    draft = TestCaseDraft(title="abc", steps=["x"], expected_result="y", technique=alias)
    assert draft.technique is Technique.BOUNDARY_VALUE_ANALYSIS


@pytest.mark.parametrize(
    "bad",
    [
        {"title": "ok title", "steps": [], "expected_result": "y"},  # no steps
        {"title": "ok title", "steps": ["x"], "expected_result": ""},  # empty expected
        {"title": "ok title", "steps": ["x"], "expected_result": "y", "type": "smoke"},
        {"title": "ok title", "steps": ["x"], "expected_result": "y", "priority": "urgent"},
        {"steps": ["x"], "expected_result": "y"},  # missing title
    ],
)
def test_invalid_drafts_are_rejected(bad):
    with pytest.raises(ValidationError):
        TestCaseDraft(**bad)


def test_draft_suite_needs_at_least_one_case():
    with pytest.raises(ValidationError):
        DraftSuite(cases=[])


def test_case_id_must_be_simple_identifier():
    with pytest.raises(ValidationError):
        TestCase(id="TC 1; drop", title="abc", steps=["x"], expected_result="y")


def test_technique_label():
    assert Technique.BOUNDARY_VALUE_ANALYSIS.label == "Boundary value analysis"


def test_suite_coverage_is_derived_from_cases():
    suite = TestSuite(
        title="Login",
        story="...",
        criteria=[
            AcceptanceCriterion(id="AC-1", text="a"),
            AcceptanceCriterion(id="AC-2", text="b"),
        ],
        cases=[make_case("TC-001", "AC-1"), make_case("TC-002", "AC-1"), make_case("TC-003", None)],
    )
    rows = {row.criterion_id: row for row in suite.coverage}
    assert rows["AC-1"].case_ids == ["TC-001", "TC-002"]
    assert rows["AC-1"].covered and not rows["AC-2"].covered
    assert suite.coverage_percent == 50.0
    assert suite.unlinked_case_ids == ["TC-003"]

    # Editing the cases updates coverage automatically.
    suite.cases.append(make_case("TC-004", "AC-2"))
    assert suite.coverage_percent == 100.0


def test_suite_round_trips_through_json_including_computed_fields():
    suite = TestSuite(
        title="t",
        story="s",
        criteria=[AcceptanceCriterion(id="AC-1", text="a")],
        cases=[make_case("TC-001", "AC-1")],
    )
    data = suite.model_dump(mode="json")
    assert data["coverage_percent"] == 100.0
    assert TestSuite.model_validate(data) == suite


def test_empty_suite_has_zero_coverage():
    assert TestSuite(title="t", story="s").coverage_percent == 0.0
