"""Optional BYOK narration through any OpenAI-compatible chat API.

chera works fully offline with heuristic narration. When the user exports
``CHERA_LLM_BASE_URL`` (e.g. ``http://localhost:11434/v1`` for Ollama, or
``https://api.openai.com/v1``) plus ``CHERA_LLM_MODEL`` and optionally
``CHERA_API_KEY``, scans can rewrite episode narration with an LLM.
Narration is grounded: the model only sees stored evidence, and failures
never break a scan.
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable

Transport = Callable[[str, dict, dict], dict]

_SYSTEM_PROMPT = (
    "You summarize software project episodes. Use ONLY the evidence provided. "
    "Never invent reasons. If the evidence contains no motivation, say that no "
    "reason was recorded. Answer in 2-3 plain sentences."
)


def _default_transport(url: str, payload: dict, headers: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


class LLM:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        transport: Transport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.transport = transport or _default_transport

    @classmethod
    def from_env(cls) -> "LLM | None":
        base_url = os.environ.get("CHERA_LLM_BASE_URL")
        api_key = os.environ.get("CHERA_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not base_url and api_key and os.environ.get("CHERA_LLM_MODEL"):
            base_url = "https://api.openai.com/v1"
        if not base_url:
            return None
        model = os.environ.get("CHERA_LLM_MODEL", "gpt-4o-mini")
        return cls(base_url=base_url, model=model, api_key=api_key)

    def chat(self, messages: list[dict], temperature: float = 0.2) -> str:
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {"model": self.model, "messages": messages, "temperature": temperature}
        data = self.transport(f"{self.base_url}/chat/completions", payload, headers)
        choices = data.get("choices") or []
        if not choices:
            return ""
        return (choices[0].get("message", {}).get("content") or "").strip()

    def narrate_episode(self, episode: dict, commit_subjects: list[str]) -> str:
        why = episode.get("why", {})
        evidence_lines = [f"- commit: {subject}" for subject in commit_subjects[:12]]
        evidence_lines += [
            f"- quote ({quote.get('source', '?')}): {quote.get('text', '')}"
            for quote in why.get("quotes", [])[:6]
        ]
        user = (
            f"Episode: {episode.get('title', '')}\n"
            f"Dates: {episode.get('start', '')} .. {episode.get('end', '')}\n"
            f"Files touched: {', '.join(episode.get('files', [])[:20])}\n"
            "Evidence:\n" + ("\n".join(evidence_lines) or "- (none)")
        )
        return self.chat(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user},
            ]
        )
