"""BPM / key correctness, Rekordbox import, and the read-only audio guarantee."""
import hashlib
import sqlite3
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.config import CAMELOT_KEYS, CAMELOT_MAP, to_camelot
from app.engine import analyzer, beatgrid, library, rekordbox_bridge

SR = 22050
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    library.init_schema(c)
    yield c
    c.close()


def _beat(bpm: float, seconds: int = 60) -> np.ndarray:
    y = np.zeros(SR * seconds, dtype=np.float32)
    t = np.arange(int(SR * 0.08)) / SR
    kick = np.sin(2 * np.pi * 60 * t) * np.exp(-t * 40)
    for start in np.arange(0, seconds - 0.1, 60.0 / bpm):
        i = int(start * SR)
        y[i:i + len(kick)] += kick.astype(np.float32)
    return y


def _add(conn, path, **values):
    row = {"title": Path(path).stem, "bpm": 129.2, "key": "C major",
           "camelot": "8B", "energy": 5, "duration": 200, **values}
    library.upsert_track(conn, {"path": path, **row})


def _row(conn, path):
    return conn.execute("SELECT * FROM tracks WHERE path = ?",
                        (path,)).fetchone()


@pytest.mark.parametrize("bpm", [90.0, 124.0, 127.5, 132.0, 138.0, 158.0])
def test_bpm_is_not_quantised(bpm):
    assert analyzer.detect_bpm(_beat(bpm), SR) == pytest.approx(bpm, abs=0.1)


def test_silence_has_no_bpm_and_no_key():
    silence = np.zeros(SR * 10, dtype=np.float32)
    assert analyzer.detect_bpm(silence, SR) == 0.0
    assert beatgrid.fit(silence, SR) == []
    assert analyzer.detect_key(silence, SR)[0] == "?"


def test_every_detectable_key_has_the_right_camelot_code():
    """Codes derived from the circle of fifths, not copied from the map."""
    for semitone, pitch in enumerate(analyzer._PITCH_NAMES):
        fifths = semitone * 7 % 12
        assert CAMELOT_MAP[f"{pitch} major"] == f"{(fifths + 7) % 12 + 1}B"
        assert CAMELOT_MAP[f"{pitch} minor"] == f"{(fifths + 4) % 12 + 1}A"
    assert len(CAMELOT_KEYS) == 24


@pytest.mark.parametrize("name, code", [
    ("8A", "8A"), ("Am", "8A"), ("F#m", "11A"), ("Ebm", "2A"),
    ("Bb", "6B"), ("A# minor", "3A"), ("", "?"), ("xyz", "?")])
def test_to_camelot(name, code):
    assert to_camelot(name) == code


def test_repair_camelot_fixes_old_rows(conn):
    _add(conn, "/a.mp3", key="A# minor", camelot="?")
    _add(conn, "/b.mp3", key="F# major", camelot="6B")
    _add(conn, "/c.mp3", key="A minor", camelot="8A")
    assert library.repair_camelot(conn) == 2
    assert [_row(conn, p)["camelot"] for p in ("/a.mp3", "/b.mp3", "/c.mp3")
            ] == ["3A", "2B", "8A"]


def test_rekordbox_values_win_and_survive_a_rescan(conn):
    _add(conn, "/a.mp3")
    result = rekordbox_bridge.apply_analysis(conn, [("/a.mp3", 13200, "4A")])
    assert result == {"matched": 1, "updated": 1}
    _add(conn, "/a.mp3", bpm=136.0, key="G major", camelot="9B")
    row = _row(conn, "/a.mp3")
    assert (row["bpm"], row["key"], row["camelot"]) == (132.0, "F minor", "4A")
    again = rekordbox_bridge.apply_analysis(conn, [("/a.mp3", 13200, "4A")])
    assert again["updated"] == 0


def test_rekordbox_import_respects_lock_and_missing_values(conn):
    _add(conn, "/locked.mp3")
    library.override_bpm(conn, "/locked.mp3", 174.0, lock=True)
    _add(conn, "/no_key.mp3")
    _add(conn, "/no_bpm.mp3")
    _add(conn, "/corpus.mp3", source="training")
    rekordbox_bridge.apply_analysis(conn, [
        ("/locked.mp3", 13200, "4A"), ("/no_key.mp3", 12800, None),
        ("/no_bpm.mp3", 0, "4A"), ("/corpus.mp3", 13200, "4A")])
    assert _row(conn, "/locked.mp3")["bpm"] == 174.0
    assert _row(conn, "/no_key.mp3")["bpm"] == 128.0
    assert _row(conn, "/no_key.mp3")["camelot"] == "8B"
    assert _row(conn, "/no_bpm.mp3")["bpm"] == 129.2
    assert _row(conn, "/corpus.mp3")["bpm"] == 129.2


def test_home_counters_ignore_corpus_and_lookalikes(conn):
    _add(conn, "/x/Song.mp3", title="Song")
    _add(conn, "/y/01 - Song.mp3", title="01 - Song")
    _add(conn, "/z/Other.mp3", title="Other")
    _add(conn, "/t/Song.mp3", title="Song", source="training")
    assert library.duplicate_count(conn) == 1
    assert library.unrated_count(conn) == 3
    assert all(t["source"] == "user" for t in library.recent_tracks(conn))


@pytest.mark.parametrize("ext", [".wav", ".flac"])
def test_analysis_leaves_the_file_byte_identical(tmp_path, ext):
    path = tmp_path / f"track{ext}"
    sf.write(path, _beat(132.0, 40), SR)
    before = (hashlib.sha256(path.read_bytes()).digest(),
              path.stat().st_mtime_ns)
    info = analyzer.analyze_track(str(path))
    after = (hashlib.sha256(path.read_bytes()).digest(),
             path.stat().st_mtime_ns)
    assert info["bpm"] == pytest.approx(132.0, abs=0.1)
    assert after == before


@pytest.mark.parametrize("module", ["app.py", "library.py", "analyze.py"])
def test_scan_screens_never_call_the_tag_writer(module):
    """A scan once corrupted WAVs for Rekordbox. It must stay read-only
    whatever the settings say."""
    source = (ROOT / "app" / "ui" / module).read_text(encoding="utf8")
    assert "write_tags" not in source


def test_a_failing_deep_backend_never_stores_a_lite_vector(monkeypatch):
    """It once filled the library with lite vectors labelled 'clap'."""
    from app.engine import embeddings

    def broken(path):
        raise RuntimeError("model unavailable")
    monkeypatch.setattr(embeddings, "_embed_clap", broken)
    with pytest.raises(RuntimeError):
        embeddings.embed("/x.wav", "clap")


def test_listing_backends_does_not_load_pytorch():
    import subprocess
    import sys
    code = ("import sys; from app.engine import embeddings as e; "
            "e.list_backends(); print('torch' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                         capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "False", out.stderr
