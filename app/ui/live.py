"""Live page — follow the set being played in Rekordbox: what is on, what to
play next, and, on demand, a full recording of the set (tracks + gestures).

The page only renders snapshots; polling happens in engine threads."""
from __future__ import annotations

import customtkinter as ctk

from app.config import COLORS
from app.engine.follower import Follower
from app.engine.live import LiveSession
from app.logger import log_warning
from app.engine import commentary
from app.ui import debrief_dialog
from app.ui.copilot_window import CopilotWindow
from app.ui.recorder import Recording, remember_voice, voice_settings

_REFRESH_MS = 1000
_DEFAULT_MICROPHONE = "Micro par défaut"


class LivePage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self.session = LiveSession()
        self._follower = Follower()
        self.recording = Recording(self, self._follower)
        self._last_render = None
        self._gesture_labels: dict[str, ctk.CTkLabel] = {}

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkLabel(head, text="🔴 MODE LIVE",
                     font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=COLORS["accent"]).pack(side="left")
        self.btn = ctk.CTkButton(head, text="▶ Démarrer la session",
                                 width=190, fg_color=COLORS["accent"],
                                 command=self._toggle)
        self.btn.pack(side="right")
        self.rec_btn = ctk.CTkButton(
            head, text="● Enregistrer le set", width=170,
            fg_color=COLORS["bg_card"], hover_color=COLORS["error"],
            text_color=COLORS["text"], command=self._toggle_recording)
        self.rec_btn.pack(side="right", padx=(0, 8))
        ctk.CTkButton(
            head, text="Petite fenêtre", width=120,
            fg_color=COLORS["bg_card"], hover_color=COLORS["accent"],
            text_color=COLORS["text"], command=self.open_copilot).pack(
            side="right", padx=(0, 8))
        self._copilot = None
        self._build_voice(head)

        lines = ctk.CTkFrame(self, fg_color="transparent")
        lines.pack(fill="x", padx=18, pady=(0, 6))
        self.status = ctk.CTkLabel(
            lines, text="Prêt — lance Rekordbox et joue.", anchor="w",
            font=ctk.CTkFont(size=11), text_color=COLORS["text_dim"])
        self.status.pack(side="left")
        self.rec_status = ctk.CTkLabel(
            lines, text="", anchor="e", font=ctk.CTkFont(size=11),
            text_color=COLORS["text_dim"])
        self.rec_status.pack(side="right")

        self._title(self, "EN LECTURE").pack(anchor="w", padx=18)
        self.now = ctk.CTkLabel(self, text="—",
                                font=ctk.CTkFont(size=18, weight="bold"),
                                text_color=COLORS["text"], anchor="w")
        self.now.pack(fill="x", padx=18, pady=(0, 8))

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.body.grid_columnconfigure(0, weight=3)
        self.body.grid_columnconfigure(1, weight=2)
        self.body.grid_rowconfigure(1, weight=1)

        self._title(self.body, "À JOUER ENSUITE (IA)").grid(
            row=0, column=0, sticky="w")
        self.sugg_frame = ctk.CTkScrollableFrame(
            self.body, fg_color=COLORS["bg_card"], corner_radius=8)
        self.sugg_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 8))

        self._title(self.body, "SET EN COURS").grid(
            row=0, column=1, sticky="w")
        self.timeline = ctk.CTkTextbox(
            self.body, fg_color=COLORS["bg_card"],
            text_color=COLORS["text"],
            font=ctk.CTkFont(size=11), wrap="none")
        self.timeline.grid(row=1, column=1, sticky="nsew")
        self.timeline.configure(state="disabled")

        # Shown while recording only: the other columns take the room back.
        self.gest_title = self._title(self.body, "GESTES CAPTÉS (contrôleur)")
        self.gest_frame = ctk.CTkScrollableFrame(
            self.body, fg_color=COLORS["bg_card"], corner_radius=8)

        self.after(_REFRESH_MS, self._tick)

    def _build_voice(self, head):
        """Spoken comments: off until the DJ asks for them."""
        wanted, microphone = voice_settings()
        try:
            names = commentary.microphones()
        except Exception as e:
            log_warning(f"live page: microphones: {e}")
            names = []
        self.mic_menu = ctk.CTkOptionMenu(
            head, values=[_DEFAULT_MICROPHONE, *names], width=190,
            fg_color=COLORS["bg_card"], button_color=COLORS["bg_card"],
            text_color=COLORS["text"], command=lambda _name: self._set_voice())
        self.mic_menu.set(microphone or _DEFAULT_MICROPHONE)
        self.voice_switch = ctk.CTkSwitch(
            head, text="Ma voix", text_color=COLORS["text"],
            progress_color=COLORS["accent"], command=self._set_voice)
        if wanted:
            self.voice_switch.select()
            self.mic_menu.pack(side="right", padx=(0, 12))
        self.voice_switch.pack(side="right", padx=(0, 8))

    def _set_voice(self):
        wanted = bool(self.voice_switch.get())
        name = self.mic_menu.get()
        remember_voice(wanted, "" if name == _DEFAULT_MICROPHONE else name)
        if wanted and not self.mic_menu.winfo_manager():
            self.mic_menu.pack(side="right", padx=(0, 12),
                               before=self.voice_switch)
        elif not wanted:
            self.mic_menu.pack_forget()

    @staticmethod
    def _title(parent, text: str) -> ctk.CTkLabel:
        return ctk.CTkLabel(parent, text=text,
                            font=ctk.CTkFont(size=10, weight="bold"),
                            text_color=COLORS["text_dim"])

    # ── Actions ─────────────────────────────────────────────────

    def open_copilot(self):
        """The window to keep beside Rekordbox; one at a time."""
        if self._copilot is None or not self._copilot.winfo_exists():
            self._copilot = CopilotWindow(self, self.session, self._follower)
            self._copilot.bind("<Destroy>", self._copilot_closed)
        self._copilot.lift()
        if not self.recording.is_running():
            self._follower.start()
        if not self.session.is_running():
            self._toggle()

    def _copilot_closed(self, event):
        if event.widget is self._copilot:
            self._follower.release()

    def _toggle(self):
        if self.session.is_running():
            self.session.stop()
            self.btn.configure(text="▶ Démarrer la session",
                               fg_color=COLORS["accent"])
            self.status.configure(text="Session arrêtée.")
        else:
            self.session.start()
            self.btn.configure(text="⏹ Arrêter la session",
                               fg_color=COLORS["error"])
            self.status.configure(
                text="Détection en cours (~1 min de latence Rekordbox)…")

    def _toggle_recording(self):
        if self.recording.is_running():
            self._stop_recording()
            return
        what = self.recording.start()
        if not what:
            self.rec_status.configure(
                text="Impossible d'enregistrer (Rekordbox ouvert ?).",
                text_color=COLORS["warning"])
            return
        if not self.session.is_running():
            self._toggle()
        self._recording_what = what
        for label in self._gesture_labels.values():
            label.destroy()
        self._gesture_labels = {}
        self.rec_btn.configure(text="■ Arrêter & sauver",
                               fg_color=COLORS["error"])
        self.body.grid_columnconfigure(2, weight=1)
        self.gest_title.grid(row=0, column=2, sticky="w", padx=(8, 0))
        self.gest_frame.grid(row=1, column=2, sticky="nsew", padx=(8, 0))

    def _stop_recording(self):
        message, colour = self.recording.stop_and_save()
        self.rec_btn.configure(text="● Enregistrer le set",
                               fg_color=COLORS["bg_card"])
        self.rec_status.configure(text=message, text_color=COLORS[colour])
        if self._copilot is not None and self._copilot.winfo_exists():
            self._follower.start()           # the window listens again
        self.gest_title.grid_forget()
        self.gest_frame.grid_forget()
        self.body.grid_columnconfigure(2, weight=0)
        if self.recording.saved:
            debrief_dialog.open_after(self, self.recording.saved)

    # ── Rendering loop ──────────────────────────────────────────

    def _tick(self):
        try:
            if self.session.is_running() or self._last_render is None:
                snap = self.session.snapshot()
                if snap != self._last_render:
                    self._render(snap)
                    self._last_render = snap
            if self.recording.is_running():
                self._render_recording()
        except Exception as e:
            log_warning(f"live page: {e}")
        self.after(_REFRESH_MS, self._tick)

    def _render_recording(self):
        minutes, seconds = divmod(int(self.recording.elapsed()), 60)
        voice = self.recording.voice_state()
        self.rec_status.configure(
            text=f"● {minutes}:{seconds:02d} — {self._recording_what} · "
                 f"{len(self.recording.tracks)} morceaux · "
                 f"{sum(self.recording.controls.values())} gestes"
                 + (f" · {voice}" if voice else ""),
            text_color=COLORS["success"])
        for name, count in sorted(self.recording.controls.items(),
                                  key=lambda item: -item[1]):
            text = f"{name}  ×{count}"
            if name in self._gesture_labels:
                self._gesture_labels[name].configure(text=text)
            else:
                label = ctk.CTkLabel(self.gest_frame, text=text, anchor="w",
                                     font=ctk.CTkFont(size=12),
                                     text_color=COLORS["text"])
                label.pack(fill="x", padx=6, pady=1)
                self._gesture_labels[name] = label

    def _render(self, snap: dict):
        if snap.get("error"):
            self.status.configure(text=f"⚠ {snap['error']}",
                                  text_color=COLORS["warning"])
        elif snap.get("active"):
            n = len(snap.get("played") or [])
            self.status.configure(
                text=f"{snap.get('history') or 'session'} · {n} joués",
                text_color=COLORS["success"])
        self.now.configure(text=snap.get("current") or "—")

        for w in self.sugg_frame.winfo_children():
            w.destroy()
        played = snap.get("played") or []
        if played and not any(p.get("matched") for p in played):
            ctk.CTkLabel(
                self.sugg_frame, justify="left", wraplength=380,
                text="Aucun morceau de ce set n'est dans ta bibliothèque. "
                     "Ajoute son dossier dans Paramètres > Chemins, puis "
                     "lance Sync Library.",
                text_color=COLORS["warning"]).pack(padx=10, pady=12)
        for i, s in enumerate(snap.get("suggestions") or [], 1):
            row = ctk.CTkFrame(self.sugg_frame, fg_color="transparent")
            row.pack(fill="x", padx=6, pady=2)
            ctk.CTkLabel(row, text=f"{i:2d}", width=24,
                         font=ctk.CTkFont(size=11),
                         text_color=COLORS["text_dim"]).pack(side="left")
            names = ctk.CTkFrame(row, fg_color="transparent")
            names.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(names, text=s["title"][:52], anchor="w", height=18,
                         font=ctk.CTkFont(size=12),
                         text_color=COLORS["text"]).pack(fill="x")
            if s.get("why"):
                ctk.CTkLabel(names, text=s["why"], anchor="w", height=14,
                             font=ctk.CTkFont(size=10),
                             text_color=COLORS["text_dim"]).pack(fill="x")
            ctk.CTkLabel(
                row,
                text=f"{s['bpm']:.0f} · {s['camelot']} · {s['score']:.0f}",
                font=ctk.CTkFont(size=11),
                text_color=COLORS["accent"]).pack(side="right")

        self.timeline.configure(state="normal")
        self.timeline.delete("1.0", "end")
        for i, p in enumerate(snap.get("played") or [], 1):
            mark = "" if p.get("matched") else "  (hors bibliothèque)"
            self.timeline.insert("end", f"{i:2d}. {p['title']}{mark}\n")
        self.timeline.configure(state="disabled")
