"""
Full-app smoke test — three experts, one runner.

Each persona contributes automatable checks per their expertise. Anything
needing real hardware, the user's real data, live network or human eyes is
emitted as a MANUAL item for the user to run. Prints a human summary to
stderr and, on the last stdout line, ``SMOKE_JSON:<json>`` consumed by the
HTML smoke dashboard.

    python tests/smoke_full.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

# Allow "python tests/smoke_full.py" (direct run) to import the `app`
# package — the project root is the parent of this tests/ directory.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import conftest  # noqa: E402,F401  keeps the DJ's own log clean


def run(name: str, fn) -> dict:
    try:
        detail = fn() or ""
        return {"name": name, "status": "pass", "detail": str(detail)[:160]}
    except Exception as e:
        return {"name": name, "status": "fail",
                "detail": f"{type(e).__name__}: {str(e)[:160]}"}


def _import(modpath: str):
    def _fn():
        import importlib
        importlib.import_module(modpath)
        return "imported"
    return _fn


# ── DJ specialist ────────────────────────────────────────────────

def dj_suite() -> list[dict]:
    r = []

    def _fname():
        from app.engine.set_recorder import build_set_filename
        a = build_set_filename("Rap FR", "2026-09-16T21:00:00Z", [])
        b = build_set_filename("Rap FR", "2026-09-16T21:00:00Z", [a])
        assert a == "Rap-FR_2026-09-16.json", a
        assert b == "Rap-FR_2026-09-16_2.json", b
        return f"{a} / {b}"
    r.append(run("Set filename embeds date + numerates same-day", _fname))

    def _deck():
        from app.engine import deck_state
        g = [{"t": 0.0, "kind": "note_on", "val": 127, "ctrl": "PLAY D1"},
             {"t": 4.0, "kind": "note_on", "val": 127, "ctrl": "CUE D1"},
             {"t": 8.0, "kind": "note_on", "val": 127, "ctrl": "PLAY D2"}]
        res = deck_state.reconstruct(g, bpm={1: 128.0, 2: 174.0})
        assert "timeline" in res and "decks" in res
        assert len(res["timeline"]) >= 2
        return f"{len(res['timeline'])} timeline events"
    r.append(run("deck_state.reconstruct builds a technique timeline", _deck))

    def _label():
        from app.engine import midi_recorder as mr
        lbl = mr.label({"kind": "cc", "ch": 6, "num": 31, "val": 64})
        assert isinstance(lbl, str) and lbl
        return lbl
    r.append(run("midi_recorder.label() names a controller event", _label))

    def _search():
        from app.engine import music_search as ms
        ms._spotify_hits = lambda q, n: [
            {"title": "One More Time", "artist": "Daft Punk", "duration": 320}]
        ms._deezer_hits = lambda q, n: [
            {"title": "One More Time", "artist": "Daft Punk", "duration": 0}]
        hits = ms.search("one more tim")
        assert hits and hits[0]["source"] == "both"
        return f"top = [{hits[0]['source']}] {hits[0]['title']}"
    r.append(run("music_search merges + ranks (both-source first)", _search))

    return r


# ── Data Architect ───────────────────────────────────────────────

def data_suite() -> list[dict]:
    r = []
    for m in ("app.engine.library", "app.engine.backup",
              "app.engine.playlist_sync", "app.engine.cooccurrence",
              "app.engine.embeddings", "app.engine.analyzer",
              "app.engine.feedback", "app.engine.segmentation"):
        r.append(run(f"import {m.split('.')[-1]}", _import(m)))

    def _schema():
        import os
        import sqlite3
        import tempfile
        from app.engine import library
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            c = sqlite3.connect(path)
            library.init_schema(c)
            tbls = {row[0] for row in c.execute(
                "select name from sqlite_master where type='table'")}
            c.close()
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
        assert "tracks" in tbls, tbls
        return f"{len(tbls)} tables incl. tracks"
    r.append(run("library.init_schema builds a clean schema (temp DB)",
                 _schema))
    return r


# ── Software Designer ────────────────────────────────────────────

_PAGES = [
    ("app.ui.home", "HomePage"), ("app.ui.download", "DownloadPage"),
    ("app.ui.library", "LibraryPage"), ("app.ui.analyze", "AnalyzePanel"),
    ("app.ui.mixer", "MixerPage"), ("app.ui.live", "LivePage"),
    ("app.ui.setlist", "SetlistPage"),
    ("app.ui.discover", "DiscoverPage"), ("app.ui.settings", "SettingsPage"),
]


def designer_suite(root) -> list[dict]:
    import importlib
    r = []

    def _build(modpath, cls):
        def _fn():
            mod = importlib.import_module(modpath)
            w = getattr(mod, cls)(root)
            w.update_idletasks()
            try:
                w.destroy()
            except Exception:
                pass
            return "built"
        return _fn
    for modpath, cls in _PAGES:
        r.append(run(f"build {cls}", _build(modpath, cls)))

    def _center():
        import customtkinter as ctk
        from app.ui.helpers import center_modal
        top = ctk.CTkToplevel(root)
        w, h = center_modal(top, root, rel_w=0.6, rel_h=0.8,
                            min_w=400, min_h=300, max_w=900, max_h=900)
        top.destroy()
        assert w >= 400 and h >= 300
        return f"{w}x{h} clamped"
    r.append(run("center_modal returns app-relative clamped size", _center))

    def _checklist():
        from app.ui.checklist import CheckList
        cl = CheckList(root, columns=[("t", "T", 100)],
                       row_values=lambda it, i: (it["t"],),
                       default_checked=True)
        cl.set_items([{"t": "a"}, {"t": "b"}, {"t": "c"}])
        assert cl.checked_count() == 3
        cl.set_all(False)
        assert cl.checked_count() == 0
        cl.destroy()
        return "3 -> 0 on Rien"
    r.append(run("CheckList tracks selection state", _checklist))
    return r


MANUAL = {
    "DJ": [
        "Record a real set with the DDJ-FLX4 — gestures + tracks captured.",
        "Search a song then click Télécharger — audio actually downloads "
        "(yt-dlp / network).",
        "Real mixing feel: transitions, loops and beat-jumps behave right.",
    ],
    "Data Architect": [
        "Storage audit of the REAL data/ folder (sizes, duplicates, "
        "purgeable files).",
        "Integrity of the real library.db (orphans, redundant rows).",
        "Backup / restore round-trip on the real database.",
    ],
    "Software Designer": [
        "Modals visually centered on the real monitor (sandbox fakes a "
        "200x200 screen).",
        "Responsive layout + dark-mode look on the real screen.",
        "End-to-end UX flow feels clean (no confusing steps).",
    ],
}


def main() -> None:
    import customtkinter as ctk
    root = ctk.CTk()
    root.withdraw()
    sections = [
        ("Software Designer", designer_suite(root)),
        ("Data Architect", data_suite()),
        ("DJ", dj_suite()),
    ]
    try:
        root.destroy()
    except Exception:
        pass

    passed = failed = 0
    out_sections = []
    for persona, tests in sections:
        for t in tests:
            if t["status"] == "pass":
                passed += 1
            elif t["status"] == "fail":
                failed += 1
        out_sections.append({"persona": persona, "tests": tests,
                             "manual": MANUAL.get(persona, [])})
    manual_n = sum(len(v) for v in MANUAL.values())
    report = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "summary": {"pass": passed, "fail": failed, "manual": manual_n},
        "sections": out_sections,
    }
    print(f"[smoke] pass={passed} fail={failed} manual={manual_n}",
          file=sys.stderr)
    print("SMOKE_JSON:" + json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
