"""
Unified LLM client wrapper.

Supports:
  - OpenAI (default, via LLM_PROVIDER=openai)
  - Ollama / local Llama-3-8B (via LLM_PROVIDER=ollama)

Uses LangChain ChatModel when available to keep prompt + output handling consistent.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ..utils import config as cfg
from ..utils.logger import get_logger

log = get_logger(__name__)


class LLMService:
    def __init__(self, provider: Optional[str] = None, model: Optional[str] = None):
        self.provider = (provider or cfg.LLM_PROVIDER).lower()
        self.model = model or cfg.LLM_MODEL
        self._chat = self._build_chat()

    def _build_chat(self):
        if self.provider == "openai":
            try:
                from langchain_openai import ChatOpenAI

                return ChatOpenAI(
                    model=self.model,
                    api_key=cfg.OPENAI_API_KEY or None,
                    temperature=0.1,
                )
            except Exception as e:
                log.warning("OpenAI chat unavailable: %s", e)
                return None
        if self.provider == "ollama":
            try:
                from langchain_community.chat_models import ChatOllama

                return ChatOllama(
                    model=self.model or "llama3",
                    base_url=cfg.OLLAMA_BASE_URL,
                    temperature=0.1,
                )
            except Exception as e:
                log.warning("Ollama chat unavailable: %s", e)
                return None
        log.warning("Unknown LLM provider %s", self.provider)
        return None

    @property
    def available(self) -> bool:
        return self._chat is not None

    def chat_json(self, system_prompt: str, user_prompt: str, schema_hint: str = "") -> Dict[str, Any]:
        """
        Call the LLM and expect a JSON response. Gracefully degrades if LLM is not
        available (returns {"_fallback": True, ...}).
        """
        if not self.available:
            return {
                "_fallback": True,
                "executive_summary": "LLM unavailable; returning deterministic summary only.",
            }
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
        except ImportError:
            from langchain.schema import HumanMessage, SystemMessage

        msg = [
            SystemMessage(
                content=system_prompt + ("\n\nReturn ONLY JSON matching:\n" + schema_hint if schema_hint else "")
            ),
            HumanMessage(content=user_prompt),
        ]
        try:
            resp = self._chat.invoke(msg)
            text = resp.content if hasattr(resp, "content") else str(resp)
        except Exception as e:
            log.error("LLM call failed: %s", e)
            return {"_fallback": True, "error": str(e)}
        # find first JSON object
        try:
            start = text.index("{")
            end = text.rindex("}") + 1
            return json.loads(text[start:end])
        except Exception:
            return {"_fallback": True, "raw": text}


def get_default_llm() -> LLMService:
    return LLMService()
