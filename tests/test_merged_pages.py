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
