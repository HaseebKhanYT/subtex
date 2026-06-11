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


def _item_engagement(item: dict[str, Any]) -> int:
    """Best-effort engagement count across stub and real Apify shapes."""
    if "engagement" in item:
        try:
            return int(item.get("engagement") or 0)
        except (TypeError, ValueError):
            return 0
    total = 0
    for key in ("likes", "comments", "shares"):
        try:
            total += int(item.get(key) or 0)
        except (TypeError, ValueError):
            continue
    return total


def _summarize(result: dict[str, Any]) -> dict[str, Any]:
    items = result.get("items", []) or []
    top = max((_item_engagement(i) for i in items), default=0)
    return {
        "item_count": len(items),
        "top_engagement": top,
        "stub": result.get("stub", False),
    }


def normalize_facebook_posts(
    items: list[dict[str, Any]], *, title_chars: int = 120
) -> list[dict[str, Any]]:
    """Map `apify/facebook-posts-scraper` items into the workflow's idea shape.

    The downstream workflows expect each item to have `title`, `engagement`,
    and (optionally) `tone`. Real Apify posts have `text`, `likes`, etc., so
    we derive `title` from the post text and `engagement` from likes + comments
    + shares.
    """
    normalized: list[dict[str, Any]] = []
    for raw in items:
        text = (raw.get("text") or "").strip().replace("\n", " ")
        if not text:
            continue
        title = text if len(text) <= title_chars else text[:title_chars].rstrip() + "…"
        normalized.append(
            {
                "title": title,
                "engagement": _item_engagement(raw),
                "page": raw.get("pageName") or raw.get("user", {}).get("name", ""),
                "url": raw.get("url", ""),
                "tone": "",
            }
        )
    return normalized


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
        run_data: dict[str, Any] = {}
        if run is not None:
            if hasattr(run, "model_dump"):
                run_data = run.model_dump(by_alias=True)
            elif isinstance(run, dict):
                run_data = run
        dataset_id = (
            run_data.get("defaultDatasetId")
            or run_data.get("default_dataset_id")
            or getattr(run, "default_dataset_id", None)
        )
        items: list[dict] = []
        if dataset_id:
            items = list(client.dataset(dataset_id).iterate_items())
        result = {"stub": False, "actor": actor, "items": items, "run": run_data}
    else:
        result = _stub_response(actor, run_input)

    _write_event(
        "tool_call",
        tool=f"apify.{actor}",
        input=run_input,
        output_summary=_summarize(result),
    )
    return result
