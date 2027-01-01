"""
List the tracks whose beat grid does not sit on the kick: SYNC and the
transition plans would sound wrong on them. To be checked by ear in Rekordbox.
The app then warns about them, until the grid is corrected.

    python tools/check_grids.py             -> data/grids_to_check.txt

Tracks are only read, one passage each. About three minutes for 1,500 tracks.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import DATA_DIR  # noqa: E402
from app.engine import grids  # noqa: E402
from app.engine.library import get_connection  # noqa: E402


def main() -> None:
    found = grids.measure_all(get_connection())
    bad = sorted(((t, g) for t, g in found
                  if grids.is_suspect({"grid_gap": g})),
                 key=lambda pair: -abs(pair[1]))
    target = DATA_DIR / "grids_to_check.txt"
    target.write_text("\n".join(
        f"{g:+.2f} beat   {t['title']}   [{Path(t['path']).parent.name}]"
        for t, g in bad) + "\n", encoding="utf-8")
    judged = sum(g is not None for _, g in found)
    print(f"{len(found)} tracks, {judged} with a kick clear enough, "
          f"{len(bad)} to check: {target}")


if __name__ == "__main__":
    main()
