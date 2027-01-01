"""
Bridge to the user's LOCAL Rekordbox installation (via pyrekordbox).

Rekordbox 6/7 keeps everything in an SQLCipher SQLite (master.db):
the library, and crucially the HISTORY — one session per set actually
played, tracks in play order. That history is the strongest possible
training signal for the transition AI: first-party co-plays, not
scraped strangers.

Services
--------
    is_available()        -> pyrekordbox importable AND a local
                             Rekordbox 6/7 database found
    import_analysis()     -> copy Rekordbox's BPM and key onto our library
    beat_grid()           -> Rekordbox's beats and bars for one track
    import_history_sets() -> write every history session as a cached
                             tracklist (data/tracklists/*.json, same
                             shape as 1001tracklists scrapes) so the
                             existing cooccurrence rebuild ingests
                             them with zero new code paths
    live poller (Live-1) and ANLZ cue import (L3 ground truth) will
    land here too — same dependency, same access pattern.

Everything is READ-ONLY against Rekordbox. We never write to
master.db or any Pioneer file.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from app.config import DATA_DIR
from app.logger import log_info, log_warning

_CACHE_DIR = DATA_DIR / "tracklists"
_AUDIO_EXT_RE = re.compile(
    r"\.(mp3|wav|flac|m4a|aac|ogg|aiff?)\s*$", re.IGNORECASE)
_MIN_TRACKS_PER_SET = 4


def is_available() -> bool:
    try:
        import pyrekordbox  # noqa: F401
    except ImportError:
        return False
    return True


def _open_db():
    from pyrekordbox import Rekordbox6Database
    return Rekordbox6Database()


def _clean_title(title: str) -> str:
    """Rekordbox titles imported from bare files ARE filenames
    ('Noir _ Haze_Solomun.mp3') — strip the extension so the name
    matcher gets words, not suffixes."""
    return _AUDIO_EXT_RE.sub("", (title or "")).strip()


def _norm_path(p: str) -> str:
    try:
        return os.path.normcase(os.path.normpath(str(p)))
    except Exception:
        return str(p)


def _library_path_index() -> dict[str, tuple[str, str]]:
    """{normalised path -> (artist, title)} of OUR library. When a
    Rekordbox history entry points at the exact same file we emit OUR
    artist/title, guaranteeing the cooccurrence matcher a bullseye."""
    from app.engine.library import get_connection
    conn = get_connection()
    idx: dict[str, tuple[str, str]] = {}
    for r in conn.execute(
            "SELECT path, title FROM tracks "
            "WHERE COALESCE(source, 'user') = 'user'").fetchall():
        title = r["title"] or Path(r["path"]).stem
        artist = ""
        if " - " in title:
            artist, title = title.split(" - ", 1)
        idx[_norm_path(r["path"])] = (artist.strip(), title.strip())
    return idx


_anlz_cache: tuple[float, dict[str, Path]] = (0.0, {})


def _analysis_files() -> dict[str, Path]:
    """{normalised audio path: Rekordbox analysis file}, re-read when
    master.db changes."""
    global _anlz_cache
    from pyrekordbox.db6 import DjmdContent
    db = _open_db()
    try:
        share = Path(db.share_directory)
        wal = Path(db.db_directory) / "master.db-wal"
        stamp = max((f.stat().st_mtime for f in
                     (wal, wal.with_name("master.db")) if f.exists()),
                    default=0.0)
        if stamp != _anlz_cache[0]:
            rows = db.session.query(
                DjmdContent.FolderPath, DjmdContent.AnalysisDataPath).filter(
                DjmdContent.rb_local_deleted == 0).all()
            _anlz_cache = (stamp, {
                _norm_path(audio): share / data.lstrip("/")
                for audio, data in rows if audio and data})
    finally:
        db.close()
    return _anlz_cache[1]


def analysed_after(path: str, moment: float) -> bool:
    """Whether Rekordbox wrote its analysis of a track since `moment`."""
    if not is_available():
        return False
    try:
        file = _analysis_files().get(_norm_path(path))
        return file is not None and file.stat().st_mtime > moment
    except Exception:
        return False             # moved, or Rekordbox is being updated


def beat_grid(path: str) -> list:
    """Rekordbox's beat grid for a track (engine.beatgrid format), [] when
    Rekordbox does not know it. Read-only."""
    if not is_available():
        return []
    try:
        file = _analysis_files().get(_norm_path(path))
        if file is None or not file.exists():
            return []
        from pyrekordbox.anlz import AnlzFile
        from app.engine import beatgrid
        numbers, _, times = AnlzFile.parse_file(file).get_tag("PQTZ").get()
        return beatgrid.from_beats(times, numbers)
    except Exception as e:
        log_warning(f"rekordbox_bridge: grille illisible pour "
                    f"{Path(path).name}: {e}")
        return []


def import_analysis(conn=None) -> dict:
    """Copy Rekordbox's own BPM and key onto matching library rows.

    Reads master.db and writes OUR database only: neither Rekordbox's
    database nor any audio file is touched. A BPM locked by the DJ wins.
    Returns {matched, updated} or {error}.
    """
    if not is_available():
        return {"error": "pyrekordbox non installé ou Rekordbox absent"}
    try:
        from pyrekordbox.db6 import DjmdContent, DjmdKey
        db = _open_db()
        try:
            rows = (db.session.query(DjmdContent.FolderPath, DjmdContent.BPM,
                                     DjmdKey.ScaleName)
                    .outerjoin(DjmdKey, DjmdContent.KeyID == DjmdKey.ID)
                    .filter(DjmdContent.rb_local_deleted == 0).all())
        finally:
            db.close()
    except Exception as e:
        log_warning(f"rekordbox_bridge: lecture BPM/clé impossible: {e}")
        return {"error": f"lecture de master.db impossible : {e}"}
    if conn is None:
        from app.engine.library import get_connection
        conn = get_connection()
    return apply_analysis(conn, rows)


def apply_analysis(conn, rows) -> dict:
    """Write (path, bpm x 100, key name) rows onto matching user tracks."""
    from app.config import CAMELOT_KEYS, to_camelot
    ref = {_norm_path(p): (b, k) for p, b, k in rows if p}
    updates = []
    for r in conn.execute(
            "SELECT path, key, camelot FROM tracks "
            "WHERE COALESCE(source, 'user') = 'user'").fetchall():
        bpm, key = ref.get(_norm_path(r["path"]), (0, ""))
        if not bpm:
            continue
        camelot = to_camelot(key)
        known = camelot != "?"
        updates.append({
            "path": r["path"], "bpm": round(bpm / 100.0, 2),
            "key": CAMELOT_KEYS[camelot] if known else r["key"],
            "camelot": camelot if known else r["camelot"]})
    before = conn.total_changes
    with conn:
        conn.executemany(
            "UPDATE tracks SET "
            "bpm = CASE WHEN bpm_locked = 1 THEN bpm ELSE :bpm END, "
            "key = :key, camelot = :camelot, analysis_source = 'rekordbox' "
            "WHERE path = :path AND (analysis_source IS NOT 'rekordbox' "
            "OR key IS NOT :key OR camelot IS NOT :camelot "
            "OR (COALESCE(bpm_locked, 0) = 0 AND bpm IS NOT :bpm))", updates)
    changed = conn.total_changes - before
    log_info(f"rekordbox_bridge: {len(updates)} morceaux reconnus, "
             f"{changed} BPM/clés mis à jour")
    return {"matched": len(updates), "updated": changed}


class HotCue(float):
    """Seconds into the track. `loop`: seconds of the loop saved with the
    cue, 0 for a plain cue. Pressing such a pad starts the loop."""
    loop = 0.0

    def __new__(cls, seconds: float, loop: float = 0.0) -> HotCue:
        cue = super().__new__(cls, seconds)
        cue.loop = loop
        return cue


def hot_cues() -> dict[str, dict[int, HotCue]]:
    """{normalised path: {pad 1-8: cue}} from Rekordbox. Read-only."""
    if not is_available():
        return {}
    try:
        from pyrekordbox.db6 import DjmdContent, DjmdCue
        db = _open_db()
        try:
            rows = (db.session.query(DjmdContent.FolderPath, DjmdCue.Kind,
                                     DjmdCue.InMsec, DjmdCue.OutMsec)
                    .join(DjmdContent, DjmdCue.ContentID == DjmdContent.ID)
                    .filter(DjmdCue.rb_local_deleted == 0,
                            DjmdCue.Kind > 0).all())
        finally:
            db.close()
    except Exception as e:
        log_warning(f"rekordbox_bridge: hot cues illisibles: {e}")
        return {}
    cues: dict[str, dict[int, HotCue]] = {}
    for path, kind, ms, out_ms in rows:
        # Rekordbox numbers pads A-C 1-3 and D-H 5-9.
        pad = kind if kind <= 3 else kind - 1
        loop = max(0, (out_ms or 0) - ms) / 1000
        cues.setdefault(_norm_path(path), {})[pad] = HotCue(ms / 1000, loop)
    return cues


def play_history() -> list[dict]:
    """Every Rekordbox session, oldest first:
    [{date, tracks: [{path, title, artist}] in play order}]. Read-only."""
    if not is_available():
        return []
    try:
        from pyrekordbox.db6 import (DjmdArtist, DjmdContent, DjmdHistory,
                                     DjmdSongHistory)
        db = _open_db()
        try:
            rows = (db.session.query(
                        DjmdHistory.ID, DjmdHistory.DateCreated,
                        DjmdContent.FolderPath, DjmdContent.Title,
                        DjmdArtist.Name)
                    .select_from(DjmdSongHistory)
                    .join(DjmdHistory,
                          DjmdSongHistory.HistoryID == DjmdHistory.ID)
                    .join(DjmdContent,
                          DjmdSongHistory.ContentID == DjmdContent.ID)
                    .outerjoin(DjmdArtist,
                               DjmdContent.ArtistID == DjmdArtist.ID)
                    .filter(DjmdSongHistory.rb_local_deleted == 0)
                    .order_by(DjmdHistory.DateCreated, DjmdHistory.ID,
                              DjmdSongHistory.TrackNo).all())
        finally:
            db.close()
    except Exception as e:
        log_warning(f"rekordbox_bridge: historique illisible: {e}")
        return []
    sessions: dict[str, dict] = {}
    for session, date, path, title, artist in rows:
        title = _clean_title(title or "")
        if not artist and " - " in title:
            artist, title = title.split(" - ", 1)
        sessions.setdefault(session, {"date": str(date)[:19], "tracks": []}
                            )["tracks"].append(
            {"path": path or "", "title": title.strip(),
             "artist": re.sub(r"^\d+\s*[-_.]?\s*", "", artist or "").strip()})
    return list(sessions.values())


def import_history_sets(min_tracks: int = _MIN_TRACKS_PER_SET) -> dict:
    """Materialise every Rekordbox history session as a cached
    tracklist file. Idempotent: deterministic filenames, re-running
    overwrites the same files (no duplicates in the cache).

    Returns {sessions, written, skipped_short, tracks_total,
    matched_by_path}.
    """
    if not is_available():
        return {"error": "pyrekordbox non installé ou Rekordbox absent"}
    try:
        db = _open_db()
    except Exception as e:
        log_warning(f"rekordbox_bridge: ouverture master.db impossible: {e}")
        return {"error": f"ouverture master.db impossible : {e}"}

    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    lib_idx = _library_path_index()
    n_written = n_short = n_tracks = n_path_hits = 0
    hists = list(db.get_history())
    for h in hists:
        try:
            songs = sorted(db.get_history_songs(HistoryID=h.ID),
                           key=lambda s: int(s.TrackNo or 0))
        except Exception as e:
            log_warning(f"rekordbox_bridge: history {h.ID} illisible: {e}")
            continue
        tracks = []
        for s in songs:
            c = s.Content
            if c is None:
                continue
            artist = (getattr(c, "ArtistName", None) or "").strip()
            title = _clean_title(getattr(c, "Title", None) or "")
            folder = getattr(c, "FolderPath", None) or ""
            hit = lib_idx.get(_norm_path(folder)) if folder else None
            if hit:
                artist, title = hit[0] or artist, hit[1] or title
                n_path_hits += 1
            if not title:
                continue
            tracks.append({"artist": artist, "title": title})
        if len(tracks) < min_tracks:
            n_short += 1
            continue
        payload = {
            "url": f"rekordbox://history/{h.ID}",
            "dj": "Mes sets (Rekordbox)",
            "date": str(getattr(h, "DateCreated", "") or ""),
            "tracks": tracks,
        }
        out = _CACHE_DIR / f"rekordbox-history-{h.ID}.json"
        out.write_text(
            json.dumps(payload, ensure_ascii=False, indent=1),
            encoding="utf-8")
        n_written += 1
        n_tracks += len(tracks)

    log_info(f"rekordbox_bridge: {n_written}/{len(hists)} sessions "
             f"importées ({n_tracks} lignes, {n_path_hits} matchées "
             f"par chemin exact), {n_short} trop courtes ignorées")
    return {"sessions": len(hists), "written": n_written,
            "skipped_short": n_short, "tracks_total": n_tracks,
            "matched_by_path": n_path_hits}
