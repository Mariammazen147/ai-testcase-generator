import io

import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

from tcgen.cli import app

runner = CliRunner()


@pytest.fixture(autouse=True)
def offline_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TCGEN_PROVIDER", "rule-based")
    monkeypatch.setenv("TCGEN_DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")


@pytest.fixture
def story_file(tmp_path, story_text):
    path = tmp_path / "transfer.md"
    path.write_text(story_text)
    return path


def test_generate_xlsx_and_markdown(story_file, tmp_path):
    out = tmp_path / "out"
    result = runner.invoke(
        app, ["generate", str(story_file), "-f", "xlsx", "-f", "md", "-o", str(out)]
    )

    assert result.exit_code == 0, result.output
    assert "criteria coverage 100.0%" in result.output
    workbook = load_workbook(io.BytesIO((out / "transfer.xlsx").read_bytes()))
    assert workbook["Test Cases"]["A2"].value == "TC-001"
    assert (out / "transfer.md").read_text().startswith("# Test cases: Money transfer")


def test_generate_save_then_history(story_file, tmp_path):
    result = runner.invoke(
        app, ["generate", str(story_file), "-f", "feature", "-o", str(tmp_path), "--save"]
    )
    assert result.exit_code == 0, result.output
    assert "Saved as suite #1" in result.output

    listing = runner.invoke(app, ["history"])
    assert "#1" in listing.output and "Money transfer" in listing.output


def test_history_when_empty():
    assert "No saved suites yet." in runner.invoke(app, ["history"]).output


def test_bad_inputs(story_file, tmp_path):
    assert runner.invoke(app, ["generate", str(tmp_path / "missing.md")]).exit_code == 2
    assert runner.invoke(app, ["generate", str(story_file), "-f", "pdf"]).exit_code == 2
    result = runner.invoke(app, ["generate", str(story_file), "-p", "gpt"])
    assert result.exit_code == 2

    empty = tmp_path / "empty.md"
    empty.write_text("   ")
    result = runner.invoke(app, ["generate", str(empty), "-o", str(tmp_path)])
    assert result.exit_code == 1


def test_serve_starts_uvicorn(monkeypatch):
    calls = {}
    monkeypatch.setattr("uvicorn.run", lambda target, **kwargs: calls.update(kwargs, target=target))
    result = runner.invoke(app, ["serve", "--port", "9000"])
    assert result.exit_code == 0
    assert calls == {
        "target": "tcgen.api:create_app",
        "factory": True,
        "host": "127.0.0.1",
        "port": 9000,
        "reload": False,
    }
