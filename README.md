# Subtex

> A capture kit for the cognition that doesn't show up in logs.

Subtex sits alongside any agentic workflow and records what a human did during the same task: the tools they ran (and the *inputs* they chose), the document they wrote (and how it evolved between saves), and the choice they made — including **why they rejected each option they didn't pick**. That last part is the gold: rejection reasoning lives nowhere else, and it's the kind of signal an agent can actually learn from.

Each run gets one `trace_id`. The same task run by an agent gets a paired `trace_id`. [Kalibr](https://kalibr.systems) auto-instruments the agent's LLM calls on the agent side; Subtex captures the human side. A static replay viewer joins the two by `trace_id` and renders them in parallel reels so you can see exactly where the human and the agent diverged.

## The three windows

1. **Tools** — `subtex.apify.run_actor(...)` wraps Apify so the full input dict and a brief output summary land in the event log.
2. **Document** — `subtex.watch(path)` tails a markdown file with watchdog; on every save we write a unified diff and a numbered version.
3. **Decisions** — `subtex.capture_decision(considered=[...])` opens a questionary CLI form. After the picks, it asks *why* you rejected each one. For agent runs, `subtex.LLMDecisionRequest(...)` does the same shape via Anthropic.

## 60-second demo

```bash
# 1. Install (Python 3.10+)
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]" && .venv/bin/pip install kalibr

# 2. Generate paired traces — autopilot mode, no prompts, no API keys needed
.venv/bin/python workflows/human_cycle.py --demo
.venv/bin/python workflows/agent_cycle.py

# 3. Open the viewer
python3 -m http.server 8000
# → visit http://localhost:8000/viewer/ in a browser
```

You'll see two parallel reels under `april-cycle`. Scroll to the **decision** cards — that's the moment where the human's "why-I-rejected-it" reasoning sits next to the agent's, side by side.

## Interactive mode

Skip `--demo` to drive the human reel yourself:

```bash
.venv/bin/python workflows/human_cycle.py
```

The script opens `traces/april-cycle-human/proposal.md` in your editor (set `--no-open` to skip). Edit, save, edit, save — each save is captured. Press Enter when you're done; questionary will ask which ideas you picked and why you rejected the rest.

## Real Apify / Anthropic / Kalibr

The demo runs offline. To use real services, copy `.env.example`-style keys into `.env` (loaded automatically by the workflow scripts) or export them in your shell:

```bash
# .env (gitignored)
APIFY_API_TOKEN=...       # subtex.apify.run_actor calls the real Apify
ANTHROPIC_API_KEY=...     # LLMDecisionRequest calls Anthropic; Kalibr auto-traces it
KALIBR_API_KEY=...        # report_outcome / report_pipeline calls succeed
```

Kalibr's auto-instrumentation runs on `import kalibr` (called from `subtex.kalibr.instrument()`), so any real Anthropic call from `agent_cycle.py` produces OTel spans in `/tmp/kalibr_otel_spans.jsonl`. We snapshot the spans file's offset at trace start and copy everything appended into `traces/<trace_id>/kalibr_trace.json`, tagged with our `trace_id`.

## Repo layout

```
subtex/
  subtex/                       # the importable SDK (the product)
    trace.py                    # trace lifecycle + JSONL writer
    apify.py                    # Window 1 — wraps Apify
    docs.py                     # Window 2 — watchdog observer
    decisions.py                # Window 3 — CLI + LLMDecisionRequest
    kalibr.py                   # bridge: tag Kalibr spans with our trace_id
  workflows/
    human_cycle.py              # the human's script (supports --demo)
    agent_cycle.py              # the agent's script (Anthropic + Kalibr)
  viewer/                       # static side-by-side reel viewer
    index.html
    viewer.css
    viewer.js
  traces/                       # one folder per trace_id (gitignored)
```

## What's deliberately not here

- Cloud storage, auth, multi-user, real-time replay — out of scope.
- Editor integration / browser extension — the CLI form and file watcher *are* the UX.
- Non-markdown document support — `subtex.watch` is markdown-shaped today.
- A third "performance tracker" agent — the kit is the product; one workflow is enough to demonstrate it.
