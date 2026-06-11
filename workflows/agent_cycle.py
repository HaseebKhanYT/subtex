"""Agent-driven Facebook content cycle.

Runs the same workflow as `human_cycle.py` but autonomously. Subtex
captures the same three windows; Kalibr auto-instruments the Anthropic
SDK on import (when ANTHROPIC_API_KEY is set) and we report a goal +
outcome so Kalibr has a meaningful trace even when stubs are used.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import textwrap
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

import subtex
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

# Kalibr auto-instruments LLM SDKs at import time. Doing it via our bridge
# keeps the workflow file Kalibr-aware in one obvious place.
subtex.kalibr.instrument()

console = Console()

DRAFT_STAGE_1 = textwrap.dedent(
    """\
    # April content proposal — Client X (agent draft v1)

    Goal: 4 candidate post ideas from this week's trends, narrow to 2.

    ## Candidates

    1. {a}
    2. {b}
    3. {c}
    4. {d}

    ## Picks
    (pending — see decision step)
    """
)

DRAFT_STAGE_2 = textwrap.dedent(
    """\
    # April content proposal — Client X (agent draft v2)

    Goal: 4 candidate post ideas → 2 final picks for premium brand.

    ## Candidates

    1. {a}
    2. {b}
    3. {c}
    4. {d}

    ## Picks

    {picks}

    ## Rationale

    {rationale}
    """
)


def _kalibr_safe(fn, *args, **kwargs):
    """Run a Kalibr call without letting failures stop the workflow."""
    try:
        return fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]kalibr call skipped:[/] {exc}")
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent-driven Facebook content cycle")
    parser.add_argument("--cycle", default="april-cycle", help="cycle name (paired across runs)")
    args = parser.parse_args()

    trace = subtex.start_trace(name=args.cycle, run_by="agent")
    console.print(Panel.fit(f"trace_id [bold]{trace.trace_id}[/]  ·  path {trace.path}"))

    # Tell Kalibr what we're trying to do
    with contextlib.suppress(Exception):
        import kalibr

        _kalibr_safe(kalibr.set_goal, f"{args.cycle}-agent")

    # --- Window 1: tool call (same Apify scrape) ---
    console.print("\n[bold cyan]Step 1.[/] Scrape trending Facebook content via Apify")
    trends = subtex.apify.run_actor(
        "apify/facebook-posts-scraper",
        run_input={
            "startUrls": [
                {"url": "https://www.facebook.com/nikewomen/"},
                {"url": "https://www.facebook.com/lululemon/"},
            ],
            "resultsLimit": 8,
        },
    )
    if not trends.get("stub"):
        trends["items"] = subtex.apify.normalize_facebook_posts(trends.get("items", []))
    titles = [item["title"] for item in trends["items"]]
    table = Table(title=f"{len(trends['items'])} trending items")
    table.add_column("Title")
    table.add_column("Engagement", justify="right")
    for item in trends["items"]:
        table.add_row(item["title"], str(item["engagement"]))
    console.print(table)

    # --- Window 2: doc evolution (two stages so the watcher captures both) ---
    console.print("\n[bold cyan]Step 2.[/] Draft the proposal (two passes)")
    proposal = trace.path / "proposal.md"
    proposal.write_text("", encoding="utf-8")  # ensure clean start
    subtex.watch(proposal)

    stage1 = DRAFT_STAGE_1.format(a=titles[0], b=titles[1], c=titles[2], d=titles[3])
    proposal.write_text(stage1, encoding="utf-8")
    subtex.snapshot_doc(proposal)
    time.sleep(0.5)  # give the user something to see in the demo

    # --- Window 3: decision (LLM or stub) ---
    console.print("\n[bold cyan]Step 3.[/] Decide which ideas to keep")
    decision = subtex.LLMDecisionRequest(
        considered=titles,
        context="Premium activewear brand; voice is quiet-luxury; avoid discount framing.",
    ).run()
    console.print(Panel.fit(
        f"Picked {len(decision['picked'])} / {len(titles)}", title="Agent decision"
    ))

    # Refine the doc with the picks (second snapshot)
    picks_block = "\n".join(f"- {p}" for p in decision["picked"]) or "(none)"
    rationale_block = "\n".join(
        f"- ✗ {r['item']} — {r['why']}" for r in decision["rejected"]
    ) or "(none)"
    stage2 = DRAFT_STAGE_2.format(
        a=titles[0], b=titles[1], c=titles[2], d=titles[3],
        picks=picks_block, rationale=rationale_block,
    )
    proposal.write_text(stage2, encoding="utf-8")
    subtex.snapshot_doc(proposal)

    # Tell Kalibr the outcome (success = at least one pick made)
    success = bool(decision["picked"])
    with contextlib.suppress(Exception):
        import kalibr

        _kalibr_safe(
            kalibr.report_outcome,
            trace_id=trace.trace_id,
            goal=f"{args.cycle}-agent",
            success=success,
        )

    subtex.end_trace(success=success, summary={"picked_count": len(decision["picked"])})
    console.print(f"\n[green]✓[/] Trace closed. Inspect [bold]{trace.path}[/]")


if __name__ == "__main__":
    main()
