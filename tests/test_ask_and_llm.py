from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from helpers import build_sample_repo

from chera.core.ask import ask
from chera.core.store import scan
from chera.llm import LLM


class TestAsk(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = build_sample_repo(Path(cls.tmp.name) / "repo")
        cls.twin = scan(cls.repo)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_finds_grounded_answer_with_evidence(self) -> None:
        result = ask(self.twin, "why did we use redis?")
        self.assertTrue(result["found"])
        self.assertIn("redis", result["answer"].lower())
        best = result["results"][0]
        self.assertTrue(best["evidence"]["commits"])
        self.assertEqual(best["status_now"], "dead")  # redis was later removed

    def test_refuses_when_no_evidence(self) -> None:
        result = ask(self.twin, "why quantum blockchain kubernetes llama?")
        self.assertFalse(result["found"])
        self.assertIn("couldn't find enough evidence", result["answer"])
        self.assertEqual(result["results"], [])


class TestLLM(unittest.TestCase):
    def test_narrate_episode_uses_transport_and_grounded_prompt(self) -> None:
        captured = {}

        def transport(url: str, payload: dict, headers: dict) -> dict:
            captured["url"] = url
            captured["payload"] = payload
            captured["headers"] = headers
            return {"choices": [{"message": {"content": "Grounded summary."}}]}

        llm = LLM(base_url="http://localhost:11434/v1", model="llama3", api_key="k", transport=transport)
        episode = {
            "title": "Add redis caching layer",
            "start": "2026-01-12T09:00:00+00:00",
            "end": "2026-01-12T09:00:00+00:00",
            "files": ["cache.py"],
            "why": {"quotes": [{"source": "commit:abc", "text": "API latency was 900ms"}]},
        }
        text = llm.narrate_episode(episode, ["feat: add redis caching layer"])
        self.assertEqual(text, "Grounded summary.")
        self.assertEqual(captured["url"], "http://localhost:11434/v1/chat/completions")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer k")
        user_prompt = captured["payload"]["messages"][1]["content"]
        self.assertIn("API latency was 900ms", user_prompt)
        self.assertIn("cache.py", user_prompt)

    def test_from_env_disabled_by_default(self) -> None:
        import os

        for key in ("CHERA_LLM_BASE_URL", "CHERA_API_KEY", "OPENAI_API_KEY", "CHERA_LLM_MODEL"):
            os.environ.pop(key, None)
        self.assertIsNone(LLM.from_env())


if __name__ == "__main__":
    unittest.main()
