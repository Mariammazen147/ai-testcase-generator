"""The one core function every interface calls: story text in, TestSuite out."""

import logging

from tcgen.config import Settings
from tcgen.dedup import deduplicate
from tcgen.generators.base import Generator, InvalidModelOutput, ProviderError
from tcgen.generators.llm import LLMGenerator
from tcgen.generators.providers import OllamaClient, OpenAICompatibleClient
from tcgen.generators.rule_based import RuleBasedGenerator
from tcgen.models import DraftSuite, TestCase, TestSuite
from tcgen.parsing import parse_story

logger = logging.getLogger(__name__)

PROVIDERS = ("auto", "rule-based", "ollama", "openai")


def build_generator(provider: str, settings: Settings) -> Generator:
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider {provider!r}; choose one of {', '.join(PROVIDERS)}")
    if provider == "rule-based":
        return RuleBasedGenerator()
    if provider == "auto":
        provider = "openai" if settings.openai_base_url else "ollama"
    if provider == "openai":
        client = OpenAICompatibleClient(
            settings.openai_base_url,
            settings.openai_api_key,
            settings.openai_model,
            settings.timeout_seconds,
        )
    else:
        client = OllamaClient(
            settings.ollama_host,
            settings.ollama_model,
            settings.timeout_seconds,
            json_schema=DraftSuite.model_json_schema(),
        )
    return LLMGenerator(client)


def generate_suite(
    story_text: str, provider: str | None = None, settings: Settings | None = None
) -> TestSuite:
    settings = settings or Settings.from_env()
    story = parse_story(story_text)
    generator = build_generator(provider or settings.provider, settings)
    notes: list[str] = []

    try:
        drafts = generator.generate(story)
    except (ProviderError, InvalidModelOutput) as exc:
        # Same idea as FocusShift: the tool must still work when the model is down.
        logger.warning("%s failed (%s); falling back to rule-based", generator.name, exc)
        notes.append(
            f"{generator.name} failed ({exc.__class__.__name__}); "
            "used the rule-based generator instead."
        )
        generator = RuleBasedGenerator()
        drafts = generator.generate(story)

    unique, removed = deduplicate(drafts)
    if removed:
        notes.append(f"Removed {removed} near-duplicate case(s).")
    cases = [
        TestCase(id=f"TC-{number:03d}", **draft.model_dump())
        for number, draft in enumerate(unique, start=1)
    ]
    suite = TestSuite(
        title=story.title,
        story=story.text,
        criteria=story.criteria,
        cases=cases,
        provider=generator.name,
        notes=notes,
        duplicates_removed=removed,
    )
    if suite.unlinked_case_ids:
        suite.notes.append(
            "Cases not linked to a known acceptance criterion: "
            + ", ".join(suite.unlinked_case_ids)
        )
    return suite
