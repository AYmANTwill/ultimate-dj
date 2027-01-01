"""
List the tracks whose beat grid does not sit on the kick: SYNC and the
transition plans would sound wrong on them. To be checked by ear in Rekordbox.

    python tools/check_grids.py             -> data/grids_to_check.txt

Tracks are only read, one passage each. About three minutes for 1,500 tracks.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import soundfile as sf  # noqa: E402

from app.config import DATA_DIR  # noqa: E402
from app.engine import beatgrid  # noqa: E402
from app.engine.library import (  # noqa: E402
    all_tracks, get_connection, get_grid, get_sections)

_BEATS = 64
_SHIFTED = 0.12              # of a beat; well-placed grids stay under 0.1


def offset(track: dict) -> float | None:
    """Share of a beat between the grid and the kick, None when unclear."""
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
        return None
    if len(sound) < 16 * 60 / bpm * rate:
        return None
    gap = beatgrid.kick_offset(sound.mean(axis=1), rate, bpm)
    return None if gap is None else gap * bpm / 60


def main() -> None:
    tracks = all_tracks(get_connection())
    with ThreadPoolExecutor(3) as pool:
        found = list(zip(tracks, pool.map(offset, tracks)))
    judged = [(t, o) for t, o in found if o is not None]
    bad = sorted(((t, o) for t, o in judged if abs(o) >= _SHIFTED),
                 key=lambda pair: -abs(pair[1]))
    target = DATA_DIR / "grids_to_check.txt"
    target.write_text("\n".join(
        f"{o:+.2f} beat   {t['title']}   [{Path(t['path']).parent.name}]"
        for t, o in bad) + "\n", encoding="utf-8")
    print(f"{len(tracks)} tracks, {len(judged)} with a kick clear enough, "
          f"{len(bad)} to check: {target}")


if __name__ == "__main__":
    main()
