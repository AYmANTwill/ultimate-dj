"""
Where the needle is, live, from the DJ's own gestures on the controller.

    follower = Follower()
    follower.start()                        listen to the controller
    follower.feed(event)                    or be told, while a set is recorded
    follower.place(path, arrivals, cues)    -> set_story.Place or None

Only one program part can hold the controller: `release()` gives it back.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from app.engine import library, set_story
from app.engine import midi_recorder as mr
from app.engine.rekordbox_bridge import _norm_path


class Follower:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._keeper = set_story.Keeper()
        self._lock = threading.Lock()
        self._midi: mr.MidiRecorder | None = None

    def start(self) -> bool:
        """Listen to the controller. False when there is none."""
        if self._midi is not None:
            return True
        if not mr.available() or not mr.find_controller():
            return False
        midi = mr.MidiRecorder(keep=False)
        if not midi.start(on_event=self.feed):
            return False
        self._midi = midi
        return True

    def release(self) -> None:
        """Let go of the controller; what was heard so far is kept."""
        if self._midi is not None:
            self._midi.stop()
            self._midi = None

    def feed(self, event: dict) -> None:
        """One message from the controller. Called from its thread."""
        gesture = {**event, "ctrl": mr.label(event), "t": self._clock()}
        with self._lock:
            self._keeper.add(gesture)

    def place(self, path: str, arrivals: list[dict],
              cues: dict[str, dict[int, float]]) -> set_story.Place | None:
        """Where `path` is on its deck. `arrivals`: the tracks the history
        named while listening, [{t, row}]. None without gestures about it."""
        with self._lock:
            gestures = list(self._keeper.kept)
        if not gestures:
            return None
        tracks = [{"t": a["t"], "path": a["row"]["path"],
                   "title": a["row"].get("title") or "",
                   "bpm": a["row"].get("bpm") or 0,
                   "sections": library.get_sections(a["row"]),
                   "cues": cues.get(_norm_path(a["row"]["path"]), {})}
                  for a in arrivals]
        here = [p for p in set_story.now(gestures, tracks, self._clock())
                if p.path == path and p.position is not None]
        return max(here, key=lambda p: (p.heard, p.sure), default=None)
