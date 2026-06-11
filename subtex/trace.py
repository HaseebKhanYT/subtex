"""Trace lifecycle: open a trace folder, append JSONL events, close it out.

A trace is one folder under `./traces/<trace_id>/` holding:
- `events.jsonl` — the append-only event log
- `proposal.md` and any versioned snapshots written by `subtex.docs`
- `kalibr_trace.json` — the agent-side LLM trace, written at end_trace
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

RunBy = Literal["human", "agent"]


@dataclass
class Trace:
    name: str
    run_by: RunBy
    trace_id: str
    path: Path
    started_at: str
    extra: dict = field(default_factory=dict)


# Module-global current trace. Single-trace-per-process is the hackathon contract.
_current: Optional[Trace] = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def start_trace(
    name: str,
    run_by: RunBy,
    trace_id: Optional[str] = None,
    root: str = "traces",
) -> Trace:
    """Open a new trace. Returns a Trace handle and installs it as the current trace."""
    global _current
    if _current is not None:
        raise RuntimeError(
            f"A trace is already open: {_current.trace_id}. Call end_trace() first."
        )
    tid = trace_id or f"{name}-{run_by}"
    folder = Path(root) / tid
    folder.mkdir(parents=True, exist_ok=True)
    started = _now_iso()
    trace = Trace(name=name, run_by=run_by, trace_id=tid, path=folder, started_at=started)
    _current = trace
    if run_by == "agent":
        try:
            from . import kalibr as _kbridge

            _kbridge.mark_start()
        except Exception:  # noqa: BLE001
            pass
    _write_event("trace_start", name=name, run_by=run_by, started_at=started)
    return trace


def end_trace(success: bool = True, summary: Optional[dict[str, Any]] = None) -> None:
    """Close the current trace. For agent runs, exports Kalibr spans into the trace folder."""
    global _current
    if _current is None:
        return
    # Flush any pending doc snapshot before closing
    try:
        from . import docs as _docs

        _docs.stop()
    except Exception:  # noqa: BLE001
        pass
    _write_event("trace_end", success=success, summary=summary or {})
    if _current.run_by == "agent":
        try:
            from . import kalibr as _kbridge

            _kbridge.export_with_trace_id(_current.path / "kalibr_trace.json", _current.trace_id)
        except Exception as exc:  # noqa: BLE001
            _write_event("kalibr_export_failed", error=str(exc))
    _current = None


def current() -> Optional[Trace]:
    return _current


def require_current() -> Trace:
    if _current is None:
        raise RuntimeError("No active trace. Call subtex.start_trace(...) first.")
    return _current


def _write_event(kind: str, **fields: Any) -> dict:
    """Append one JSON line to the active trace's events.jsonl."""
    trace = require_current()
    event = {
        "ts": _now_iso(),
        "trace_id": trace.trace_id,
        "run_by": trace.run_by,
        "kind": kind,
        **fields,
    }
    events_path = trace.path / "events.jsonl"
    with events_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, default=str) + "\n")
    return event
