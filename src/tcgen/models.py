"""Pydantic models shared by every interface (API, CLI, web UI) and generator."""

import re
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, computed_field, field_validator


def _key(value: str) -> str:
    """Normalise free text such as 'Boundary-Value Analysis' to 'boundary_value_analysis'."""
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


class Priority(StrEnum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class CaseType(StrEnum):
    FUNCTIONAL = "functional"
    NEGATIVE = "negative"
    BOUNDARY = "boundary"
    SECURITY = "security"
    USABILITY = "usability"


class Technique(StrEnum):
    EQUIVALENCE_PARTITIONING = "equivalence_partitioning"
    BOUNDARY_VALUE_ANALYSIS = "boundary_value_analysis"
    DECISION_TABLE = "decision_table"
    STATE_TRANSITION = "state_transition"
    ERROR_GUESSING = "error_guessing"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").capitalize()


# Short forms an LLM (or a person) commonly writes instead of the canonical value.
_PRIORITY_ALIASES = {"p1": "High", "critical": "High", "p2": "Medium", "p3": "Low"}
_TECHNIQUE_ALIASES = {
    "ep": "equivalence_partitioning",
    "equivalence_class_partitioning": "equivalence_partitioning",
    "bva": "boundary_value_analysis",
    "boundary_value": "boundary_value_analysis",
    "decision_table_testing": "decision_table",
    "state_transition_testing": "state_transition",
}


class AcceptanceCriterion(BaseModel):
    """One acceptance criterion parsed from the story; `id` is what test cases trace to."""

    id: str
    text: str
    given: list[str] = Field(default_factory=list)
    when: list[str] = Field(default_factory=list)
    then: list[str] = Field(default_factory=list)


class TestCaseDraft(BaseModel):
    """A test case before it gets an ID. This is the schema an LLM must return."""

    __test__ = False  # stop pytest from trying to collect this class

    title: str = Field(min_length=3)
    preconditions: list[str] = Field(default_factory=list)
    steps: list[str] = Field(min_length=1)
    expected_result: str = Field(min_length=1)
    priority: Priority = Priority.MEDIUM
    type: CaseType = CaseType.FUNCTIONAL
    technique: Technique = Technique.EQUIVALENCE_PARTITIONING
    requirement_ref: str | None = None

    @field_validator("preconditions", "steps", mode="before")
    @classmethod
    def _text_to_list(cls, value: object) -> object:
        if isinstance(value, str):
            return [line.strip() for line in value.splitlines() if line.strip()]
        return value

    @field_validator("priority", mode="before")
    @classmethod
    def _normalise_priority(cls, value: object) -> object:
        if isinstance(value, str):
            return _PRIORITY_ALIASES.get(_key(value), value.strip().capitalize())
        return value

    @field_validator("type", mode="before")
    @classmethod
    def _normalise_type(cls, value: object) -> object:
        return _key(value) if isinstance(value, str) else value

    @field_validator("technique", mode="before")
    @classmethod
    def _normalise_technique(cls, value: object) -> object:
        if isinstance(value, str):
            key = _key(value)
            return _TECHNIQUE_ALIASES.get(key, key)
        return value


class TestCase(TestCaseDraft):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")


class DraftSuite(BaseModel):
    """Top-level object the LLM is asked to produce."""

    cases: list[TestCaseDraft] = Field(min_length=1)


class CoverageRow(BaseModel):
    criterion_id: str
    criterion: str
    case_ids: list[str]

    @computed_field
    @property
    def covered(self) -> bool:
        return bool(self.case_ids)


class TestSuite(BaseModel):
    __test__ = False

    title: str
    story: str
    criteria: list[AcceptanceCriterion] = Field(default_factory=list)
    cases: list[TestCase] = Field(default_factory=list)
    provider: str = "rule-based"
    notes: list[str] = Field(default_factory=list)
    duplicates_removed: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # Coverage is always derived from the current cases, so it stays correct
    # after a reviewer edits, adds or deletes cases in the web UI.
    @computed_field
    @property
    def coverage(self) -> list[CoverageRow]:
        return [
            CoverageRow(
                criterion_id=criterion.id,
                criterion=criterion.text,
                case_ids=[case.id for case in self.cases if case.requirement_ref == criterion.id],
            )
            for criterion in self.criteria
        ]

    @computed_field
    @property
    def coverage_percent(self) -> float:
        rows = self.coverage
        if not rows:
            return 0.0
        return round(100 * sum(row.covered for row in rows) / len(rows), 1)

    @computed_field
    @property
    def unlinked_case_ids(self) -> list[str]:
        known = {criterion.id for criterion in self.criteria}
        return [case.id for case in self.cases if case.requirement_ref not in known]
