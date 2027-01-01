"""Recording a live set from the Live page: the track sequence (Rekordbox
history) AND every DDJ-FLX4 gesture (MIDI + wake-up SysEx), together, while
the DJ mixes in Rekordbox. Saves a set document to data/recorded_sets/.

UI stays on the Tk thread; the recorders run their own threads and push
updates back via page.after()."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from app.config import COLORS, DATA_DIR, load_config, save_config
from app.engine import commentary
from app.engine import midi_recorder as mr
from app.engine.follower import Follower
from app.engine.set_recorder import SetRecorder, build_set_filename
from app.ui.helpers import center_modal

_FOLDER_KEY = "recorded_sets_folder"
_VOICE_KEY = "record_voice"
_MICROPHONE_KEY = "voice_microphone"


class Recording:
    """One recording for the Live page: the tracks Rekordbox plays and every
    gesture on the controller, until the DJ stops and names the set."""

    def __init__(self, page: ctk.CTkFrame,
                 follower: Follower | None = None) -> None:
        self.page = page
        self._follower = follower
        self.tracks: list[dict] = []
        self.controls: dict[str, int] = {}       # label -> times used
        self._tracks_rec: SetRecorder | None = None
        self._midi: mr.MidiRecorder | None = None
        self._voice: commentary.VoiceRecorder | None = None
        self._voice_offset = 0.0
        self._t0 = 0.0
        self.saved: Path | None = None       # the last set kept

    def is_running(self) -> bool:
        return self._tracks_rec is not None

    def elapsed(self) -> float:
        return time.time() - self._t0 if self.is_running() else 0.0

    def start(self) -> str:
        """Returns what is being recorded, "" when nothing could start."""
        self.tracks, self.controls = [], {}
        self._t0 = time.time()
        recorder = SetRecorder(poll_interval=5.0)
        started = recorder.start(on_track=lambda e: self.page.after(
            0, self.tracks.append, e))
        self._midi = None
        if self._follower:
            self._follower.release()     # one holder at a time
        if mr.available() and mr.find_controller():
            midi = mr.MidiRecorder()
            if midi.start(on_event=self._heard):
                self._midi = midi
        if not started and self._midi is None:
            return ""
        self._tracks_rec = recorder
        self._start_voice()
        return " + ".join(
            (["morceaux"] if started else [])
            + ([f"gestes ({self._midi.port_name})"] if self._midi else [])
            + (["voix"] if self._voice else []))

    def _start_voice(self) -> None:
        self._voice = None
        wanted, microphone = voice_settings()
        if not wanted:
            return
        voice = commentary.VoiceRecorder(microphone)
        draft = DATA_DIR / "recorded_sets" / f"voix-en-cours-{int(self._t0)}.flac"
        if voice.start(draft):
            self._voice, self._voice_offset = voice, time.time() - self._t0

    def voice_state(self) -> str:
        """What the DJ must know about the microphone, "" without voice."""
        if not voice_settings()[0]:
            return ""
        if self._voice is None:
            return "⚠ micro absent, voix non enregistrée"
        if not self._voice.heard:
            return "⚠ parle pour tester le micro"
        return "voix " + "●" * min(5, 1 + int(self._voice.level * 8))

    def _heard(self, ev: dict) -> None:
        if self._follower:
            self._follower.feed(ev)
        self.page.after(0, self._on_gesture, ev)

    def _on_gesture(self, ev: dict) -> None:
        label = mr.label(ev)
        self.controls[label] = self.controls.get(label, 0) + 1

    def stop_and_save(self) -> tuple[str, str]:
        """Ask where to save. Returns (message, colour name)."""
        self.saved = None
        tracks = self._tracks_rec.stop(save=False) if self._tracks_rec else {}
        events = self._midi.stop() if self._midi else []
        duration = round(time.time() - self._t0, 1)
        spoken = self._voice.stop() if self._voice else None
        self._tracks_rec = self._midi = self._voice = None
        doc = {
            "name": tracks.get("name") or "Set",
            "started_at": tracks.get("started_at", ""),
            "duration_s": duration,
            "tracks": tracks.get("tracks", []),
            "gestures": [{**e, "ctrl": mr.label(e)} for e in events],
        }
        controls = len({g["ctrl"] for g in doc["gestures"]})
        summary = (f"{len(doc['tracks'])} morceaux · "
                   f"{len(doc['gestures'])} gestes ({controls} contrôles)")
        dialog = _SaveDialog(self.page, folder=_current_folder(),
                             started_at=doc["started_at"], summary=summary)
        self.page.wait_window(dialog)
        if dialog.result is None:
            if spoken:
                spoken.unlink(missing_ok=True)
            return f"Non sauvegardé — {summary}", "text_dim"
        folder = Path(dialog.result["folder"])
        try:
            folder.mkdir(parents=True, exist_ok=True)
            name = build_set_filename(
                dialog.result["name"], doc["started_at"],
                [p.name for p in folder.glob("*.json")])
            if spoken:
                kept = (folder / name).with_suffix(".flac")
                shutil.move(spoken, kept)
                doc["voice"] = {"file": kept.name,
                                "offset_s": round(self._voice_offset, 2)}
            (folder / name).write_text(
                json.dumps(doc, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8")
        except OSError as e:
            return f"Échec de la sauvegarde : {e}", "error"
        self.saved = folder / name
        if spoken:
            commentary.write_later(self.saved)
        _remember_folder(str(folder))
        return f"■ Sauvé : {summary} → {name}", "success"


def voice_settings() -> tuple[bool, str]:
    """(record the voice, microphone name; "" = the Windows default)"""
    config = load_config()
    return bool(config.get(_VOICE_KEY)), str(config.get(_MICROPHONE_KEY) or "")


def remember_voice(wanted: bool, microphone: str) -> None:
    save_config({**load_config(), _VOICE_KEY: wanted,
                 _MICROPHONE_KEY: microphone})


def _current_folder() -> str:
    try:
        f = (load_config().get(_FOLDER_KEY) or "").strip()
    except Exception:
        f = ""
    return f or str(DATA_DIR / "recorded_sets")


def _remember_folder(folder: str) -> None:
    try:
        cfg = load_config()
        cfg[_FOLDER_KEY] = folder
        save_config(cfg)
    except Exception:
        pass


class _SaveDialog(ctk.CTkToplevel):
    """Confirm-save modal: whether to save, which folder (keep or
    change), and the set name. The date and a numeration suffix are
    appended to the filename automatically, previewed live."""

    def __init__(self, parent, *, folder: str, started_at: str,
                 summary: str):
        super().__init__(parent)
        self.title("Sauvegarder le set")
        self.result: dict | None = None
        self._folder = folder
        self._started_at = started_at
        self.configure(fg_color=COLORS["bg_dark"])

        ctk.CTkLabel(self, text="Sauvegarder ce set ?",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=COLORS["text"]).pack(anchor="w", padx=20,
                                                     pady=(18, 2))
        ctk.CTkLabel(self, text=summary, font=ctk.CTkFont(size=11),
                     text_color=COLORS["text_dim"]).pack(anchor="w", padx=20)

        frow = ctk.CTkFrame(self, fg_color="transparent")
        frow.pack(fill="x", padx=20, pady=(14, 4))
        ctk.CTkLabel(frow, text="Dossier", width=70, anchor="w",
                     text_color=COLORS["text"]).pack(side="left")
        self._folder_val = ctk.CTkLabel(
            frow, text=folder, anchor="w", text_color=COLORS["text_dim"],
            font=ctk.CTkFont(size=11))
        self._folder_val.pack(side="left", fill="x", expand=True, padx=6)
        ctk.CTkButton(frow, text="Changer…", width=90,
                      fg_color=COLORS["bg_input"],
                      hover_color=COLORS["accent"],
                      command=self._change_folder).pack(side="right")

        nrow = ctk.CTkFrame(self, fg_color="transparent")
        nrow.pack(fill="x", padx=20, pady=(6, 2))
        ctk.CTkLabel(nrow, text="Nom", width=70, anchor="w",
                     text_color=COLORS["text"]).pack(side="left")
        self._name = ctk.CTkEntry(
            nrow, placeholder_text="Nom du set (ex. Rap FR)",
            fg_color=COLORS["bg_input"])
        self._name.pack(side="left", fill="x", expand=True, padx=6)
        self._name.bind("<KeyRelease>", lambda _e: self._update_preview())

        self._preview = ctk.CTkLabel(self, text="",
                                     font=ctk.CTkFont(size=11),
                                     text_color=COLORS["accent"])
        self._preview.pack(anchor="w", padx=20, pady=(2, 10))

        brow = ctk.CTkFrame(self, fg_color="transparent")
        brow.pack(fill="x", padx=20, pady=(6, 16), side="bottom")
        ctk.CTkButton(brow, text="✕ Ne pas sauvegarder", width=180,
                      fg_color=COLORS["bg_input"],
                      hover_color=COLORS["error"],
                      command=self._discard).pack(side="left")
        ctk.CTkButton(brow, text="💾 Enregistrer", width=150,
                      fg_color=COLORS["accent"],
                      command=self._save).pack(side="right")

        self._update_preview()
        self.transient(parent)
        center_modal(self, parent, rel_w=0.5, rel_h=0.44,
                     min_w=460, min_h=300, max_w=700, max_h=420)
        self.grab_set()
        self._name.focus_set()

    def _existing(self) -> list[str]:
        try:
            return [p.name for p in Path(self._folder).glob("*.json")]
        except OSError:
            return []

    def _update_preview(self):
        fname = build_set_filename(self._name.get(), self._started_at,
                                   self._existing())
        self._preview.configure(text=f"Fichier : {fname}")

    def _change_folder(self):
        d = filedialog.askdirectory(initialdir=self._folder, parent=self)
        if d:
            self._folder = d
            self._folder_val.configure(text=d)
            self._update_preview()

    def _save(self):
        self.result = {"folder": self._folder,
                       "name": self._name.get().strip()}
        self.destroy()

    def _discard(self):
        self.result = None
        self.destroy()
