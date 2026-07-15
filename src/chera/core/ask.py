"""Grounded question answering over the twin.

The contract: every answer points at evidence, and when there is not enough
evidence the tool says so instead of inventing an answer.
"""

from __future__ import annotations

import re

NO_ANSWER = (
    "I couldn't find enough evidence in this project's history to answer that. "
    "Try different keywords, or accept that this 'why' was never recorded \u2014 "
    "that absence is itself information."
)

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "do", "does", "did", "why",
    "what", "how", "when", "who", "which", "of", "in", "on", "to", "for",
    "and", "or", "we", "i", "you", "it", "this", "that", "use", "used", "using",
    "چرا", "چی", "چیه", "است", "رو", "را", "که", "و", "یا", "برای", "از", "به", "در", "با",
}


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[\w\u0600-\u06FF][\w\u0600-\u06FF.-]*", text.lower())
    return [word for word in words if word not in _STOPWORDS and len(word) > 1]


def _score(tokens: list[str], fields: dict[str, tuple[str, int]]) -> tuple[int, list[str]]:
    score = 0
    hits: list[str] = []
    for token in tokens:
        for name, (text, weight) in fields.items():
            if token in text:
                score += weight
                hits.append(f"{token}@{name}")
    return score, hits


def ask(twin: dict, question: str, limit: int = 3) -> dict:
    tokens = _tokens(question)
    sessions_by_id = {session["id"]: session for session in twin.get("sessions", [])}
    scored = []
    for decision in twin.get("decisions", []):
        quotes = " ".join(quote.get("text", "") for quote in decision.get("why", {}).get("quotes", []))
        subjects = " ".join(
            commit.get("subject", "") for commit in decision.get("evidence", {}).get("commits", [])
        )
        prompts = " ".join(
            sessions_by_id.get(session_id, {}).get("first_prompt", "")
            for session_id in decision.get("evidence", {}).get("sessions", [])
        )
        fields = {
            "title": (decision.get("title", "").lower(), 3),
            "quotes": (quotes.lower(), 2),
            "subjects": (subjects.lower(), 2),
            "prompts": (prompts.lower(), 2),
            "why": (decision.get("why", {}).get("text", "").lower(), 2),
            "files": (" ".join(decision.get("files", [])).lower(), 1),
        }
        score, hits = _score(tokens, fields)
        if score > 0:
            scored.append((score, hits, decision))

    scored.sort(key=lambda item: -item[0])
    top = scored[:limit]
    found = bool(top) and (top[0][0] >= 2 or len(tokens) <= 1)

    if not found:
        return {"question": question, "found": False, "answer": NO_ANSWER, "results": []}

    results = []
    for score, hits, decision in top:
        why = decision.get("why", {})
        results.append(
            {
                "id": decision["id"],
                "title": decision.get("title", ""),
                "score": score,
                "matched": hits,
                "status_now": decision.get("status_now"),
                "why": why,
                "evidence": decision.get("evidence", {}),
            }
        )

    best = results[0]
    why = best["why"]
    lines = [
        f"Best match: {best['title']} (status: {best['status_now']}, "
        f"{why.get('class', 'unknown')} {why.get('confidence', 0)}%)",
        f"Why: {why.get('text', '')}",
    ]
    commits = best["evidence"].get("commits", [])
    if commits:
        listed = ", ".join(f"{commit['sha'][:8]} \"{commit['subject']}\"" for commit in commits[:3])
        lines.append(f"Evidence commits: {listed}")
    if best["evidence"].get("sessions"):
        lines.append(f"Evidence sessions: {', '.join(best['evidence']['sessions'][:3])}")
    return {"question": question, "found": True, "answer": "\n".join(lines), "results": results}
