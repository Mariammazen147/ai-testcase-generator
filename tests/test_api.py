import io

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from tcgen.api import create_app


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:  # runs startup/shutdown
        yield test_client


@pytest.fixture
def generated(client, story_text) -> dict:
    response = client.post("/api/generate", json={"story": story_text, "provider": "rule-based"})
    assert response.status_code == 200
    return response.json()


def test_health_and_options(client):
    assert client.get("/health").json()["status"] == "ok"
    options = client.get("/api/options").json()
    assert options["priorities"] == ["High", "Medium", "Low"]
    assert "boundary_value_analysis" in [t["value"] for t in options["techniques"]]
    assert "xlsx" in options["formats"]


def test_generate_returns_suite_with_coverage(generated):
    assert generated["provider"] == "rule-based"
    assert generated["cases"][0]["id"] == "TC-001"
    assert generated["coverage_percent"] == 100.0
    assert [row["criterion_id"] for row in generated["coverage"]] == ["AC-1", "AC-2"]


@respx.mock
def test_generate_falls_back_when_ollama_is_down(client, story_text):
    respx.post("http://ollama.test:11434/api/chat").mock(side_effect=httpx.ConnectError("down"))
    body = client.post("/api/generate", json={"story": story_text, "provider": "ollama"}).json()
    assert body["provider"] == "rule-based"
    assert "failed" in body["notes"][0]


@pytest.mark.parametrize(
    "payload",
    [{"story": "short"}, {"story": "A long enough story text", "provider": "gpt"}, {}],
)
def test_generate_validates_input(client, payload):
    assert client.post("/api/generate", json=payload).status_code == 422


def test_generate_rejects_story_without_content(client):
    response = client.post("/api/generate", json={"story": "\n\n\n          \n\n"})
    assert response.status_code == 422


def test_export_edited_suite_as_excel(client, generated):
    generated["cases"][0]["title"] = "Edited by a reviewer"
    response = client.post("/api/export/xlsx", json=generated)

    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="money-transfer.xlsx"'
    sheet = load_workbook(io.BytesIO(response.content))["Test Cases"]
    assert sheet["B2"].value == "Edited by a reviewer"


@pytest.mark.parametrize("fmt", ["csv", "md", "xray", "feature", "json"])
def test_export_all_text_formats(client, generated, fmt):
    response = client.post(f"/api/export/{fmt}", json=generated)
    assert response.status_code == 200
    assert "TC-001" in response.content.decode("utf-8-sig")


def test_export_rejects_invalid_edits_and_unknown_format(client, generated):
    generated["cases"][0]["steps"] = []  # a reviewer removed every step
    assert client.post("/api/export/csv", json=generated).status_code == 422
    assert client.post("/api/export/pdf", json=generated).status_code == 422


def test_save_history_get_export_delete(client, generated):
    suite_id = client.post("/api/suites", json=generated).json()["id"]

    history = client.get("/api/suites").json()
    assert history[0]["id"] == suite_id
    assert history[0]["case_count"] == len(generated["cases"])

    loaded = client.get(f"/api/suites/{suite_id}").json()
    assert loaded["cases"] == generated["cases"]

    exported = client.get(f"/api/suites/{suite_id}/export/md")
    assert exported.text.startswith("# Test cases: Money transfer")

    assert client.delete(f"/api/suites/{suite_id}").status_code == 204
    assert client.get(f"/api/suites/{suite_id}").status_code == 404
    assert client.delete(f"/api/suites/{suite_id}").status_code == 404
    assert client.get(f"/api/suites/{suite_id}/export/md").status_code == 404


def test_web_ui_is_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "AI Test Case Generator" in page.text
    assert client.get("/static/app.js").status_code == 200
