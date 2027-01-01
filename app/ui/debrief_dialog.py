"""After a recorded set: a few questions about the moves whose reason the
controller cannot tell, and room for the DJ's answers. Answers are kept in
the set's own file, under "answers"."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import customtkinter as ctk

from app.config import COLORS
from app.engine import debrief
from app.logger import log_warning
from app.ui.helpers import center_modal


def open_after(page: ctk.CTkFrame, saved: Path) -> None:
    """Look for questions without freezing the page, then ask them."""
    found: list[list[debrief.Question]] = []

    def search() -> None:
        try:
            recording = json.loads(saved.read_text(encoding="utf-8"))
            found.append(debrief.of_recording(recording))
        except Exception as e:
            log_warning(f"debrief: no questions for {saved.name}: {e}")
            found.append([])

    def wait() -> None:
        if not page.winfo_exists():
            return
        if not found:
            page.after(200, wait)
        elif found[0]:
            DebriefDialog(page, saved, found[0])

    threading.Thread(target=search, daemon=True, name="debrief").start()
    page.after(200, wait)


def store_answers(saved: Path, answers: list[dict]) -> None:
    """Add the answers to the set, never leaving a half-written file."""
    recording = json.loads(saved.read_text(encoding="utf-8"))
    draft = saved.with_suffix(".tmp")
    draft.write_text(json.dumps({**recording, "answers": answers},
                                ensure_ascii=False, separators=(",", ":")),
                     encoding="utf-8")
    os.replace(draft, saved)


class DebriefDialog(ctk.CTkToplevel):
    def __init__(self, parent, saved: Path,
                 asked: list[debrief.Question]) -> None:
        super().__init__(parent)
        self._saved, self._asked = saved, asked
        self.title("Ton set")
        self.configure(fg_color=COLORS["bg_dark"])
        ctk.CTkLabel(self, text="Pourquoi as-tu fait ça ?",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=COLORS["text"]).pack(anchor="w", padx=20,
                                                     pady=(18, 2))
        ctk.CTkLabel(self, text="Quelques mots suffisent. Laisse vide si tu "
                     "ne sais plus.", font=ctk.CTkFont(size=11),
                     text_color=COLORS["text_dim"]).pack(anchor="w", padx=20)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=20, pady=(6, 16))
        ctk.CTkButton(buttons, text="Plus tard", width=110,
                      fg_color=COLORS["bg_input"],
                      command=self.destroy).pack(side="left")
        ctk.CTkButton(buttons, text="Garder mes réponses", width=170,
                      fg_color=COLORS["accent"],
                      command=self._keep).pack(side="right")
        self._problem = ctk.CTkLabel(buttons, text="",
                                     text_color=COLORS["error"])
        self._problem.pack(side="right", padx=10)
        rows = ctk.CTkScrollableFrame(self, fg_color="transparent")
        rows.pack(fill="both", expand=True, padx=12, pady=(8, 0))
        self.fields: list[ctk.CTkEntry] = []
        for question in asked:
            ctk.CTkLabel(rows, text=question.text, anchor="w", justify="left",
                         wraplength=560, text_color=COLORS["text"]).pack(
                fill="x", padx=8, pady=(8, 2))
            field = ctk.CTkEntry(rows, fg_color=COLORS["bg_input"],
                                 placeholder_text="Parce que…")
            field.pack(fill="x", padx=8)
            self.fields.append(field)
        self.transient(parent)
        center_modal(self, parent, rel_w=0.55, rel_h=0.7, min_w=640,
                     min_h=420, max_w=820, max_h=680)

    def _keep(self) -> None:
        answers = [{"t": q.t, "kind": q.kind, "title": q.title,
                    "question": q.text, "answer": field.get().strip()}
                   for q, field in zip(self._asked, self.fields)
                   if field.get().strip()]
        try:
            if answers:
                store_answers(self._saved, answers)
        except (OSError, ValueError) as e:
            self._problem.configure(text=f"Non enregistré : {e}")
            return
        self.destroy()
