from __future__ import annotations

import json
from typing import Type
from openai import OpenAI
from pydantic import BaseModel, ValidationError

from bv.core.config import load_settings
from bv.core.errors import ExtractionError


class LLMClient:
    """OpenAI-compatible client wrapper for Ollama / vLLM / free LLM proxy with JSON extraction and retries."""

    def __init__(self, base_url: str | None = None, model: str | None = None, temperature: float = 0.0, max_retries: int = 2, api_key: str | None = None):
        settings = load_settings().get("llm", {})
        self.base_url = base_url or settings.get("base_url", "http://localhost:11434/v1")
        self.model = model or settings.get("model", "qwen2.5vl:7b")
        self.temperature = temperature if temperature is not None else settings.get("temperature", 0.0)
        self.max_retries = max_retries if max_retries is not None else settings.get("max_retries", 2)
        self.api_key = api_key or settings.get("api_key", "ollama")

        # OpenAI client in version 1.x / 3.x compatibility
        self.client = OpenAI(base_url=self.base_url, api_key=self.api_key)

    def complete_json(self, prompt: str, schema: Type[BaseModel], image_path: str | None = None) -> BaseModel:
        """Call LLM requesting JSON output matching Pydantic schema, with retries."""
        json_schema = schema.model_json_schema()
        system_prompt = (
            "You are a precise data extraction assistant. "
            "You must output valid JSON matching the provided JSON schema. "
            "Never guess values. If a value is not present, use null."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ]

        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=self.temperature,
                    response_format={"type": "json_object"}
                )
                content = response.choices[0].message.content
                if not content:
                    raise ValueError("Empty response from LLM")

                data = json.loads(content)
                return schema(**data)
            except (ValidationError, json.JSONDecodeError, Exception) as e:
                last_error = e
                if attempt < self.max_retries:
                    # Append error hint for retry
                    messages.append({"role": "assistant", "content": str(content) if 'content' in locals() else ""})
                    messages.append({"role": "user", "content": f"Previous attempt failed with error: {e}. Please fix the JSON output to match the schema exactly."})

        raise ExtractionError(f"Failed to extract valid structured output after {self.max_retries + 1} attempts. Last error: {last_error}")
