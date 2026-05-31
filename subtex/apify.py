"""Window 1 — tool capture.

Wraps Apify actor calls so each invocation produces a `tool_call` event with
the full input dict (the *choices* the human or agent made) and a short output
summary. Defaults to stubbed responses so workflows run offline; if
`APIFY_API_TOKEN` is set the wrapper uses the real `apify-client`.
"""

from __future__ import annotations

import os
from typing import Any

from .trace import _write_event


def _stub_response(actor: str, run_input: dict[str, Any]) -> dict[str, Any]:
    """Canned response covering the Facebook-trend-scraper case used in the demo."""
    return {
        "stub": True,
        "actor": actor,
        "items": [
            {
                "title": "#sale trend — 70% off flash sale posts dominating engagement",
                "engagement": 12450,
                "sources": ["@fastfashionco", "@discountdaily"],
                "tone": "urgent / discount-led",
            },
            {
                "title": "Dance-challenge format — short clips with trending audio",
                "engagement": 9120,
                "sources": ["@tikbrand", "@dancepop"],
                "tone": "playful / Gen-Z coded",
            },
            {
                "title": "Behind-the-scenes — atelier and craftsmanship close-ups",
                "engagement": 6780,
                "sources": ["@maisonatelier", "@craftedco"],
                "tone": "premium / authenticity-led",
            },
            {
                "title": "Founder POV reels — short-form first-person storytelling",
                "engagement": 5430,
                "sources": ["@indiebrand", "@founderdaily"],
                "tone": "personal / narrative",
            },
        ],
    }


def _summarize(result: dict[str, Any]) -> dict[str, Any]:
    items = result.get("items", []) or []
    top = max((i.get("engagement", 0) for i in items), default=0)
    return {
        "item_count": len(items),
        "top_engagement": top,
        "stub": result.get("stub", False),
    }


def run_actor(actor: str, run_input: dict[str, Any]) -> dict[str, Any]:
    """Run an Apify actor and log a `tool_call` event.

    Returns the actor's result dict. When `APIFY_API_TOKEN` is unset, returns
    canned demo data so the workflow is fully offline-runnable.
    """
    token = os.environ.get("APIFY_API_TOKEN")
    if token:
        from apify_client import ApifyClient

        client = ApifyClient(token)
        run = client.actor(actor).call(run_input=run_input)
        dataset_id = run.get("defaultDatasetId") if run else None
        items: list[dict] = []
        if dataset_id:
            items = list(client.dataset(dataset_id).iterate_items())
        result = {"stub": False, "actor": actor, "items": items, "run": run}
    else:
        result = _stub_response(actor, run_input)

    _write_event(
        "tool_call",
        tool=f"apify.{actor}",
        input=run_input,
        output_summary=_summarize(result),
    )
    return result
