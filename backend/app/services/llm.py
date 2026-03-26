import json
import time
from typing import Any

import httpx
from litellm import completion, embedding

from ..config import Settings, get_settings
from ..schemas import DMStructuredOutput


class LLMService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def create_embedding(self, text: str) -> list[float]:
        response = embedding(
            model=self.settings.embedding_model,
            input=[text],
            api_base=self.settings.ollama_base_url,
        )
        data = response.data if hasattr(response, "data") else response["data"]
        item = data[0]
        return item["embedding"] if isinstance(item, dict) else item.embedding

    def ollama_status(self) -> dict[str, Any]:
        endpoint = f"{self.settings.ollama_base_url.rstrip('/')}/api/tags"
        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.get(endpoint)
                response.raise_for_status()
            payload = response.json()
            models = [item.get("name", "") for item in payload.get("models", []) if item.get("name")]
            return {
                "provider": "ollama",
                "reachable": True,
                "base_url": self.settings.ollama_base_url,
                "available_models": models,
                "detail": None,
            }
        except Exception as exc:
            return {
                "provider": "ollama",
                "reachable": False,
                "base_url": self.settings.ollama_base_url,
                "available_models": [],
                "detail": str(exc),
            }

    def generate_dm_turn(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        reasoning_model: str | None = None,
        narration_model: str | None = None,
    ) -> tuple[DMStructuredOutput, int, dict[str, Any], list[str]]:
        reasoning_model_name = reasoning_model or self.settings.reasoning_model
        narration_model_name = narration_model or self.settings.narration_model
        reasoning_messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        reasoning_text, reasoning_latency, reasoning_payload = self._complete_json(
            model=reasoning_model_name,
            messages=reasoning_messages,
            temperature=0.3,
        )
        structured = DMStructuredOutput.model_validate(self._extract_json_payload(reasoning_text))
        narration_latency = 0
        narration_payload: dict[str, Any] | None = None
        if narration_model_name and narration_model_name != reasoning_model_name:
            structured.narration, narration_latency, narration_payload = self._narrate(
                narration_model=narration_model_name,
                player_prompt=user_prompt,
                draft_narration=structured.narration,
                reasoning_summary=structured.reasoning_summary,
            )
        payload = {
            "reasoning": reasoning_payload,
            "narration": narration_payload,
        }
        models_used = [reasoning_model_name]
        if narration_model_name and narration_model_name != reasoning_model_name:
            models_used.append(narration_model_name)
        return structured, reasoning_latency + narration_latency, payload, models_used

    def _narrate(
        self,
        *,
        narration_model: str,
        player_prompt: str,
        draft_narration: str,
        reasoning_summary: str,
    ) -> tuple[str, int, dict[str, Any]]:
        messages = [
            {
                "role": "system",
                "content": "You are a Dungeon Master narrator. Rewrite the draft into immersive but concise narration. Preserve facts exactly. Do not add markdown or JSON.",
            },
            {
                "role": "user",
                "content": f"Reasoning summary:\n{reasoning_summary}\n\nDraft narration:\n{draft_narration}\n\nOriginal turn context:\n{player_prompt}",
            },
        ]
        narration_text, latency_ms, payload = self._complete_text(
            model=narration_model,
            messages=messages,
            temperature=0.6,
        )
        return narration_text.strip(), latency_ms, payload

    def _complete_json(self, *, model: str, messages: list[dict[str, str]], temperature: float) -> tuple[str, int, dict[str, Any]]:
        started = time.perf_counter()
        response = completion(
            model=model,
            messages=messages,
            temperature=temperature,
            api_base=self.settings.ollama_base_url,
            format="json",
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        content = self._message_content(response)
        payload = response.model_dump() if hasattr(response, "model_dump") else dict(response)
        return content, latency_ms, payload

    def _complete_text(self, *, model: str, messages: list[dict[str, str]], temperature: float) -> tuple[str, int, dict[str, Any]]:
        started = time.perf_counter()
        response = completion(
            model=model,
            messages=messages,
            temperature=temperature,
            api_base=self.settings.ollama_base_url,
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        content = self._message_content(response)
        payload = response.model_dump() if hasattr(response, "model_dump") else dict(response)
        return content, latency_ms, payload

    @staticmethod
    def _message_content(response: Any) -> str:
        choice = response.choices[0]
        message = choice.message
        content = message.content
        if isinstance(content, list):
            return "\n".join(item.get("text", "") if isinstance(item, dict) else str(item) for item in content)
        return content or ""

    @staticmethod
    def _extract_json_payload(raw_text: str) -> dict[str, Any]:
        cleaned = raw_text.strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise ValueError("Model did not return a JSON object.") from None
            return json.loads(cleaned[start : end + 1])
