"""The small window that stays beside Rekordbox: what is playing, what the DJ
wants, three tracks and how to bring each one in. It never plays anything and
never takes the keyboard."""
from __future__ import annotations

import threading
import time

import customtkinter as ctk

from app.config import COLORS
from app.engine import copilot, mood, planner, rekordbox_bridge
from app.engine.live import LiveSession
from app.logger import log_warning

_TICK_MS = 1000
_COLLECT_MS = 40
_REFRESH_S = 15.0            # exits go by while the track plays
_WIDTH, _HEIGHT = 470, 400


class CopilotWindow(ctk.CTkToplevel):
    def __init__(self, parent, session: LiveSession) -> None:
        super().__init__(parent)
        self._session = session
        self._goal = "hold"
        self._cues: dict[str, dict[int, float]] = {}
        self._asked: tuple | None = None     # what the shown advice answers
        self._answered = 0.0
        self._working = False
        self._answer: tuple | None = None    # left here by the worker
        self.title("Ultimate DJ")
        self.configure(fg_color=COLORS["bg_dark"])
        self.attributes("-topmost", True)
        self.geometry(f"{_WIDTH}x{_HEIGHT}")
        self.minsize(380, 320)
        self._build()
        threading.Thread(target=self._read_cues, daemon=True,
                         name="hot-cues").start()
        self.after(100, self._tick)

    def _build(self) -> None:
        self.now = ctk.CTkLabel(self, text="—", anchor="w",
                                font=ctk.CTkFont(size=15, weight="bold"),
                                text_color=COLORS["text"])
        self.now.pack(fill="x", padx=12, pady=(10, 0))
        self.detail = ctk.CTkLabel(self, text="", anchor="w",
                                   font=ctk.CTkFont(size=11),
                                   text_color=COLORS["text_dim"])
        self.detail.pack(fill="x", padx=12)
        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(fill="x", padx=8, pady=6)
        self.goal_buttons: dict[str, ctk.CTkButton] = {}
        for i, (name, goal) in enumerate(planner.GOAL_NAMES.items()):
            button = ctk.CTkButton(
                grid, text=name, height=30, width=10,
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda g=goal: self.choose(g))
            button.grid(row=i // 4, column=i % 4, sticky="ew", padx=2, pady=2)
            self.goal_buttons[goal] = button
        for column in range(4):
            grid.grid_columnconfigure(column, weight=1)
        self.rows = ctk.CTkFrame(self, fg_color="transparent")
        self.rows.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._paint_goals()
        self._say("En attente d'un morceau dans Rekordbox…")

    def _read_cues(self) -> None:
        self._cues = rekordbox_bridge.hot_cues()

    def _paint_goals(self) -> None:
        for goal, button in self.goal_buttons.items():
            on = goal == self._goal
            button.configure(
                fg_color=COLORS["accent"] if on else COLORS["bg_card"],
                text_color=COLORS["bg_dark"] if on else COLORS["text"])

    def choose(self, goal: str) -> None:
        self._goal = goal
        self._paint_goals()
        self._ask()

    def _tick(self) -> None:
        try:
            self._ask()
        except Exception as e:
            log_warning(f"copilot: {e}")
        self.after(_TICK_MS, self._tick)

    def _ask(self) -> None:
        """Look for advice when the track, the wish or the time changed."""
        state = self._session.snapshot()
        current = state.get("current_row")
        if state.get("error"):
            self._say(state["error"])
            return
        if not current:
            if state.get("on_air"):
                self.now.configure(text=state["on_air"])
                self._say("Ce morceau n'est pas dans ta bibliothèque.")
            return
        wanted = (current["path"], self._goal, bool(self._cues))
        late = time.time() - self._answered > _REFRESH_S
        if self._working or (wanted == self._asked and not late):
            return
        self._working = True
        position = (time.time() - state["current_since"]
                    + copilot.HISTORY_LAG_S)
        threading.Thread(target=self._work, daemon=True, name="copilot",
                         args=(wanted, current, state["played_rows"],
                               self._goal, position)).start()
        self.after(_COLLECT_MS, self._collect)

    def _work(self, wanted: tuple, current: dict, played: list[dict],
              goal: str, position: float) -> None:
        try:
            found = copilot.advise(current, played, goal, position,
                                   self._cues)
        except Exception as e:
            log_warning(f"copilot: no advice: {e}")
            found = []
        self._answer = (wanted, current, found)

    def _collect(self) -> None:
        """Pick up the worker's answer: only this thread touches the window."""
        if self._answer is None:
            self.after(_COLLECT_MS, self._collect)
            return
        answer, self._answer = self._answer, None
        self._show(*answer)

    def _show(self, wanted: tuple, current: dict,
              found: list[copilot.Advice]) -> None:
        self._working = False
        self._asked, self._answered = wanted, time.time()
        if wanted[1] != self._goal:          # changed meanwhile: ask again
            self._ask()
            return
        self.now.configure(text=current.get("title") or "?")
        energy = f"{float(current.get('energy') or 0):.1f}".replace(".", ",")
        words = mood.words(current)
        self.detail.configure(
            text=f"{float(current.get('bpm') or 0):.0f} BPM · "
                 f"{current.get('camelot') or '?'} · énergie {energy}"
                 + (f" · {words}" if words else ""))
        if not found:
            self._say("Rien de sûr pour cette intention.")
            return
        self._clear()
        for number, advice in enumerate(found, 1):
            self._row(number, advice)

    def _row(self, number: int, advice: copilot.Advice) -> None:
        card = ctk.CTkFrame(self.rows, fg_color=COLORS["bg_card"],
                            corner_radius=8)
        card.pack(fill="x", pady=3)
        track = advice.track
        ctk.CTkLabel(card, anchor="w", height=20,
                     text=f"{number}  {track.get('title') or '?'}"[:58],
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=COLORS["text"]).pack(fill="x", padx=10,
                                                     pady=(5, 0))
        ctk.CTkLabel(card, anchor="w", height=17,
                     text=copilot.headline(advice.plan) if advice.plan
                     else "pas de plan sûr : à toi de jouer",
                     font=ctk.CTkFont(size=11),
                     text_color=COLORS["accent"] if advice.plan
                     else COLORS["text_dim"]).pack(fill="x", padx=10)
        ctk.CTkLabel(card, anchor="w", height=16,
                     text=f"parce que : {advice.why}" if advice.why else "",
                     font=ctk.CTkFont(size=10),
                     text_color=COLORS["text_dim"]).pack(fill="x", padx=10,
                                                         pady=(0, 5))

    def _clear(self) -> None:
        for child in self.rows.winfo_children():
            child.destroy()

    def _say(self, text: str) -> None:
        self._clear()
        ctk.CTkLabel(self.rows, text=text, wraplength=400,
                     text_color=COLORS["text_dim"]).pack(pady=24)
