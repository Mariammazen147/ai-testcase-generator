"""HTTP clients for LLM back-ends. They only move text; prompting and validation live in llm.py."""

from abc import ABC, abstractmethod
from typing import Any

import httpx

from tcgen.generators.base import ProviderError

Message = dict[str, str]


class LLMClient(ABC):
    name: str

    @abstractmethod
    def complete(self, messages: list[Message]) -> str:
        """Send a chat conversation and return the assistant's raw text."""

    def _post(
        self, url: str, payload: dict[str, Any], headers: dict[str, str] | None, timeout: float
    ) -> dict[str, Any]:
        try:
            response = httpx.post(url, json=payload, headers=headers, timeout=timeout)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:  # ValueError: body is not JSON
            raise ProviderError(f"{self.name} request failed: {exc}") from exc


class OllamaClient(LLMClient):
    """Ollama's native /api/chat endpoint with structured (JSON) output."""

    def __init__(
        self,
        host: str,
        model: str,
        timeout: float = 60.0,
        json_schema: dict[str, Any] | None = None,
    ) -> None:
        self.url = host.rstrip("/") + "/api/chat"
        self.model = model
        self.timeout = timeout
        # Ollama >= 0.5 accepts a JSON schema in "format"; "json" is plain JSON mode.
        self.format: dict[str, Any] | str = json_schema or "json"
        self.name = f"ollama:{model}"

    def complete(self, messages: list[Message]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "format": self.format,
            "stream": False,
            "options": {"temperature": 0.2},
        }
        data = self._post(self.url, payload, None, self.timeout)
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise ProviderError(f"Unexpected Ollama response: {data!r:.200}") from exc


class OpenAICompatibleClient(LLMClient):
    """Any server that implements POST {base_url}/chat/completions (OpenAI, vLLM, LM Studio...)."""

    def __init__(
        self, base_url: str | None, api_key: str | None, model: str, timeout: float = 60.0
    ) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.name = f"openai:{model}"

    def complete(self, messages: list[Message]) -> str:
        if not self.base_url:
            raise ProviderError("OPENAI_BASE_URL is not set")
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        url = self.base_url.rstrip("/") + "/chat/completions"
        data = self._post(url, payload, headers, self.timeout)
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Unexpected response: {data!r:.200}") from exc
