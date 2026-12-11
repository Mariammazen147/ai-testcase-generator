"""Plain CSV (one row per case) and Jira/Xray-style CSV (one row per step)."""

import csv
import io

from tcgen.models import TestSuite

CSV_COLUMNS = [
    "ID",
    "Title",
    "Requirement",
    "Priority",
    "Type",
    "Technique",
    "Preconditions",
    "Steps",
    "Expected Result",
]


def numbered(steps: list[str]) -> str:
    return "\n".join(f"{n}. {step}" for n, step in enumerate(steps, start=1))


def _write(rows: list[list[str]]) -> bytes:
    buffer = io.StringIO()
    csv.writer(buffer).writerows(rows)
    # utf-8-sig adds a BOM so Excel opens non-ASCII text (e.g. Arabic) correctly.
    return buffer.getvalue().encode("utf-8-sig")


def to_csv(suite: TestSuite) -> bytes:
    rows = [CSV_COLUMNS]
    for case in suite.cases:
        rows.append(
            [
                case.id,
                case.title,
                case.requirement_ref or "",
                case.priority.value,
                case.type.value,
                case.technique.label,
                "\n".join(case.preconditions),
                numbered(case.steps),
                case.expected_result,
            ]
        )
    return _write(rows)


# Jira CSV import accepts repeated "Labels" columns for multiple labels. Xray's Test Case
# Importer groups rows with the same "Issue ID" into one test with several steps.
XRAY_COLUMNS = [
    "Issue ID",
    "Summary",
    "Description",
    "Priority",
    "Labels",
    "Labels",
    "Test Type",
    "Action",
    "Data",
    "Expected Result",
    "Requirement",
]


def to_xray_csv(suite: TestSuite) -> bytes:
    rows = [XRAY_COLUMNS]
    for case in suite.cases:
        last = len(case.steps) - 1
        for index, step in enumerate(case.steps):
            first = index == 0
            rows.append(
                [
                    case.id,
                    case.title if first else "",
                    ("Preconditions:\n" + "\n".join(case.preconditions))
                    if first and case.preconditions
                    else "",
                    case.priority.value if first else "",
                    case.type.value if first else "",
                    case.technique.value if first else "",
                    "Manual" if first else "",
                    step,
                    "",
                    case.expected_result if index == last else "",
                    (case.requirement_ref or "") if first else "",
                ]
            )
    return _write(rows)
