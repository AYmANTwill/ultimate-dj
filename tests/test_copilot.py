"""The small window beside Rekordbox."""
import time
import tkinter as tk

import pytest

from app.engine import copilot, planner


def _plan(**changes):
    plan = planner.Plan("échange de basses", 102.0, 41.0, 16,
                        planner.bridge(140, 140), "drop", 80.0, "élan", ())
    return plan._replace(**changes)


def test_the_headline_says_where_and_how():
    assert copilot.headline(_plan()) == (
        "sortir à 1:42 · entrer à 0:41 (drop) · échange de basses")
    assert copilot.headline(_plan(technique=planner.HOLD_LOOP, cue=2)) == (
        "boucler à 1:42 · entrer au hot cue 2 (drop) · boucle jusqu'au drop")
    assert copilot.headline(_plan(technique=planner.READY_LOOP, cue=1)
                            ).startswith("lancer B à 1:42 · entrer au hot")
    assert copilot.headline(_plan(), (102.0, 144.0)).startswith(
        "sortir à 1:42 ou 2:24 ·")
    assert copilot.headline(_plan(), (102.0, 144.0), 90.0, 140.0).startswith(
        "sortir à 1:42 (dans 7 mesures) ·")


def test_tracks_with_a_plan_come_first_and_three_is_the_most(monkeypatch):
    found = [({"path": f"/{i}", "why": "w"}, 90 - i) for i in range(12)]
    asked = {}

    def transitions(conn, track, limit, played, goal):
        asked.update(goal=goal, played=played)
        return found
    monkeypatch.setattr("app.engine.library.find_transitions", transitions)
    monkeypatch.setattr("app.engine.library.get_connection", lambda: None)
    ways = [_plan(leave_at=t) for t in (144.0, 102.0, 200.0, 260.0)]
    monkeypatch.setattr(planner, "every_plan", lambda a, b, *rest: [
        *ways, _plan(leave_at=50.0, enter_at=9.0)]
        if b["path"] in ("/2", "/5") else [])
    advice = copilot.advise({"path": "/now"}, [{"path": "/x"}], "rest")
    assert [a.track["path"] for a in advice] == ["/2", "/5", "/0"]
    assert advice[2].plan is None
    assert advice[0].exits == (102.0, 144.0, 200.0)     # soonest first
    assert asked == {"goal": "rest", "played": [{"path": "/x"}]}


@pytest.mark.parametrize("goal, first", [
    ("lift", "/up"), ("rest", "/down"), ("end", "/down"), ("hold", "/near")])
def test_a_track_that_goes_against_the_goal_comes_last(monkeypatch, goal,
                                                       first):
    found = [({"path": "/up", "energy": 9.0}, 99),
             ({"path": "/down", "energy": 1.0}, 98),
             ({"path": "/near", "energy": 5.0}, 97)]
    if goal == "lift":
        found.reverse()
        found[0][0]["energy"] = 4.5
    monkeypatch.setattr("app.engine.library.find_transitions",
                        lambda *a, **k: found)
    monkeypatch.setattr("app.engine.library.get_connection", lambda: None)
    monkeypatch.setattr(planner, "every_plan", lambda *a: [_plan()])
    advice = copilot.advise({"path": "/now", "energy": 5.0}, [], goal)
    assert advice[0].track["path"] == first
    assert len(advice) == 3             # still shown when nothing else is left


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
def window(root, monkeypatch):
    from app.ui import copilot_window as page

    class Session:
        state = {"current_row": None}

        def snapshot(self):
            return dict(self.state)
    asked = []

    def advise(current, played, goal, since, cues, position=None):
        asked.append((current["path"], goal, since, position))
        return [copilot.Advice({"title": "Next"}, 80.0, "même tempo", _plan())]
    monkeypatch.setattr(page.copilot, "advise", advise)
    monkeypatch.setattr(page.rekordbox_bridge, "hot_cues", lambda: {})
    session = Session()

    class Follower:
        found = None

        def place(self, path, arrivals, cues):
            return self.found
    session.follower = Follower()
    shown = page.CopilotWindow(root, session, session.follower)
    shown.withdraw()
    yield shown, session, asked
    shown.destroy()


def _texts(widget):
    """Everything written inside, labels one after the other."""
    import customtkinter as ctk
    if isinstance(widget, ctk.CTkLabel):
        return widget.cget("text")
    return " | ".join(filter(None, map(_texts, widget.winfo_children())))


def _until(window, ready):
    end = time.time() + 5
    while not ready() and time.time() < end:
        window.update()
        time.sleep(0.01)
    assert ready()


def test_it_follows_the_track_and_the_wish(window):
    shown, session, asked = window
    session.state = {"current_row": {"path": "/a", "title": "Now", "bpm": 140},
                     "current_since": time.time() - 30, "played_rows": []}
    _until(shown, lambda: "Next" in _texts(shown.rows))
    assert shown.now.cget("text") == "Now"
    assert "même tempo" in _texts(shown.rows)
    assert asked[0][:2] == ("/a", "hold") and 29 < asked[0][2] < 37
    shown.choose("rest")
    _until(shown, lambda: asked[-1][1] == "rest")


def test_it_says_when_it_does_not_know_the_track(window):
    shown, session, _ = window
    session.state = {"current_row": None, "on_air": "Mystery"}
    _until(shown, lambda: shown.now.cget("text") == "Mystery")
    assert "pas dans ta bibliothèque" in _texts(shown.rows)


def test_the_controller_gives_the_place_unless_in_doubt(window):
    from app.engine.set_story import Place
    shown, session, asked = window
    session.follower.found = Place("/a", 1, 65.0, "drop", False, True, True)
    session.state = {"current_row": {"path": "/a", "title": "Now", "bpm": 140},
                     "current_since": time.time(), "played_rows": []}
    _until(shown, lambda: "à 1:05 (drop)" in shown.detail.cget("text"))
    assert asked[-1][3] == 65.0
    assert "mesures)" in _texts(shown.rows)
    session.follower.found = Place("/a", 1, 65.0, "drop", True, True, False)
    shown.choose("rest")
    _until(shown, lambda: asked[-1][1:] and asked[-1][1] == "rest")
    assert asked[-1][3] is None
