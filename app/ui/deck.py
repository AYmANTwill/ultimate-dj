"""
Deck widget — playback controls + waveform + cue points.

Embeddable inside a Toplevel (TrackEditor) or any frame. Drives a single
deck of `engine.player`. The deck identity ("A" / "B") is passed in so
the same widget can be used for crossfade preview between two tracks.

Visual structure:
    [structure ribbon: INTRO | BREAK | DROP 1 | ... ]
    [waveform tinted by section, with playhead + cue markers]
    [cue buttons: 1 INTRO 0:12  2 DROP 1 1:04 …  (click or key 1-8)]
    [▶ ⏹]   [vol slider]   [time / total]   [+ cue]
"""
from __future__ import annotations

import threading
import tkinter as tk
from typing import Callable

import customtkinter as ctk
import numpy as np

from app.config import COLORS
from app.engine import player, waveform
from app.engine.library import get_cue_points, get_sections
from app.ui.helpers import font


_RIBBON_HEIGHT = 18
_WAVE_HEIGHT = 84
_WF_HEIGHT = _RIBBON_HEIGHT + _WAVE_HEIGHT

_CUES_PER_ROW = 4
_ARROWS = {"up": " ↑", "down": " ↓", "same": ""}

# label -> (name shown, colour)
_SECTION_STYLE = {
    "intro":  ("INTRO", "#4f8cff"),
    "groove": ("GROOVE", "#7f86b8"),
    "break":  ("BREAK", "#2fbf9f"),
    "build":  ("MONTÉE", "#ffb53d"),
    "drop":   ("DROP", "#ff4d7d"),
    "outro":  ("OUTRO", "#9b6bff"),
}


def section_names(sections: list[dict]) -> list[tuple[str, str]]:
    """(name, short name) of each section. Parts of a drop are DROP 1,
    DROP 1.2, DROP 1.3; grooves are numbered through the track. An arrow says
    whether a part is stronger or weaker than the one before."""
    drops = sum(s["label"] == "drop" and s["part"] == 1 for s in sections)
    grooves = sum(s["label"] == "groove" for s in sections)
    out, drop, groove = [], 0, 0
    for s in sections:
        name = _SECTION_STYLE[s["label"]][0]
        arrow = _ARROWS[s["trend"]] if s["part"] > 1 else ""
        number = ""
        if s["label"] == "drop":
            drop += s["part"] == 1
            number = str(drop) if drops > 1 or s["part"] > 1 else ""
            if s["part"] > 1:
                number += f".{s['part']}"
        elif s["label"] == "groove" and grooves > 1:
            groove += 1
            number = str(groove)
        out.append((f"{name} {number}{arrow}".strip(),
                    f"{name[0]}{number}{arrow}"))
    return out


def _darker(colour: str) -> str:
    """Neighbouring parts of one passage stay told apart."""
    return "#" + "".join(f"{int(int(colour[i:i + 2], 16) * 0.72):02x}"
                         for i in (1, 3, 5))


class DeckWidget(ctk.CTkFrame):
    def __init__(self, parent, *, deck: str = "A",
                 on_cues_changed: Callable[[list[dict]], None] | None = None):
        super().__init__(parent, fg_color=COLORS["bg_card"], corner_radius=10)
        self._deck = deck
        self._track_path: str = ""
        self._waveform: np.ndarray = np.zeros(1, dtype=np.float32)
        self._cues: list[dict] = []
        self._sections: list[dict] = []
        self._stored_duration = 0.0
        self._loading = False
        self._on_cues_changed = on_cues_changed
        self._tick_job: str | None = None
        self._build()

    # ── UI ────────────────────────────────────────────────────────

    def _build(self):
        # Waveform canvas — uses raw tk.Canvas for speed
        self.canvas = tk.Canvas(
            self, height=_WF_HEIGHT, bg=COLORS["bg_input"],
            highlightthickness=0, bd=0, cursor="crosshair")
        self.canvas.pack(fill="x", padx=8, pady=(8, 4))
        # Click on the waveform → focus this deck (for shortcuts) AND
        # seek to the click position. One handler does both.
        def _click(e):
            self.canvas.focus_set()
            self._on_canvas_click(e)
        self.canvas.bind("<Button-1>", _click)
        self.canvas.bind("<Configure>", lambda e: self._redraw_waveform())

        # Pro-DJ keyboard shortcuts. Bound on the canvas so they only
        # fire when this deck has focus — two decks in the same Mixer
        # don't fight each other.
        #   1-8       → jump to cue points 1..8 in order
        #   space     → toggle Play / Pause
        #   Home / 0  → seek to start
        self.canvas.configure(takefocus=True, highlightthickness=0)
        self.canvas.bind("<KeyPress>", self._on_key)

        # Cues sit right under the waveform: whatever the window height,
        # they are never the part that gets cut off.
        self.cue_strip = ctk.CTkFrame(self, fg_color="transparent")
        self.cue_strip.pack(fill="x", padx=8, pady=(0, 2))

        # Transport row
        ctrl = ctk.CTkFrame(self, fg_color="transparent")
        ctrl.pack(fill="x", padx=8, pady=(0, 6))

        self.play_btn = ctk.CTkButton(
            ctrl, text="▶  Play", width=90, height=32,
            font=font(13, "bold"),
            fg_color=COLORS["success"], hover_color="#00a050",
            text_color=COLORS["bg_dark"],
            command=self._toggle_play)
        self.play_btn.pack(side="left", padx=2)

        ctk.CTkButton(
            ctrl, text="⏹", width=40, height=32,
            font=font(14),
            fg_color=COLORS["bg_input"], hover_color=COLORS["error"],
            text_color=COLORS["text"],
            command=self._stop).pack(side="left", padx=2)

        # Volume slider
        self.vol_var = ctk.DoubleVar(value=0.85)
        ctk.CTkLabel(ctrl, text="Vol", font=font(10),
                     text_color=COLORS["text_dim"]
                     ).pack(side="left", padx=(12, 4))
        self.vol_slider = ctk.CTkSlider(
            ctrl, from_=0, to=1, variable=self.vol_var,
            width=100, height=14,
            command=lambda v: player.set_volume(self._deck, float(v)))
        self.vol_slider.pack(side="left", padx=2)

        # Add-cue button
        ctk.CTkButton(
            ctrl, text="＋ cue", width=70, height=32,
            font=font(11),
            fg_color=COLORS["accent2"], hover_color="#e0356f",
            text_color=COLORS["on_accent2"],
            command=self._add_cue).pack(side="right", padx=2)

        self.dur_label = ctk.CTkLabel(
            ctrl, text="0:00", font=font(11),
            text_color=COLORS["text_dim"])
        self.dur_label.pack(side="right", padx=(0, 10))
        self.pos_label = ctk.CTkLabel(
            ctrl, text="0:00", font=font(12, "bold"),
            text_color=COLORS["accent"])
        self.pos_label.pack(side="right", padx=(8, 6))
        self._render_cue_chips()

    # ── Loading ──────────────────────────────────────────────────

    def load_track(self, track: dict) -> None:
        """Load a new track. Stops any current playback first."""
        self._stop()
        self._show(track)

    def take_over(self, track: dict, volume: float) -> None:
        """Display a track the player has just handed to this deck, without
        touching the sound."""
        self._cancel_tick()
        self.vol_var.set(volume)
        self._show(track)
        self._start_tick()

    def clear(self) -> None:
        """Empty deck, waiting for the next track."""
        self._cancel_tick()
        self._track_path, self._cues, self._sections = "", [], []
        self._stored_duration, self._loading = 0.0, False
        self._show_playing(False)
        self.pos_label.configure(text="0:00")
        self.dur_label.configure(text="0:00")
        self._redraw_waveform()
        self._render_cue_chips()

    def _show(self, track: dict) -> None:
        self._track_path = track["path"]
        self._cues = list(get_cue_points(track))
        # Tracks described by an older version have no parts yet.
        self._sections = [{"part": 1, "trend": "same", **s}
                          for s in get_sections(track)]
        self._stored_duration = float(track.get("duration") or 0.0)
        self._loading = True
        known = waveform.cached(self._track_path)
        self._waveform = (np.zeros(1, dtype=np.float32) if known is None
                          else known)
        self.dur_label.configure(text=_fmt(self._stored_duration))
        self.pos_label.configure(text="0:00")
        self._redraw_waveform()
        self._render_cue_chips()
        threading.Thread(target=self._decode_thread, args=(self._track_path,),
                         daemon=True, name="deck-load").start()

    def _decode_thread(self, path: str):
        """Decode ahead so Play and Sync answer at once. The waveform, when
        it is not cached yet, comes out of the same decode."""
        player.load(self._deck, path)
        self.after(0, lambda: self._on_decoded(path))

    def _on_decoded(self, path: str):
        if self._track_path != path:
            return
        self._loading = False
        peaks = waveform.cached(path)
        if peaks is not None:
            self._waveform = peaks
        self._redraw_waveform()

    # ── Transport ────────────────────────────────────────────────

    def _toggle_play(self):
        if not self._track_path:
            return
        if player.is_playing(self._deck):
            player.pause(self._deck)
            self._show_playing(False)
        else:
            player.play(self._deck, self._track_path)
            player.set_volume(self._deck, float(self.vol_var.get()))
            self._start_tick()

    def _play_from(self, seconds: float):
        player.play(self._deck, self._track_path, start_seconds=seconds)
        self._start_tick()

    def _show_playing(self, playing: bool):
        self.play_btn.configure(
            text="⏸  Pause" if playing else "▶  Play",
            fg_color=COLORS["warning"] if playing else COLORS["success"])

    def _stop(self):
        player.stop(self._deck)
        self._cancel_tick()
        self._show_playing(False)
        self.pos_label.configure(text="0:00")
        self._draw_playhead()

    def _cancel_tick(self):
        if self._tick_job:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None

    def _start_tick(self):
        self._cancel_tick()
        self._show_playing(True)
        self._tick()

    def _tick(self):
        """Follow the player: it knows when a track ends or fails to load."""
        self._tick_job = None
        if player.current_path(self._deck) != self._track_path:
            return
        if not player.is_playing(self._deck):
            self._show_playing(False)
            duration = player.duration(self._deck)
            if duration and player.position(self._deck) >= duration - 0.05:
                self._stop()
            return
        self.pos_label.configure(
            text=_fmt(player.position(self._deck))
            if player.is_ready(self._deck) else "…")
        self._draw_playhead()
        self._tick_job = self.after(40, self._tick)

    # ── Painting ─────────────────────────────────────────────────
    # The ribbon and the waveform are painted once per track or resize;
    # only the playhead line moves while playing.

    def _duration(self) -> float:
        """Known from the library before the audio is decoded."""
        if player.current_path(self._deck) == self._track_path:
            return player.duration(self._deck) or self._stored_duration
        return self._stored_duration

    def _redraw_waveform(self):
        """Full repaint — call on track change, resize, or theme reload."""
        self.canvas.delete("all")
        self._draw_static()
        self._draw_cues()
        self._draw_playhead()

    def _draw_static(self):
        c = self.canvas
        w = max(1, c.winfo_width())
        if not self._track_path:
            c.create_text(w / 2, _WF_HEIGHT / 2, fill=COLORS["text_dim"],
                          text="Choisis une transition",
                          font=("Segoe UI", 10))
            return
        middle = _RIBBON_HEIGHT + _WAVE_HEIGHT / 2
        colours = self._draw_ribbon(w)
        if not np.any(self._waveform):
            c.create_text(w / 2, middle, fill=COLORS["text_dim"],
                          text=("chargement…" if self._loading
                                else "forme d'onde illisible"),
                          font=("Segoe UI", 10))
            return
        columns = range(1, w, 3)
        at = np.linspace(0, len(self._waveform), len(columns) + 1).astype(int)
        for x, a, b, colour in zip(columns, at, at[1:], colours(columns)):
            half = max(1.0, float(self._waveform[a:max(b, a + 1)].mean())
                       * _WAVE_HEIGHT * 0.46)
            c.create_line(x, middle - half, x, middle + half,
                          fill=colour, width=2)

    def _draw_ribbon(self, w: int) -> Callable[[range], list[str]]:
        """Named blocks above the waveform. Returns the x -> colour lookup."""
        c, duration = self.canvas, self._duration()
        if not self._sections or duration <= 0:
            if self._sections == [] and not self._loading:
                c.create_text(4, _RIBBON_HEIGHT / 2, anchor="w",
                              text="structure pas encore analysée",
                              fill=COLORS["text_dim"], font=("Segoe UI", 8))
            return lambda columns: [COLORS["accent"]] * len(columns)
        edges, palette = [], []
        for section, (name, short) in zip(self._sections,
                                          section_names(self._sections)):
            colour = _SECTION_STYLE[section["label"]][1]
            if section["part"] % 2 == 0:
                colour = _darker(colour)
            x0 = section["start"] / duration * w
            x1 = section["end"] / duration * w
            edges.append(x1)
            palette.append(colour)
            c.create_rectangle(x0 + 1, 1, x1 - 1, _RIBBON_HEIGHT - 3,
                               fill=colour, outline="")
            # Full name if it fits, short one if not, nothing in slivers.
            for text in (name, short):
                if x1 - x0 > 7 * len(text) + 4:
                    c.create_text((x0 + x1) / 2, _RIBBON_HEIGHT / 2 - 1,
                                  text=text, fill="#10101c",
                                  font=("Segoe UI", 8, "bold"))
                    break
        return lambda columns: [
            palette[min(int(np.searchsorted(edges, x)), len(palette) - 1)]
            for x in columns]

    def _draw_cues(self):
        c = self.canvas
        c.delete("cue")
        w, duration = max(1, c.winfo_width()), self._duration()
        if duration <= 0:
            return
        for number, cue in enumerate(self._cues, 1):
            x = float(cue.get("position", 0.0)) / duration * w
            c.create_line(x, _RIBBON_HEIGHT, x, _WF_HEIGHT,
                          fill=COLORS["accent2"], width=2, tags=("cue",))
            c.create_text(x + 4, _WF_HEIGHT - 8, text=str(number),
                          fill=COLORS["text"], anchor="w",
                          font=("Segoe UI", 8, "bold"), tags=("cue",))

    def _draw_playhead(self):
        """The only thing redrawn while playing."""
        c = self.canvas
        c.delete("playhead")
        duration = self._duration()
        if (duration <= 0
                or player.current_path(self._deck) != self._track_path):
            return
        x = player.position(self._deck) / duration * max(1, c.winfo_width())
        c.create_line(x, 0, x, _WF_HEIGHT, fill="#ffffff", width=2,
                      tags=("playhead",))

    def _on_key(self, event):
        """DJ keyboard shortcuts. Only fires when canvas has focus."""
        if not self._track_path:
            return
        sym = (event.keysym or "").lower()
        # Map digit-1..digit-8 → cue index 0..7 (so 1 = first cue)
        if sym in ("1", "2", "3", "4", "5", "6", "7", "8"):
            idx = int(sym) - 1
            if 0 <= idx < len(self._cues):
                self._jump_to(self._cues[idx])
            return "break"   # consume so Tk doesn't bubble it up
        if sym == "space":
            self._toggle_play()
            return "break"
        if sym in ("home", "0"):
            self._play_from(0.0)
            return "break"

    def _on_canvas_click(self, event):
        """Click on waveform → seek to that position."""
        if not self._track_path:
            return
        width = max(1, self.canvas.winfo_width())
        self._play_from(event.x / width * self._duration())

    # ── Cue points ───────────────────────────────────────────────

    def _add_cue(self):
        if not self._track_path:
            return
        # Use the current playback position whether playing OR paused
        pos = player.position(self._deck)
        default_label = self._section_name(pos)
        existing = {c.get("label") for c in self._cues}
        suffix = 2
        label = default_label
        while label in existing:
            label = f"{default_label} ({suffix})"
            suffix += 1
        self._cues.append({"label": label, "position": round(pos, 2)})
        self._cues.sort(key=lambda c: c.get("position", 0))
        self._render_cue_chips()
        # Only the cue layer changes — keep the static waveform painted
        self._draw_cues()
        self._draw_playhead()
        self._notify_cues()

    def _section_name(self, seconds: float) -> str:
        """Name shown on the ribbon at this position, else CUE."""
        for section, (name, _) in zip(self._sections,
                                      section_names(self._sections)):
            if seconds < section["end"]:
                return name
        return "CUE"

    def _render_cue_chips(self):
        """One numbered button per cue; the number is its keyboard key."""
        for w in self.cue_strip.winfo_children():
            w.destroy()
        if not self._cues:
            ctk.CTkLabel(
                self.cue_strip, height=26,
                text="Aucun cue : « + cue » marque l'endroit où tu en es",
                text_color=COLORS["text_dim"], font=font(10)
            ).grid(row=0, column=0, sticky="w", padx=2)
            return
        for i, cue in enumerate(self._cues):
            chip = ctk.CTkFrame(self.cue_strip, fg_color=COLORS["accent2"],
                                corner_radius=8)
            chip.grid(row=i // _CUES_PER_ROW, column=i % _CUES_PER_ROW,
                      sticky="w", padx=2, pady=1)
            ctk.CTkButton(
                chip, height=24, width=60, font=font(10, "bold"),
                text=f"{i + 1}  {cue['label']}  {_fmt(cue['position'])}",
                fg_color="transparent", hover_color="#e0356f",
                text_color=COLORS["on_accent2"],
                command=lambda c=cue: self._jump_to(c)
            ).pack(side="left", padx=(2, 0))
            ctk.CTkButton(
                chip, text="×", width=18, height=24, font=font(11, "bold"),
                fg_color="transparent", hover_color="#e0356f",
                text_color=COLORS["on_accent2"],
                command=lambda c=cue: self._delete_cue(c)
            ).pack(side="left", padx=(0, 2))

    def _jump_to(self, cue: dict):
        if not self._track_path:
            return
        self._play_from(float(cue.get("position", 0.0)))

    def _delete_cue(self, cue: dict):
        self._cues = [c for c in self._cues if c is not cue]
        self._render_cue_chips()
        self._draw_cues()
        self._draw_playhead()
        self._notify_cues()

    def _notify_cues(self):
        if self._on_cues_changed:
            try:
                self._on_cues_changed(list(self._cues))
            except Exception:
                pass

    @property
    def cues(self) -> list[dict]:
        return list(self._cues)

    def destroy(self):
        self._stop()
        player.release()
        super().destroy()


def _fmt(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"
