"""Human-driven Facebook content cycle.

Run me, then play the role of the strategist: open the proposal, write a
few ideas, save, edit, save again, then come back to the terminal and
make your final picks.

Subtex captures every step into ./traces/april-cycle-human/.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import textwrap
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

import subtex
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from subtex.trace import _write_event

console = Console()

STARTER_PROPOSAL = textwrap.dedent(
    """\
    # April content proposal — Client X

    Brand notes:
    - Premium positioning, atelier story
    - Avoid discount-led framing
    - Voice: confident, quiet luxury

    ## Candidate ideas

    1.

    2.

    3.

    ## Final picks

    -

    -
    """
)


def _open_in_editor(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    elif sys.platform.startswith("linux"):
        subprocess.Popen(["xdg-open", str(path)])
    elif sys.platform.startswith("win"):
        subprocess.Popen(["start", "", str(path)], shell=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Human-driven Facebook content cycle")
    parser.add_argument("--cycle", default="april-cycle", help="cycle name (paired across runs)")
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Don't auto-open the proposal in an editor; you'll edit it manually.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Autopilot mode for fast demos — no editor, no prompts, canned picks.",
    )
    args = parser.parse_args()

    trace = subtex.start_trace(name=args.cycle, run_by="human")
    console.print(Panel.fit(f"trace_id [bold]{trace.trace_id}[/]  ·  path {trace.path}"))

    # --- Window 1: tool call ---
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
    table = Table(title=f"{len(trends['items'])} trending items")
    table.add_column("Title")
    table.add_column("Engagement", justify="right")
    table.add_column("Tone")
    for item in trends["items"]:
        table.add_row(item["title"], str(item["engagement"]), item.get("tone", ""))
    console.print(table)

    # --- Window 2: doc evolution ---
    console.print("\n[bold cyan]Step 2.[/] Draft your proposal")
    proposal = trace.path / "proposal.md"
    proposal.write_text("", encoding="utf-8")  # clean start so the watcher sees the first add
    subtex.watch(proposal)
    console.print(f"Watching [bold]{proposal}[/] — every save is captured.")

    titles = [item["title"] for item in trends["items"]]

    if args.demo:
        # Stage 1: brainstorm — 3 candidates
        first_pass = textwrap.dedent(
            f"""\
            # April content proposal — Client X

            Brand notes: premium, atelier story, quiet luxury.

            ## Candidates being considered

            1. {titles[0]}
            2. {titles[1]}
            3. {titles[2]}

            (Holding off on #4 for now — feels too founder-led for April.)
            """
        )
        proposal.write_text(first_pass, encoding="utf-8")
        subtex.snapshot_doc(proposal)
        time.sleep(0.4)

        # Stage 2: cut down to 2
        second_pass = textwrap.dedent(
            f"""\
            # April content proposal — Client X

            Brand notes: premium, atelier story, quiet luxury.

            ## Final picks

            - {titles[2]}
            - {titles[3]}

            Cutting #sale and dance for brand-fit reasons (see decision log).
            """
        )
        proposal.write_text(second_pass, encoding="utf-8")
        subtex.snapshot_doc(proposal)
    else:
        if not proposal.read_text(encoding="utf-8").strip():
            proposal.write_text(STARTER_PROPOSAL, encoding="utf-8")
        if not args.no_open:
            _open_in_editor(proposal)
        input("\n[Press Enter when you've finished drafting and saving.]\n")

    # --- Window 3: the gold ---
    console.print("\n[bold cyan]Step 3.[/] Pick your final ideas (and tell us why you rejected the rest)")
    if args.demo:
        decision = {
            "considered": titles,
            "picked": [titles[2], titles[3]],
            "rejected": [
                {
                    "item": titles[0],
                    "why": "Client is premium — flash-sale framing would cheapen the brand.",
                },
                {
                    "item": titles[1],
                    "why": "Dance-trend format reads off-brand for an established label; not where their audience lives.",
                },
            ],
        }
        _write_event("decision", source="human", **decision)
    else:
        decision = subtex.capture_decision(
            considered=titles,
            prompt="Which ideas are going in the final proposal?",
        )
    console.print(
        Panel.fit(
            f"Picked: {len(decision['picked'])}   Rejected: {len(decision['rejected'])}",
            title="Decision captured",
        )
    )

    subtex.end_trace()
    console.print(f"\n[green]✓[/] Trace closed. Inspect [bold]{trace.path}[/]")


if __name__ == "__main__":
    main()
