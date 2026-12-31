"""Cue buttons on a real deck widget."""
import tkinter as tk

import pytest

from app.engine import player

TRACK = {"path": "/x.wav", "title": "x", "duration": 100.0,
         "cue_points": None, "sections":
         '[{"start":0,"end":20,"label":"intro"},'
         '{"start":20,"end":60,"label":"drop"},'
         '{"start":60,"end":70,"label":"break"},'
         '{"start":70,"end":100,"label":"drop"}]'}


@pytest.fixture(scope="module")
def root():
    """One window for the module: Tk dislikes being restarted."""
    import customtkinter as ctk
    try:
        window = ctk.CTk()
    except tk.TclError as e:
        pytest.skip(f"no display: {e}")
    window.withdraw()
    yield window
    window.destroy()


@pytest.fixture
def deck(root, monkeypatch):
    from app.ui.deck import DeckWidget
    at = {"now": 0.0, "jumps": []}
    monkeypatch.setattr(player, "load", lambda deck, path: True)
    monkeypatch.setattr(player, "position", lambda deck: at["now"])
    monkeypatch.setattr(player, "play", lambda deck, path, start_seconds=None:
                        at["jumps"].append(start_seconds))
    saved = []
    widget = DeckWidget(root, on_cues_changed=saved.append)
    widget.pack()
    widget.load_track(TRACK)
    yield widget, at, saved
    widget.destroy()


def _buttons(deck):
    return [child for chip in deck.cue_strip.winfo_children()
            for child in chip.winfo_children() if child.cget("text") != "×"
            and hasattr(child, "invoke")]


def test_each_cue_gets_a_button_that_jumps_there(deck):
    widget, at, saved = deck
    for second in (75.0, 25.0, 30.0):
        at["now"] = second
        widget._add_cue()
    assert [b.cget("text") for b in _buttons(widget)] == [
        "1  DROP 1  0:25", "2  DROP 1 (2)  0:30", "3  DROP 2  1:15"]
    _buttons(widget)[2].invoke()
    assert at["jumps"] == [75.0]
    assert [c["position"] for c in saved[-1]] == [25.0, 30.0, 75.0]


def test_deleting_a_cue_updates_buttons_and_storage(deck):
    widget, at, saved = deck
    for second in (5.0, 65.0):
        at["now"] = second
        widget._add_cue()
    widget._delete_cue(widget._cues[0])
    assert [b.cget("text") for b in _buttons(widget)] == ["1  BREAK  1:05"]
    assert len(saved[-1]) == 1


def test_cues_sit_above_the_transport_row(deck):
    widget, _, _ = deck
    order = widget.pack_slaves()
    assert order.index(widget.cue_strip) == 1        # right under the canvas
