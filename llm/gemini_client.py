"""
Two implementations of LLM clients with strict Pydantic structured outputs:

  GeminiClient   — real calls via the google-genai SDK with response_schema=SocraticTurnOutput,
                   guaranteeing type-safe, validated JSON responses directly from Gemini 3.5 Flash-Lite / 2.5 Flash-Lite.

  StubDialogueLLM — a deterministic, hand-written responder used for offline testing.
"""
from __future__ import annotations

import os
import re
from abc import ABC, abstractmethod
from pydantic import BaseModel, Field


class SocraticTurnOutput(BaseModel):
    agent_message: str = Field(
        description="The Socratic question or targeted 2-4 sentence explanation and check question to the user."
    )
    confidence_delta: int = Field(
        default=0,
        description="Structured confidence delta: -1 (more confused / misconception revealed), 0 (opening turn / unchanged), +1 (gap closed / understood).",
    )
    concept_id: str = Field(
        default="",
        description="The concept_id slug being discussed.",
    )


class LLMClient(ABC):
    @abstractmethod
    def generate_socratic_turn(
        self,
        system_instruction: str,
        user_message: str,
        concept_id: str,
    ) -> SocraticTurnOutput:
        ...

    def generate(self, system_instruction: str, user_message: str) -> str:
        res = self.generate_socratic_turn(system_instruction, user_message, "unknown.concept")
        return f"{res.agent_message}\nCONFIDENCE_DELTA: {res.confidence_delta} CONCEPT_ID: {res.concept_id}"


class GeminiClient(LLMClient):
    def __init__(self, model: str | None = None):
        from google import genai

        use_vertex = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "false").lower() in ("true", "1", "yes")
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
        api_key = os.environ.get("GEMINI_API_KEY")

        if use_vertex or (project and not api_key):
            self._client = genai.Client(vertexai=True, project=project, location=location)
        elif api_key:
            self._client = genai.Client(api_key=api_key)
        elif project:
            self._client = genai.Client(vertexai=True, project=project, location=location)
        else:
            raise RuntimeError(
                "Neither GEMINI_API_KEY nor GOOGLE_CLOUD_PROJECT is set. "
                "Set GEMINI_API_KEY or GOOGLE_CLOUD_PROJECT in .env, or use UNDERSTUDY_LLM=stub for offline dev."
            )
        self._model = model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

    def generate_socratic_turn(
        self,
        system_instruction: str,
        user_message: str,
        concept_id: str,
    ) -> SocraticTurnOutput:
        config = {
            "system_instruction": system_instruction,
            "response_mime_type": "application/json",
            "response_schema": SocraticTurnOutput,
        }
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=user_message,
                config=config,
            )
            return self._parse_response(response, concept_id)
        except Exception as e:
            if "NOT_FOUND" in str(e) or "not found" in str(e).lower():
                fallback_model = "gemini-2.5-flash-lite" if "lite" in self._model.lower() else "gemini-2.5-flash"
                if fallback_model != self._model:
                    response = self._client.models.generate_content(
                        model=fallback_model,
                        contents=user_message,
                        config=config,
                    )
                    return self._parse_response(response, concept_id)
            raise

    def _parse_response(self, response, default_concept_id: str) -> SocraticTurnOutput:
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, SocraticTurnOutput):
            if not parsed.concept_id:
                parsed.concept_id = default_concept_id
            return parsed
        if isinstance(parsed, dict):
            if not parsed.get("concept_id"):
                parsed["concept_id"] = default_concept_id
            return SocraticTurnOutput(**parsed)
        if hasattr(response, "text") and response.text:
            try:
                res = SocraticTurnOutput.model_validate_json(response.text)
                if not res.concept_id:
                    res.concept_id = default_concept_id
                return res
            except Exception:
                pass
        return SocraticTurnOutput(
            agent_message=getattr(response, "text", "") or "Let's review this concept together.",
            confidence_delta=0,
            concept_id=default_concept_id,
        )


class StubDialogueLLM(LLMClient):
    def __init__(self):
        self._turn_count: dict[str, int] = {}

    def generate_socratic_turn(
        self,
        system_instruction: str,
        user_message: str,
        concept_id: str,
    ) -> SocraticTurnOutput:
        context_match = re.search(r"CONTEXT:\s*(.*?)(?:\n\nUSER|$)", system_instruction, re.S)
        context = (context_match.group(1).strip() if context_match else "")[:280]

        turn_no = self._turn_count.get(concept_id, 0)
        self._turn_count[concept_id] = turn_no + 1

        if turn_no == 0 or user_message.startswith("(This is the opening"):
            return SocraticTurnOutput(
                agent_message=(
                    f"Before I explain it — walk me through what you think happens for "
                    f"'{concept_id.split('.')[-1].replace('-', ' ')}'. What's your mental model?"
                ),
                confidence_delta=0,
                concept_id=concept_id,
            )

        return SocraticTurnOutput(
            agent_message=(
                f"Close, but here's the piece that's missing, straight from the docs: "
                f"{context[:200]}...\n"
                f"Does that match what you expected, or does it change your picture?"
            ),
            confidence_delta=1,
            concept_id=concept_id,
        )


def get_llm_client() -> LLMClient:
    backend = os.environ.get("UNDERSTUDY_LLM", "stub").lower()
    if backend == "gemini":
        return GeminiClient()
    return StubDialogueLLM()


CONFIDENCE_DELTA_RE = re.compile(
    r"(?:CONFIDENCE_DELTA|confidence_delta|CONFIDENCE|confidence)[\s*:]+([+-]?\d+)(?:[\s\S]*?(?:CONCEPT_ID|concept_id)[\s*:]+([a-zA-Z0-9_.-]+))?",
    re.IGNORECASE,
)


def parse_confidence_delta(text: str) -> tuple[int, str] | None:
    m = CONFIDENCE_DELTA_RE.search(text)
    if not m:
        return None
    delta_str = m.group(1).lstrip("+")
    try:
        delta = int(delta_str)
    except ValueError:
        delta = 0
    concept_id = m.group(2) or ""
    return delta, concept_id
