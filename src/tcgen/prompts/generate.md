Design test cases for the user story below.

Story title: $title

$story

Acceptance criteria (use exactly these IDs in "requirement_ref"):
$criteria

Rules:
- Cover every acceptance criterion with at least one case; add negative cases wherever input can be wrong.
- Apply ISTQB test design techniques where they fit:
  - equivalence partitioning: one case per valid and invalid partition;
  - boundary value analysis: test min-1, min, max and max+1, using the field's precision as the step (e.g. 9.99 / 10.00 for money);
  - decision table: one rule per meaningful combination of conditions;
  - state transition: valid and invalid transitions between states;
  - error guessing: common mistakes (empty input, double submit, injection, expired session).
- Steps are short imperative actions with concrete test data.
- The expected result is specific and observable.
- Do not repeat the same test with different wording.

Allowed values:
- "priority": $priorities
- "type": $types
- "technique": $techniques

Return ONLY a JSON object of this shape:
{
  "cases": [
    {
      "title": "Amount: just above the maximum (50,000.01 EGP) is rejected",
      "preconditions": ["User is logged in", "Source account balance is 60,000 EGP"],
      "steps": ["Open the transfer form", "Enter 50,000.01 in Amount", "Click Confirm"],
      "expected_result": "The transfer is rejected with a message showing the 50,000 EGP limit",
      "priority": "High",
      "type": "boundary",
      "technique": "boundary_value_analysis",
      "requirement_ref": "AC-2"
    }
  ]
}
