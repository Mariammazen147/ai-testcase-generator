"""LLM-backed generator: prompt templates -> model -> JSON -> Pydantic validation (+ one repair)."""

import logging
import re
from importlib import resources
from string import Template

from pydantic import ValidationError

from tcgen.generators.base import InvalidModelOutput
from tcgen.generators.providers import LLMClient, Message
from tcgen.models import CaseType, DraftSuite, Priority, Technique, TestCaseDraft
from tcgen.parsing import Story

logger = logging.getLogger(__name__)


def load_prompt(name: str) -> Template:
    # string.Template uses $name placeholders, so the JSON example's braces need no escaping.
    text = resources.files("tcgen.prompts").joinpath(f"{name}.md").read_text(encoding="utf-8")
    return Template(text)


def _choices(enum: type) -> str:
    return ", ".join(f'"{member.value}"' for member in enum)


def build_messages(story: Story) -> list[Message]:
    criteria = "\n".join(f"- {c.id}: {c.text}" for c in story.criteria) or "- (none found)"
    user = load_prompt("generate").substitute(
        title=story.title,
        story=story.text,
        criteria=criteria,
        priorities=_choices(Priority),
        types=_choices(CaseType),
        techniques=_choices(Technique),
    )
    return [
        {"role": "system", "content": load_prompt("system").template.strip()},
        {"role": "user", "content": user},
    ]


def _extract_json(raw: str) -> str:
    """Models sometimes wrap JSON in ```json fences or add a sentence around it."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", raw, re.S)
    if fenced:
        raw = fenced.group(1)
    start, end = raw.find("{"), raw.rfind("}")
    return raw[start : end + 1] if start != -1 and end > start else raw


def parse_model_output(raw: str) -> list[TestCaseDraft]:
    """Validate the model's text against the schema.

    Raises InvalidModelOutput with short, readable errors that are sent back in the repair prompt.
    """
    try:
        return DraftSuite.model_validate_json(_extract_json(raw)).cases
    except ValidationError as exc:
        problems = [
            f"- {'.'.join(str(p) for p in error['loc']) or 'root'}: {error['msg']}"
            for error in exc.errors()[:15]
        ]
        raise InvalidModelOutput("\n".join(problems)) from exc


class LLMGenerator:
    def __init__(self, client: LLMClient) -> None:
        self.client = client
        self.name = client.name

    def generate(self, story: Story) -> list[TestCaseDraft]:
        messages = build_messages(story)
        raw = self.client.complete(messages)
        try:
            return parse_model_output(raw)
        except InvalidModelOutput as first_error:
            logger.warning("Invalid model output, asking for one repair:\n%s", first_error)
            repair = load_prompt("repair").substitute(errors=str(first_error))
            messages += [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": repair},
            ]
        # Second and last attempt: if this is still invalid, the caller falls back.
        return parse_model_output(self.client.complete(messages))
