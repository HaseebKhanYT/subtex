"""Bridge between Subtex and Kalibr.

Kalibr auto-instruments LLM SDKs (OpenAI, etc.) on import and exports OTel
spans to a JSONL file (default `/tmp/kalibr_otel_spans.jsonl`). For agent
runs we:

1. Snapshot the file's byte offset when the trace opens (`mark_start`).
2. At `end_trace` read everything appended since, stamp each span with our
   `trace_id`, and save to `traces/<trace_id>/kalibr_trace.json`.

When no real LLM was called during the run (stub mode), we synthesize a
minimal trace from our own `decision` events so the viewer still has
something to render in the Kalibr column.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

DEFAULT_SPANS_PATH = Path(os.environ.get("KALIBR_OTEL_FILE", "/tmp/kalibr_otel_spans.jsonl"))

# Module-global: byte offset to start reading spans from for the current trace
_start_offset: Optional[int] = None


def instrument(providers: Optional[list[str]] = None) -> dict[str, bool]:
    """Re-export of `kalibr.auto_instrument`. Safe to call multiple times."""
    try:
        import kalibr  # noqa: WPS433

        return kalibr.auto_instrument(providers)
    except Exception as exc:  # noqa: BLE001
        return {"_error": str(exc)}


def mark_start() -> None:
    """Record the current end-of-file in the Kalibr spans file.

    Called from `start_trace` when `run_by == "agent"` so we know which spans
    belong to this run.
    """
    global _start_offset
    if DEFAULT_SPANS_PATH.exists():
        _start_offset = DEFAULT_SPANS_PATH.stat().st_size
    else:
        _start_offset = 0


def _read_new_spans() -> list[dict[str, Any]]:
    if not DEFAULT_SPANS_PATH.exists():
        return []
    start = _start_offset if _start_offset is not None else 0
    with DEFAULT_SPANS_PATH.open("rb") as f:
        f.seek(start)
        raw = f.read().decode("utf-8", errors="replace")
    spans: list[dict[str, Any]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            spans.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return spans


def _synthesize_from_events(trace_path: Path, trace_id: str) -> list[dict[str, Any]]:
    """Build a Kalibr-shaped sidecar from our own events when no real spans exist."""
    events_file = trace_path / "events.jsonl"
    if not events_file.exists():
        return []
    synthesized: list[dict[str, Any]] = []
    for line in events_file.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("kind") != "decision" or event.get("source") != "agent":
            continue
        synthesized.append(
            {
                "_synthesized": True,
                "trace_id": trace_id,
                "kind": "llm_call",
                "ts": event.get("ts"),
                "operation": "messages.create",
                "provider": "anthropic",
                "model": event.get("model", "stubbed"),
                "prompt_summary": f"Pick from {len(event.get('considered', []))} options",
                "output_summary": {
                    "picked": event.get("picked", []),
                    "rejected_count": len(event.get("rejected", [])),
                },
            }
        )
    return synthesized


def export_with_trace_id(out_path: Path, trace_id: str) -> Path:
    """Write Kalibr's captured spans (tagged with `trace_id`) to `out_path`.

    Uses real Kalibr spans if any were appended during the trace; otherwise
    synthesizes a minimal trace from our own events.
    """
    spans = _read_new_spans()
    if not spans:
        spans = _synthesize_from_events(out_path.parent, trace_id)

    for span in spans:
        span.setdefault("trace_id", trace_id)
        span["subtex_trace_id"] = trace_id

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(
            {
                "trace_id": trace_id,
                "source": "kalibr" if spans and not spans[0].get("_synthesized") else "synthesized",
                "span_count": len(spans),
                "spans": spans,
            },
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    return out_path
