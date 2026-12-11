"""LLM path: providers are mocked with respx / fakes. No real model is called."""

import json
from dataclasses import replace

import httpx
import pytest
import respx

from tcgen.dedup import deduplicate
from tcgen.generators.base import InvalidModelOutput, ProviderError
from tcgen.generators.llm import LLMGenerator, build_messages, parse_model_output
from tcgen.generators.providers import OllamaClient, OpenAICompatibleClient
from tcgen.models import Technique, TestCaseDraft
from tcgen.parsing import parse_story
from tcgen.service import build_generator, generate_suite

from .conftest import model_reply, valid_case

OLLAMA_CHAT = "http://ollama.test:11434/api/chat"


class FakeClient:
    """Returns queued replies and records every conversation it was sent."""

    name = "fake:model"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    def complete(self, messages):
        self.calls.append([dict(m) for m in messages])
        return self.replies.pop(0)


# --- schema validation --------------------------------------------------------------


def test_valid_output_is_parsed():
    cases = parse_model_output(model_reply(valid_case()))
    assert cases[0].technique is Technique.BOUNDARY_VALUE_ANALYSIS


def test_json_inside_code_fence_and_chatter_is_accepted():
    raw = "Sure! Here are your cases:\n```json\n" + model_reply(valid_case()) + "\n```\nBye"
    assert len(parse_model_output(raw)) == 1


@pytest.mark.parametrize(
    "raw, expected_error",
    [
        ("this is not json", "json"),
        (json.dumps({"tests": []}), "cases"),
        (model_reply(valid_case(priority="urgent")), "cases.0.priority"),
        (model_reply(valid_case(steps=[])), "cases.0.steps"),
    ],
)
def test_invalid_output_gives_readable_errors(raw, expected_error):
    with pytest.raises(InvalidModelOutput) as info:
        parse_model_output(raw)
    assert expected_error in str(info.value).lower()


# --- prompt + repair retry ------------------------------------------------------------


def test_prompt_contains_story_criteria_and_allowed_values(story_text):
    system, user = build_messages(parse_story(story_text))
    assert system["role"] == "system" and "JSON" in system["content"]
    assert "AC-1: The amount is required" in user["content"]
    assert '"boundary_value_analysis"' in user["content"]
    assert "$" not in user["content"]  # every placeholder was substituted


def test_repair_retry_succeeds_on_second_answer(story_text):
    client = FakeClient("not json at all", model_reply(valid_case()))
    cases = LLMGenerator(client).generate(parse_story(story_text))

    assert len(cases) == 1
    assert len(client.calls) == 2
    repair_conversation = client.calls[1]
    assert repair_conversation[-2] == {"role": "assistant", "content": "not json at all"}
    assert "failed validation" in repair_conversation[-1]["content"]


def test_only_one_repair_retry(story_text):
    client = FakeClient("bad", "still bad", model_reply(valid_case()))
    with pytest.raises(InvalidModelOutput):
        LLMGenerator(client).generate(parse_story(story_text))
    assert len(client.calls) == 2


# --- providers over HTTP (respx) ------------------------------------------------------------


@respx.mock
def test_ollama_uses_native_chat_api_with_json_format():
    route = respx.post(OLLAMA_CHAT).mock(
        return_value=httpx.Response(200, json={"message": {"content": model_reply(valid_case())}})
    )
    client = OllamaClient(
        "http://ollama.test:11434/", "llama3.1:8b", json_schema={"type": "object"}
    )

    reply = client.complete([{"role": "user", "content": "hi"}])

    body = json.loads(route.calls.last.request.content)
    assert body["model"] == "llama3.1:8b"
    assert body["stream"] is False
    assert body["format"] == {"type": "object"}
    assert json.loads(reply)["cases"][0]["title"] == "Amount above maximum is rejected"


@respx.mock
def test_ollama_errors_become_provider_errors():
    respx.post(OLLAMA_CHAT).mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(ProviderError):
        OllamaClient("http://ollama.test:11434", "m").complete([])

    respx.post(OLLAMA_CHAT).mock(return_value=httpx.Response(200, json={"oops": 1}))
    with pytest.raises(ProviderError, match="Unexpected Ollama response"):
        OllamaClient("http://ollama.test:11434", "m").complete([])


@respx.mock
def test_openai_compatible_client_sends_key_and_json_mode():
    route = respx.post("https://llm.example.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200, json={"choices": [{"message": {"content": model_reply(valid_case())}}]}
        )
    )
    client = OpenAICompatibleClient("https://llm.example.com/v1/", "secret", "gpt-4o-mini")

    reply = client.complete([{"role": "user", "content": "hi"}])

    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer secret"
    assert json.loads(request.content)["response_format"] == {"type": "json_object"}
    assert "cases" in reply


@respx.mock
def test_openai_compatible_client_errors():
    respx.post("https://llm.example.com/v1/chat/completions").mock(
        return_value=httpx.Response(401, json={"error": "bad key"})
    )
    with pytest.raises(ProviderError):
        OpenAICompatibleClient("https://llm.example.com/v1", None, "m").complete([])
    with pytest.raises(ProviderError, match="OPENAI_BASE_URL"):
        OpenAICompatibleClient(None, None, "m").complete([])

    respx.post("https://llm.example.com/v1/chat/completions").mock(
        return_value=httpx.Response(200, json={"choices": []})
    )
    with pytest.raises(ProviderError, match="Unexpected response"):
        OpenAICompatibleClient("https://llm.example.com/v1", None, "m").complete([])


# --- service: provider selection, fallback, dedup, IDs ---------------------------------------


def test_build_generator_selects_provider(settings):
    assert build_generator("rule-based", settings).name == "rule-based"
    assert build_generator("auto", settings).name == "ollama:llama3.1:8b"
    with_openai = replace(settings, openai_base_url="https://llm.example.com/v1")
    assert build_generator("auto", with_openai).name == "openai:gpt-4o-mini"
    with pytest.raises(ValueError, match="Unknown provider"):
        build_generator("gpt5", settings)


@respx.mock
def test_ollama_success_end_to_end(settings, story_text):
    duplicate = valid_case(title="Amount above the maximum is rejected")  # same test, reworded
    other = valid_case(
        title="Insufficient balance is rejected",
        steps=["Set balance to 5", "Transfer 100"],
        type="negative",
        technique="Equivalence Partitioning",
        requirement_ref="AC-2",
    )
    respx.post(OLLAMA_CHAT).mock(
        return_value=httpx.Response(
            200, json={"message": {"content": model_reply(valid_case(), duplicate, other)}}
        )
    )

    suite = generate_suite(story_text, provider="ollama", settings=settings)

    assert suite.provider == "ollama:llama3.1:8b"
    assert [c.id for c in suite.cases] == ["TC-001", "TC-002"]
    assert suite.duplicates_removed == 1
    assert suite.coverage_percent == 100.0
    assert "Removed 1 near-duplicate case(s)." in suite.notes


@respx.mock
def test_unreachable_model_falls_back_to_rule_based(settings, story_text):
    respx.post(OLLAMA_CHAT).mock(side_effect=httpx.ConnectError("connection refused"))

    suite = generate_suite(story_text, provider="auto", settings=settings)

    assert suite.provider == "rule-based"
    assert suite.cases and suite.coverage_percent == 100.0
    assert "ollama:llama3.1:8b failed (ProviderError)" in suite.notes[0]


@respx.mock
def test_invalid_json_twice_falls_back_to_rule_based(settings, story_text):
    route = respx.post(OLLAMA_CHAT).mock(
        return_value=httpx.Response(200, json={"message": {"content": "{not valid"}})
    )

    suite = generate_suite(story_text, provider="ollama", settings=settings)

    assert route.call_count == 2  # first answer + one repair retry
    assert suite.provider == "rule-based"
    assert "InvalidModelOutput" in suite.notes[0]


def test_unlinked_cases_are_reported(settings, story_text, monkeypatch):
    fake = FakeClient(model_reply(valid_case(requirement_ref="AC-99")))
    monkeypatch.setattr("tcgen.service.build_generator", lambda *_: LLMGenerator(fake))
    suite = generate_suite(story_text, settings=settings)
    assert suite.unlinked_case_ids == ["TC-001"]
    assert any("not linked" in note for note in suite.notes)


def test_dedup_keeps_cases_with_different_test_data():
    base = TestCaseDraft(**valid_case())
    reworded = base.model_copy(update={"title": "Amount above the maximum gets rejected"})
    other_value = base.model_copy(
        update={"steps": ["Open the transfer form", "Enter 9.99", "Confirm"]}
    )
    kept, removed = deduplicate([base, reworded, other_value])
    assert kept == [base, other_value]
    assert removed == 1
