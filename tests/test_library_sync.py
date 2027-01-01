"""Adding new files with "Sync Library", from the page itself."""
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
def page(root, monkeypatch):
    from app.ui import library as module
    stored = []
    monkeypatch.setattr(module, "get_connection", lambda: None)
    monkeypatch.setattr(module, "all_tracks", lambda *a, **k: [])
    monkeypatch.setattr(module, "upsert_track",
                        lambda conn, info: stored.append(info))
    monkeypatch.setattr("app.engine.library.mark_corrupt", lambda *a: None)
    monkeypatch.setattr("app.engine.analyzer.analyze_track",
                        lambda path: {"path": path})
    monkeypatch.setattr("app.engine.grids.follow_rekordbox", lambda conn: 0)
    monkeypatch.setattr("app.engine.rekordbox_bridge.import_analysis",
                        lambda conn: {})
    monkeypatch.setattr("app.engine.mood.describe_in_background",
                        lambda: None)
    monkeypatch.setattr("app.engine.training_pipeline.maybe_auto_enrich",
                        lambda: None)
    widget = module.LibraryPage(root)
    # Results come back through after(): run them once the thread is over.
    later = []
    monkeypatch.setattr(widget, "after", lambda ms, job=None, *a:
                        later.append((job, a)) if job and ms == 0 else None)
    thread = widget._sync_thread

    def run(folders):
        thread(folders)
        for job, arguments in later:
            job(*arguments)
    monkeypatch.setattr(widget, "_sync_thread", run)
    monkeypatch.setattr(widget, "_refresh", lambda: None)
    yield widget, module, stored
    widget.destroy()


def _sync(widget, module, monkeypatch, paths, diagnosis="ok"):
    monkeypatch.setattr(module, "sync_library",
                        lambda *a, **k: {
                            "new": paths, "orphans_removed": 0,
                            "total": len(paths)})
    monkeypatch.setattr("app.engine.repair.inspect",
                        lambda path: {"status": diagnosis})
    widget._sync_thread(["/music"])
    return widget.sync_status.cget("text")


def test_every_new_file_is_added(page, monkeypatch):
    widget, module, stored = page
    paths = [f"/music/{i}.wav" for i in range(12)]
    text = _sync(widget, module, monkeypatch, paths)
    assert [t["path"] for t in stored] == paths
    assert text == "Sync done — +12 new, -0 removed, 0 errors"


def test_a_damaged_file_is_listed_and_the_rest_goes_on(page, monkeypatch):
    widget, module, stored = page
    text = _sync(widget, module, monkeypatch, ["/music/bad.wav"], "corrupt")
    assert stored[0]["title"] == "bad"
    assert "1 errors" in text


def test_a_crash_is_shown_to_the_user(page, monkeypatch):
    widget, module, _ = page

    def broken(*a, **k):
        raise OSError("disk gone")
    monkeypatch.setattr(module, "sync_library", broken)
    widget._sync_thread(["/music"])
    assert "disk gone" in widget.sync_status.cget("text")
