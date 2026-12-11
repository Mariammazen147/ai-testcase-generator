import json
from pathlib import Path

import pytest

from tcgen.config import Settings

EXAMPLES = Path(__file__).parent.parent / "examples"

STORY = """\
# Money transfer

As a customer I want to transfer money.

## Acceptance Criteria
1. The amount is required and must be between 10 and 50,000 EGP.
2. Given the balance is lower than the amount, when the customer confirms,
   then the transfer is rejected.
"""


def valid_case(**overrides) -> dict:
    case = {
        "title": "Amount above maximum is rejected",
        "preconditions": ["User is logged in"],
        "steps": ["Open the transfer form", "Enter 50,000.01", "Confirm"],
        "expected_result": "The transfer is rejected",
        "priority": "High",
        "type": "boundary",
        "technique": "boundary_value_analysis",
        "requirement_ref": "AC-1",
    }
    return case | overrides


def model_reply(*cases: dict) -> str:
    return json.dumps({"cases": list(cases)})


@pytest.fixture
def story_text() -> str:
    return STORY


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Offline settings: Ollama on a fake host (mocked with respx), temp SQLite file."""
    return Settings(
        provider="rule-based",
        ollama_host="http://ollama.test:11434",
        ollama_model="llama3.1:8b",
        openai_base_url=None,
        timeout_seconds=5,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
    )
