"""Beat grids: the doubtful ones are named, the corrected ones are taken."""
import json

import numpy as np
import pytest
import soundfile as sf

from app.engine import copilot, grids, library, planner, rehearsal
from app.engine import rekordbox_bridge, segmentation

BPM, RATE = 140, 22050
BEAT = 60 / BPM


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(grids, "_STAMP", tmp_path / "stamp.txt")
    db = library.sqlite3.connect(tmp_path / "lib.db")
    db.row_factory = library.sqlite3.Row
    library.init_schema(db)
    yield db
    db.close()


def _add(conn, folder, shift=0.0, name="a"):
    """Kicks `shift` seconds after the beats the grid announces."""
    t = np.arange(round(48 * BEAT * RATE)) / RATE
    since = (t - shift) % BEAT
    y = (0.6 * np.sin(2 * np.pi * 60 * since) * np.exp(-since * 18)
         + 0.25 * np.sin(2 * np.pi * 900 * since) * np.exp(-since * 90))
    path = str(folder / f"{name}.wav")
    sf.write(path, y.astype(np.float32), RATE, subtype="PCM_16")
    library.upsert_track(conn, {
        "path": path, "title": name, "bpm": BPM, "key": "Am", "camelot": "8A",
        "energy": 5, "duration": 48 * BEAT, "key_confidence": 1,
        "beat_grid": [[0.0, BPM, 1]], "sections": [
            {"start": 0.0, "end": 48 * BEAT, "label": "drop", "bars": 12,
             "energy": 1.0}]})
    return path


def _row(conn, path):
    return dict(conn.execute("SELECT * FROM tracks WHERE path = ?",
                             (path,)).fetchone())


def test_only_a_grid_that_misses_the_kick_is_suspect(conn, tmp_path):
    good = _add(conn, tmp_path, 0.0, "good")
    bad = _add(conn, tmp_path, BEAT / 2, "bad")
    grids.measure_all(conn)
    assert not grids.is_suspect(_row(conn, good))
    assert grids.is_suspect(_row(conn, bad))
    assert not grids.is_suspect({"grid_gap": None})       # never judged


def test_a_new_grid_forgets_the_old_judgement(conn, tmp_path):
    path = _add(conn, tmp_path, BEAT / 2)
    grids.measure_all(conn)
    row = {**_row(conn, path), "sections": None, "drops": None}
    library.upsert_track(conn, {**row, "beat_grid": [[0.0, BPM, 1]]})
    assert grids.is_suspect(_row(conn, path))             # the same grid
    library.upsert_track(conn, {**row, "beat_grid": [[0.2, BPM, 1]]})
    assert _row(conn, path)["grid_gap"] is None


def test_an_unreadable_file_is_not_judged(conn, tmp_path):
    path = _add(conn, tmp_path)
    open(path, "wb").close()
    assert grids.gap(_row(conn, path)) is None


def test_a_grid_corrected_in_rekordbox_is_taken_once(conn, tmp_path,
                                                     monkeypatch):
    path = _add(conn, tmp_path, BEAT / 2)
    grids.measure_all(conn)
    assert grids.is_suspect(_row(conn, path))
    right = [[BEAT / 2, BPM, 1]]
    asked, cut = [], []
    monkeypatch.setattr(rekordbox_bridge, "analysed_after",
                        lambda p, since: asked.append(since) or since == 0.0)
    monkeypatch.setattr(rekordbox_bridge, "beat_grid", lambda p: right)

    def structure(p, grid=None, bpm=0.0):
        cut.append(grid)
        part = {"start": BEAT / 2, "end": 48 * BEAT, "label": "drop",
                "bars": 11, "energy": 1.0}
        return {"intro_end": 0.0, "outro_start": 0.0, "drops": [],
                "sections": [part], "grid": grid, "levels": None}
    monkeypatch.setattr(segmentation, "detect_structure", structure)
    before = open(path, "rb").read()
    assert grids.follow_rekordbox(conn) == 1
    row = _row(conn, path)
    assert json.loads(row["beat_grid"]) == right and cut == [right]
    assert not grids.is_suspect(row)                      # the warning goes
    assert open(path, "rb").read() == before
    assert grids.follow_rekordbox(conn) == 0
    assert asked[0] == 0.0 and asked[1] > 0               # only news are read


def test_a_failed_reading_keeps_the_old_description(conn, tmp_path,
                                                    monkeypatch):
    path = _add(conn, tmp_path)
    monkeypatch.setattr(rekordbox_bridge, "analysed_after", lambda *a: True)
    monkeypatch.setattr(rekordbox_bridge, "beat_grid",
                        lambda p: [[0.1, BPM, 1]])
    monkeypatch.setattr(segmentation, "detect_structure", lambda *a, **k: {
        "sections": [], "grid": [[0.1, BPM, 1]]})
    assert grids.follow_rekordbox(conn) == 0
    assert json.loads(_row(conn, path)["beat_grid"]) == [[0.0, BPM, 1]]


def test_a_suspect_track_is_announced_and_left_out_of_a_set(monkeypatch):
    plan = planner.Plan("échange de basses", 100.0, 10.0, 16,
                        planner.bridge(120, 120), "drop", 80.0, "élan", ())
    found = [({"path": "/bad", "title": "bad", "bpm": 120.0, "energy": 5.0,
               "why": "même tempo", "grid_gap": 0.5}, 90),
             ({"path": "/ok", "title": "ok", "bpm": 120.0, "energy": 5.0,
               "why": "même tempo"}, 80)]
    monkeypatch.setattr(library, "find_transitions", lambda *a, **k: found)
    monkeypatch.setattr(library, "get_connection", lambda: None)
    monkeypatch.setattr(planner, "every_plan", lambda *a: [plan])
    now = {"path": "/now", "title": "now", "bpm": 120.0, "energy": 5.0}
    advice = copilot.advise(now, [], position=0.0)
    assert grids.WARNING in advice[0].why
    assert grids.WARNING not in advice[1].why
    titles = [p.track["title"] for p in rehearsal.prepare(now, 3)]
    assert titles == ["now", "ok"]
