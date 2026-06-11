"""Window 2 — the document the human is building, watched between saves.

A `watchdog` observer tails a single markdown file. On each save we compute
the diff against the previous version, write a `doc_snapshot` event, and
persist a numbered snapshot file alongside the live document.
"""

from __future__ import annotations

import difflib
import threading
import time
from pathlib import Path
from typing import Optional

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .trace import _write_event, require_current


class _DocState:
    def __init__(self, path: Path, *, seed_with_existing: bool = True):
        self.path = path
        # Watcher seeds with current contents so it only emits real edits.
        # Manual snapshot mode starts from "" so the first snapshot captures
        # whatever's already on disk.
        if seed_with_existing and path.exists():
            self.previous = path.read_text(encoding="utf-8")
        else:
            self.previous = ""
        self.version = 0
        self.lock = threading.Lock()
        self._last_event_ts = 0.0
        self.debounce_seconds = 0.4

    def maybe_snapshot(self) -> None:
        # Debounce: editors often fire multiple events per save
        now = time.monotonic()
        if now - self._last_event_ts < self.debounce_seconds:
            return
        self._last_event_ts = now

        if not self.path.exists():
            return
        try:
            current = self.path.read_text(encoding="utf-8")
        except OSError:
            return
        if current == self.previous:
            return

        with self.lock:
            if current == self.previous:
                return
            self.version += 1
            diff_lines = list(
                difflib.unified_diff(
                    self.previous.splitlines(keepends=True),
                    current.splitlines(keepends=True),
                    fromfile=f"{self.path.name}.v{self.version - 1}",
                    tofile=f"{self.path.name}.v{self.version}",
                    n=2,
                )
            )
            snapshot_path = self.path.with_name(f"{self.path.stem}.v{self.version}.md")
            snapshot_path.write_text(current, encoding="utf-8")
            _write_event(
                "doc_snapshot",
                path=str(self.path.name),
                version=self.version,
                snapshot=str(snapshot_path.name),
                diff="".join(diff_lines),
                char_count=len(current),
            )
            self.previous = current


class _Handler(FileSystemEventHandler):
    def __init__(self, state: _DocState):
        self.state = state

    def _matches(self, event: FileSystemEvent) -> bool:
        target = str(self.state.path.resolve())
        for attr in ("src_path", "dest_path"):
            p = getattr(event, attr, None)
            if p and str(Path(p).resolve()) == target:
                return True
        return False

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory and self._matches(event):
            self.state.maybe_snapshot()

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory and self._matches(event):
            self.state.maybe_snapshot()

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory and self._matches(event):
            self.state.maybe_snapshot()


# Module-global: one watcher per active trace
_observer: Optional[Observer] = None
_state: Optional[_DocState] = None


def watch(path: str | Path) -> Path:
    """Start watching `path` for changes within the current trace.

    Creates the file (and parent directories) if missing. Returns the
    resolved path. Stops automatically when the trace ends.
    """
    global _observer, _state
    require_current()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_text("", encoding="utf-8")

    stop()  # don't double-watch
    _state = _DocState(p)
    _observer = Observer()
    _observer.schedule(_Handler(_state), str(p.parent), recursive=False)
    _observer.start()
    _write_event("doc_watch_started", path=str(p.name))
    return p


def snapshot_doc(path: str | Path) -> None:
    """Manual fallback: take a snapshot now, ignoring the watcher's debounce.

    Use when the watcher misbehaves (some editors save in weird ways), or in
    scripts that write to the doc programmatically and want to mark cut
    points explicitly.
    """
    require_current()
    p = Path(path)
    global _state
    if _state is None or _state.path != p:
        _state = _DocState(p, seed_with_existing=False)
    _state._last_event_ts = 0.0
    _state.maybe_snapshot()


def stop() -> None:
    """Stop the watcher if running. Safe to call multiple times."""
    global _observer, _state
    if _observer is not None:
        _observer.stop()
        _observer.join(timeout=2)
        _observer = None
    _state = None
