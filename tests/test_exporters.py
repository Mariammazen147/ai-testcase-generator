import csv
import io
import json

import pytest
from openpyxl import load_workbook

from tcgen.exporters import ExportFormat, export_suite, filename_for
from tcgen.models import AcceptanceCriterion, TestCase, TestSuite


@pytest.fixture
def suite() -> TestSuite:
    return TestSuite(
        title="Money transfer | limits",
        story="...",
        provider="rule-based",
        notes=["Example note"],
        criteria=[
            AcceptanceCriterion(id="AC-1", text="Amount must be between 10 and 50,000 EGP."),
            AcceptanceCriterion(id="AC-2", text="Accounts must differ."),
        ],
        cases=[
            TestCase(
                id="TC-001",
                title="Amount: just above the maximum (50,000.01 EGP) is rejected",
                preconditions=["The customer is logged in", "Balance is 60,000 EGP"],
                steps=["Enter 50,000.01 EGP in 'Amount'", "Submit"],
                expected_result="The value is rejected.",
                priority="High",
                type="boundary",
                technique="boundary_value_analysis",
                requirement_ref="AC-1",
            ),
            TestCase(
                id="TC-002",
                title="Typical amount is accepted",
                steps=["Enter 100 EGP"],
                expected_result="Accepted.",
                requirement_ref=None,
            ),
        ],
    )


def read_csv(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def test_csv_has_one_row_per_case(suite):
    rows = read_csv(export_suite(suite, "csv"))
    assert rows[0][:3] == ["ID", "Title", "Requirement"]
    assert len(rows) == 3
    assert rows[1][7] == "1. Enter 50,000.01 EGP in 'Amount'\n2. Submit"
    assert rows[1][5] == "Boundary value analysis"
    assert export_suite(suite, "csv").startswith(b"\xef\xbb\xbf")  # BOM for Excel


def test_xray_csv_has_one_row_per_step(suite):
    rows = read_csv(export_suite(suite, ExportFormat.XRAY))
    header, first, second, third = rows
    assert header.count("Labels") == 2
    assert first[0] == second[0] == "TC-001"
    assert first[1] and not second[1]  # summary only on the first step row
    assert first[2].startswith("Preconditions:\nThe customer is logged in")
    assert first[9] == "" and second[9] == "The value is rejected."  # expected on last step
    assert first[10] == "AC-1"
    assert third[0] == "TC-002" and third[9] == "Accepted."


def test_excel_workbook_is_formatted(suite):
    workbook = load_workbook(io.BytesIO(export_suite(suite, "xlsx")))
    assert workbook.sheetnames == ["Test Cases", "Traceability", "Summary"]

    sheet = workbook["Test Cases"]
    header = [cell.value for cell in sheet[1]]
    assert header[:4] == ["ID", "Title", "Requirement", "Priority"]
    assert sheet["A1"].font.bold
    assert sheet["A1"].fill.fgColor.rgb.endswith("1F4E78")
    assert sheet.freeze_panes == "A2"
    assert sheet.column_dimensions["B"].width == 45
    assert sheet["B2"].value.startswith("Amount: just above")
    assert sheet["H2"].alignment.wrap_text
    assert sheet["J2"].value == "Not Run"

    validations = {dv.formula1: str(dv.sqref) for dv in sheet.data_validations.dataValidation}
    assert validations['"High,Medium,Low"'] == "D2:D1000"
    assert '"Not Run,Pass,Fail,Blocked"' in validations

    trace = workbook["Traceability"]
    assert [c.value for c in trace[2]] == [
        "AC-1",
        "Amount must be between 10 and 50,000 EGP.",
        "TC-001",
        "Yes",
    ]
    assert trace["D3"].value == "No"
    assert trace["A3"].fill.fgColor.rgb.endswith("F8CBAD")  # uncovered criterion highlighted

    summary = {row[0].value: row[1].value for row in workbook["Summary"].iter_rows()}
    assert summary["Test cases"] == 2
    assert summary["Criteria coverage %"] == 50.0


def test_markdown_contains_summary_traceability_and_details(suite):
    text = export_suite(suite, "md").decode()
    assert text.startswith("# Test cases: Money transfer | limits")
    assert "acceptance criteria coverage 50.0%" in text
    assert "> Example note" in text
    assert "| AC-2 | Accounts must differ. | - | **No** |" in text
    assert "### TC-001 - Amount: just above the maximum (50,000.01 EGP) is rejected" in text
    assert "1. Enter 50,000.01 EGP in 'Amount'" in text
    assert "Money transfer \\| limits" not in text.splitlines()[0]  # titles are not escaped


def test_gherkin_feature(suite):
    text = export_suite(suite, "feature").decode()
    assert text.startswith("Feature: Money transfer | limits")
    assert "  @TC-001 @AC-1 @high @boundary @boundary_value_analysis" in text
    assert "    Given the customer is logged in\n    And balance is 60,000 EGP" in text
    assert "    When I enter 50,000.01 EGP in 'Amount'\n    And I submit" in text
    assert "    Then the value is rejected" in text
    assert "@unlinked" in text


def test_json_round_trip(suite):
    data = json.loads(export_suite(suite, "json"))
    assert data["coverage_percent"] == 50.0
    assert TestSuite.model_validate(data).cases == suite.cases


@pytest.mark.parametrize(
    "fmt, name",
    [("xlsx", "money-transfer-limits.xlsx"), ("xray", "money-transfer-limits-xray.csv")],
)
def test_filenames(suite, fmt, name):
    assert filename_for(suite, fmt) == name


def test_unknown_format_is_rejected(suite):
    with pytest.raises(ValueError):
        export_suite(suite, "pdf")
