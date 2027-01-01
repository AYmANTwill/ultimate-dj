"""
Beat grids that can be trusted. SYNC and every transition plan stand on them,
and one misplaced grid makes a perfect tool sound wrong.

    measure_all(conn)        -> how far each grid is from the kick, stored
    is_suspect(track)        -> the DJ should check this grid by ear
    follow_rekordbox(conn)   -> take the grids corrected in Rekordbox

Audio and Rekordbox are only read.
"""
from __future__ import annotations

import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from app.config import DATA_DIR
from app.engine import beatgrid
from app.engine.library import (
    all_tracks, get_grid, get_sections, set_grid_gap, set_structure)
from app.logger import log_info, log_warning

WARNING = "grille à vérifier dans Rekordbox"
_SHIFTED = 0.12              # of a beat; well-placed grids stay under 0.1
_BEATS = 64                  # listened to, in the fullest part
_BEATS_MIN = 16
_STAMP = DATA_DIR / "grids_followed.txt"


def is_suspect(track: dict) -> bool:
    return abs(track.get("grid_gap") or 0.0) >= _SHIFTED


def gap(track: dict) -> float | None:
    """Beats between the grid and the kick, None when it cannot be judged."""
    import soundfile as sf
    grid = get_grid(track)
    full = [s for s in get_sections(track) if s["label"] in ("drop", "groove")]
    if not grid or not full:
        return None
    part = max(full, key=lambda s: s["end"] - s["start"])
    bar = round(beatgrid.beat_at(grid, part["start"]) / 4)
    start = max(0.0, beatgrid.time_of(grid, 4 * bar))
    bpm = beatgrid.bpm_at(grid, start)
    try:
        with sf.SoundFile(track["path"]) as f:
            rate = f.samplerate
            f.seek(int(start * rate))
            sound = f.read(int(_BEATS * 60 / bpm * rate), dtype="float32",
                           always_2d=True)
    except (OSError, sf.LibsndfileError):
        return None                          # m4a and the like: not judged
    if len(sound) < _BEATS_MIN * 60 / bpm * rate:
        return None
    seconds = beatgrid.kick_offset(sound.mean(axis=1), rate, bpm)
    return None if seconds is None else seconds * bpm / 60


def measure_all(conn: sqlite3.Connection) -> list[tuple[dict, float | None]]:
    """Every track with its gap, which is also stored."""
    tracks = all_tracks(conn)
    with ThreadPoolExecutor(3) as pool:
        gaps = list(pool.map(gap, tracks))
    for track, value in zip(tracks, gaps):
        set_grid_gap(conn, track["path"], value)
    conn.commit()
    return list(zip(tracks, gaps))


def follow_rekordbox(conn: sqlite3.Connection,
                     should_stop: Callable[[], bool] = lambda: False) -> int:
    """Take the grids Rekordbox changed since the last call, and cut those
    tracks into parts again. Returns how many changed."""
    from app.engine import rekordbox_bridge
    from app.engine.segmentation import detect_structure
    began = time.time()
    since = _last_time()
    changed = 0
    for track in all_tracks(conn):
        if should_stop():
            return changed                   # the stamp stays: seen next time
        path = track["path"]
        if not rekordbox_bridge.analysed_after(path, since):
            continue
        grid = rekordbox_bridge.beat_grid(path)
        if not grid or grid == get_grid(track):
            continue
        structure = detect_structure(path, grid=grid)
        if not structure["sections"]:
            log_warning(f"grids: {track['title']}: new grid, unreadable sound")
            continue
        set_structure(conn, path, structure)
        fresh = dict(conn.execute("SELECT * FROM tracks WHERE path = ?",
                                  (path,)).fetchone())
        set_grid_gap(conn, path, gap(fresh))
        conn.commit()
        changed += 1
    _STAMP.write_text(str(began), encoding="utf-8")
    if changed:
        log_info(f"grids: {changed} taken from Rekordbox")
    return changed


def _last_time() -> float:
    try:
        return float(_STAMP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0.0
