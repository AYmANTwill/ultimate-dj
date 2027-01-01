"""Record lives in Live, Analyze lives in Library: nothing was lost."""
import json
import tkinter as tk

import pytest


@pytest.fixture(scope="module")
def root():
    import customtkinter as ctk
    try:
        window = ctk.CTk()
    except tk.TclError as e:
        pytest.skip(f"no display: {e}")
    window.withdraw()
    yield window
    window.destroy()


opened = []


@pytest.fixture
def live(root, monkeypatch, tmp_path):
    from app.ui import live as page, recorder

    class FakeTracks:
        def __init__(self, poll_interval):
            pass

        def start(self, on_track):
            on_track({"pos": 1, "artist": "A", "title": "T"})
            return True

        def stop(self, save):
            return {"name": "Set", "started_at": "2026-12-31T20:00:00Z",
                    "tracks": [{"pos": 1, "artist": "A", "title": "T"}]}

    class FakeMidi:
        port_name = "FLX4"

        def start(self, on_event):
            on_event({"kind": "cc", "ch": 6, "num": 31, "val": 3,
                      "raw": [182, 31, 3], "t": 0.1})
            return True

        def stop(self):
            return [{"kind": "cc", "ch": 6, "num": 31, "val": 3,
                     "raw": [182, 31, 3], "t": 0.1}]

    class FakeDialog:
        result = {"folder": str(tmp_path), "name": "Rave"}

        def __init__(self, *args, **kwargs):
            pass

    monkeypatch.setattr(recorder, "SetRecorder", FakeTracks)
    monkeypatch.setattr(recorder.mr, "MidiRecorder", FakeMidi)
    monkeypatch.setattr(recorder.mr, "available", lambda: True)
    monkeypatch.setattr(recorder.mr, "find_controller", lambda: "FLX4")
    monkeypatch.setattr(recorder, "_SaveDialog", FakeDialog)
    monkeypatch.setattr(recorder, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(page.debrief_dialog, "open_after",
                        lambda *args: opened.append(args))
    opened.clear()
    settings = {}
    monkeypatch.setattr(recorder, "load_config", lambda: dict(settings))
    monkeypatch.setattr(recorder, "save_config", settings.update)
    monkeypatch.setattr(page.commentary, "microphones", lambda: ["Buds"])
    monkeypatch.setattr(recorder, "_remember_folder", lambda folder: None)
    widget = page.LivePage(root)
    monkeypatch.setattr(widget, "wait_window", lambda dialog: None)
    monkeypatch.setattr(widget.session, "start", lambda: None)
    monkeypatch.setattr(widget.session, "is_running", lambda: True)
    yield widget
    widget.destroy()


def test_recording_from_live_saves_tracks_and_gestures(live, root, tmp_path):
    live._toggle_recording()
    root.update()
    assert live.recording.is_running()
    live._render_recording()
    assert "1 morceaux · 1 gestes" in live.rec_status.cget("text")
    assert len(live._gesture_labels) == 1
    live._toggle_recording()
    assert not live.recording.is_running()
    saved = list(tmp_path.glob("*.json"))
    assert len(saved) == 1 and "2026-12-31" in saved[0].name
    doc = json.loads(saved[0].read_text(encoding="utf8"))
    assert len(doc["tracks"]) == 1 and doc["gestures"][0]["ctrl"]


class _FakeVoice:
    level, heard = 0.5, True

    def __init__(self, device):
        self.device = device

    def start(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"voice")
        self.path = path
        return self.device == "Buds"

    def stop(self):
        return self.path


def test_the_voice_is_off_until_asked(live, tmp_path):
    live._toggle_recording()
    assert live.recording.voice_state() == ""
    live._toggle_recording()
    assert not list(tmp_path.rglob("*.flac"))


def test_the_voice_is_saved_beside_the_set(live, monkeypatch, tmp_path):
    from app.engine import commentary
    monkeypatch.setattr(commentary, "VoiceRecorder", _FakeVoice)
    later = []
    monkeypatch.setattr(commentary, "write_later", later.append)
    live.mic_menu.set("Buds")
    live.voice_switch.select()
    live._set_voice()
    live._toggle_recording()
    live._render_recording()
    assert "voix ●" in live.rec_status.cget("text")
    live._toggle_recording()
    saved = next(tmp_path.glob("*.json"))
    doc = json.loads(saved.read_text(encoding="utf8"))
    assert doc["voice"]["file"] == saved.with_suffix(".flac").name
    assert saved.with_suffix(".flac").read_bytes() == b"voice"
    assert later == [saved]
    assert not list((tmp_path / "data").rglob("*.flac"))


def test_a_missing_microphone_is_said_and_the_set_goes_on(live, monkeypatch):
    from app.engine import commentary
    monkeypatch.setattr(commentary, "VoiceRecorder", _FakeVoice)
    live.voice_switch.select()
    live._set_voice()
    live._toggle_recording()
    assert live.recording.is_running()
    assert "micro absent" in live.recording.voice_state()
    live._toggle_recording()


def test_questions_follow_a_saved_set(live, tmp_path):
    live._toggle_recording()
    live._toggle_recording()
    assert [args[1] for args in opened] == list(tmp_path.glob("*.json"))


def test_answers_are_kept_in_the_set(root, tmp_path):
    from app.engine.debrief import Question
    from app.ui.debrief_dialog import DebriefDialog
    saved = tmp_path / "Set.json"
    saved.write_text(json.dumps({"tracks": [1], "gestures": []}), "utf8")
    asked = [Question(t, "jumps", "A", f"Pourquoi à {t} ?", 1.0)
             for t in (10.0, 20.0)]
    dialog = DebriefDialog(root, saved, asked)
    dialog.fields[1].insert(0, "pour tendre")
    dialog._keep()
    doc = json.loads(saved.read_text(encoding="utf8"))
    assert doc["tracks"] == [1]
    assert [(a["t"], a["answer"]) for a in doc["answers"]] == [
        (20.0, "pour tendre")]
    assert not list(tmp_path.glob("*.tmp"))


def test_library_switches_to_analysis_and_back(root, monkeypatch):
    from app.ui import library as page
    monkeypatch.setattr(page.LibraryPage, "_refresh", lambda self: None)
    widget = page.LibraryPage(root)
    assert widget._analysis is None                  # built on demand
    widget.show_view("Analyser")
    panel = widget._analysis
    assert panel.winfo_manager() == "pack"
    assert widget.table.winfo_manager() == ""
    assert {"file_btn", "folder_btn", "stop_btn", "pause_btn"} <= set(
        vars(panel))
    widget.show_view("Morceaux")
    assert panel.winfo_manager() == ""
    assert widget.table.winfo_manager() == "pack"
    widget.show_view("Analyser")
    assert widget._analysis is panel                 # a running scan survives
    widget.destroy()
