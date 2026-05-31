"""Window 3 — the decision the human (or agent) made.

This is the source of truth nothing else can see: what was on the table, what
was picked, and *why each rejection*. For humans, a `questionary` CLI form.
For agents, a structured LLM call (Anthropic). Both write the same event
shape so the viewer can render them identically.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import questionary

from .trace import _write_event


def capture_decision(
    considered: list[str],
    prompt: str = "Which of these did you pick?",
    why_prompt: str = "Why did you reject this?",
) -> dict[str, Any]:
    """Interactively capture a human decision.

    Asks the user which item(s) they picked, then for each unpicked item asks
    *why* they rejected it. Writes one `decision` event and returns the same
    dict.
    """
    if not considered:
        raise ValueError("capture_decision needs at least one option in `considered`")

    picked = questionary.checkbox(prompt, choices=list(considered)).ask() or []
    rejected: list[dict[str, str]] = []
    for item in considered:
        if item in picked:
            continue
        reason = questionary.text(f"{why_prompt} — {item}").ask() or ""
        rejected.append({"item": item, "why": reason.strip()})

    payload = {"considered": list(considered), "picked": list(picked), "rejected": rejected}
    _write_event("decision", source="human", **payload)
    return payload


@dataclass
class LLMDecisionRequest:
    """Agent-side counterpart to `capture_decision`.

    Calls Anthropic with a structured prompt asking for picks plus rejection
    reasons; writes the same `decision` event shape. Falls back to a
    plausible stub when `ANTHROPIC_API_KEY` is unset.
    """

    considered: list[str]
    context: str = ""
    model: str = "claude-haiku-4-5-20251001"

    def run(self) -> dict[str, Any]:
        if not self.considered:
            raise ValueError("LLMDecisionRequest needs `considered` items")

        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if api_key:
            parsed = self._call_anthropic(api_key)
        else:
            parsed = self._stub_decision()

        # Defensive normalization
        picked = [p for p in parsed.get("picked", []) if p in self.considered]
        rejected = [
            {"item": r.get("item", ""), "why": r.get("why", "")}
            for r in parsed.get("rejected", [])
            if r.get("item") in self.considered
        ]
        # Auto-fill rejections for anything not addressed
        addressed = {*picked, *(r["item"] for r in rejected)}
        for item in self.considered:
            if item not in addressed:
                rejected.append({"item": item, "why": "(no explicit reason given)"})

        payload = {
            "considered": list(self.considered),
            "picked": picked,
            "rejected": rejected,
            "model": self.model,
            "context": self.context,
        }
        _write_event("decision", source="agent", **payload)
        return payload

    def _build_prompt(self) -> str:
        options_block = "\n".join(f"- {opt}" for opt in self.considered)
        return (
            f"You are a content strategist. Context: {self.context or '(none)'}.\n\n"
            f"Given these candidate ideas:\n{options_block}\n\n"
            "Pick the 1-2 best for the brand and reject the rest with one-sentence "
            "reasons each. Return strict JSON with this shape:\n"
            '{"picked": ["<idea>", ...], "rejected": [{"item": "<idea>", '
            '"why": "<reason>"}, ...]}'
        )

    def _call_anthropic(self, api_key: str) -> dict[str, Any]:
        from anthropic import Anthropic

        client = Anthropic(api_key=api_key)
        resp = client.messages.create(
            model=self.model,
            max_tokens=1024,
            messages=[{"role": "user", "content": self._build_prompt()}],
        )
        text = "".join(block.text for block in resp.content if hasattr(block, "text"))
        # Best-effort JSON extraction
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1:
            return {"picked": [], "rejected": []}
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return {"picked": [], "rejected": []}

    def _stub_decision(self) -> dict[str, Any]:
        """Heuristic stub that favors premium / authentic ideas over discount / dance."""
        ranked = []
        for item in self.considered:
            lower = item.lower()
            score = 0
            if "behind" in lower or "atelier" in lower or "craftsmanship" in lower:
                score += 3
            if "founder" in lower or "narrative" in lower or "storytelling" in lower:
                score += 2
            if "sale" in lower or "discount" in lower or "%" in lower:
                score -= 3
            if "dance" in lower or "challenge" in lower:
                score -= 1
            ranked.append((score, item))
        ranked.sort(reverse=True)
        picked = [item for score, item in ranked[:2] if score > 0] or [ranked[0][1]]
        rejected = []
        for score, item in ranked:
            if item in picked:
                continue
            why = self._stub_reason(item)
            rejected.append({"item": item, "why": why})
        # Mark this as stub so the trace tells the truth
        _write_event(
            "llm_stub_used",
            reason="ANTHROPIC_API_KEY not set; used heuristic stub for decision",
        )
        return {"picked": picked, "rejected": rejected}

    @staticmethod
    def _stub_reason(item: str) -> str:
        lower = item.lower()
        if "sale" in lower or "discount" in lower:
            return "Discount-led framing conflicts with premium positioning."
        if "dance" in lower or "challenge" in lower:
            return "Trend-chasing format reads as off-brand for an established label."
        return "Less differentiated against the higher-engagement options on the list."
