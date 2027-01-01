"""Collecting DJ sets: reading each source, and staying polite."""
import io
import json
import urllib.error

import pytest

from app.engine.sets import collect, mixesdb, musicbrainz, store, youtube

PAGE = """== File details ==
{{Player|https://soundcloud.com/x/set}}
== Tracklist ==
;Klangkuenstler
<list>
[00] Hans Zimmer - Time
[03] '''Opener:''' Klangkuenstler - Weltschmerz (Original Mix) [Outworld]
...
[011] ? - Wild And Young
[1:14:30] [[Kobosil]] - RK3 [R Label Group/44]
[80] ID - ID
[??] Alignment - Close Your Eyes
</list>
;Second DJ
<list>
[05] Nico Moreno - Purple Widow (Trym Remix)
</list>
== Notes ==
# Not - A track
[[Category:2023]]
[[Category:Klangkuenstler]]
[[Category:Hard Techno]]
[[Category:Tracklist: incomplete]]
"""


@pytest.fixture
def conn():
    c = store.connect(":memory:")
    yield c
    c.close()


def test_mixesdb_page():
    s = mixesdb.parse("7", "2023-05-06 - Klangkuenstler @ Outworld", PAGE)
    assert (s.dj, s.date, s.styles, s.complete) == (
        "Klangkuenstler", "2023-05-06", ["Hard Techno"], False)
    assert [(t.part, t.artist, t.title, t.label, t.minute, t.follows)
            for t in s.tracks] == [
        (0, "Hans Zimmer", "Time", "", 0.0, False),
        (0, "Klangkuenstler", "Weltschmerz (Original Mix)", "Outworld", 3.0,
         True),
        (0, "Kobosil", "RK3", "R Label Group/44", 74.5, False),
        (0, "Alignment", "Close Your Eyes", "", None, False),
        (1, "Nico Moreno", "Purple Widow (Trym Remix)", "", 5.0, False)]


def test_mixesdb_numbered_list():
    s = mixesdb.parse("8", "2001 - DJ X - Mixtape", (
        "== Tracklist ==\n# A - One [L]\n# B - Two\n# ?\n# C - Three\n"
        "[[Category:Tracklist: complete]]"))
    assert s.complete and s.date == "2001"
    assert [(t.title, t.follows) for t in s.tracks] == [
        ("One", False), ("Two", True), ("Three", False)]


def test_youtube_reads_chapters_or_description():
    lines = "\n".join(f"{i:02d}. {i * 4 // 60}:{i * 4 % 60:02d}:00 "
                      f"Artist {i} – Song {i}" for i in range(1, 8))
    tracks = youtube.read_tracks(
        [{"start_time": 0, "title": "Intro"}], "Tracklist\n" + lines)
    assert len(tracks) == 7
    assert (tracks[2].artist, tracks[2].title, tracks[2].minute) == (
        "Artist 3", "Song 3", 12.0)
    assert youtube.read_tracks([], "Follow me 0:10 - now\n1:00 a - b") == []


def test_musicbrainz_release():
    credit = [{"name": "A", "joinphrase": " & "}, {"name": "B"}]
    s = musicbrainz.parse({
        "id": "r", "title": "Mix", "date": "2010", "artist-credit": credit,
        "media": [{"tracks": [
            {"title": "One", "length": 240000, "artist-credit": credit},
            {"title": "Two", "length": 60000, "artist-credit": credit}]}]},
        "g")
    assert s.dj == "A & B"
    assert [(t.minute, t.follows) for t in s.tracks] == [
        (0.0, False), (4.0, True)]


def test_saving_twice_replaces_and_identifies(conn):
    s = mixesdb.parse("7", "2023-05-06 - Klangkuenstler @ Outworld", PAGE)
    store.save(conn, [s])
    store.save(conn, [s])
    assert store.stats(conn)["sets"] == 1
    assert store.stats(conn)["transitions"] == 1
    assert store.identify(conn) == 5
    assert store.identify(conn) == 0
    other = s._replace(source_id="9", tracks=[
        s.tracks[1]._replace(title="Weltschmerz", artist="KLANGKUENSTLER")])
    store.save(conn, [other])
    store.identify(conn)
    assert conn.execute("SELECT COUNT(DISTINCT recording_id) FROM set_tracks "
                        "WHERE title LIKE 'Weltschmerz%'").fetchone()[0] == 1


def test_identify_command_handles_everything_in_batches(
        monkeypatch, tmp_path):
    path = tmp_path / "sets.db"
    c = store.connect(path)
    store.save(c, [mixesdb.parse(str(i), "2023 - DJ - Mix", PAGE)
                   for i in range(3)])
    c.close()
    monkeypatch.setattr(collect.store, "connect", lambda: store.sqlite3
                        .connect(str(path)))
    monkeypatch.setattr(collect, "_IDENTIFY_BATCH", 4)
    assert collect.identify(1)["identified_now"] == 15


def test_mixesdb_queue_resumes_and_never_asks_twice(conn):
    calls = []

    def get(url, params):
        calls.append(params)
        if params.get("list"):
            more = {} if "cmcontinue" in params else {
                "continue": {"cmcontinue": "next"}}
            first = 1 if more else 61
            return {"query": {"categorymembers": [
                {"pageid": i} for i in range(first, first + 60)]}, **more}
        ids = params["pageids"].split("|")
        return {"query": {"pages": {i: {"title": f"2020 - DJ - {i}",
                                        "revisions": [{"*": PAGE}]}
                                    for i in ids}}}

    assert sum(mixesdb.list_pages(get, conn, "Hard Techno")) == 120
    assert sum(mixesdb.list_pages(get, conn, "Hard Techno")) == 0
    assert [mixesdb.fetch_next(get, conn) for _ in range(4)] == [
        50, 50, 20, None]
    assert all(p["maxlag"] == 5 for p in calls)
    assert store.stats(conn)["sets"] == 120


# ── Politeness ───────────────────────────────────────────────────

class _Answer(io.BytesIO):
    def __enter__(self):
        return self


def _serve(monkeypatch, answers):
    def urlopen(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, int):
            raise urllib.error.HTTPError(
                request.full_url, answer, "no", {"Retry-After": "300"}, None)
        return _Answer(json.dumps(answer).encode())
    monkeypatch.setattr(collect.urllib.request, "urlopen", urlopen)


def test_every_answer_is_followed_by_a_pause(monkeypatch):
    slept = []
    _serve(monkeypatch, [{"a": 1}, {"a": 2}])
    pacer = collect.Pacer(10.0, sleep=slept.append)
    pacer.get("http://x", {})
    pacer.get("http://x", {})
    assert len(slept) == 2 and min(slept) >= 10.0
    pacer.pause(took=30.0)
    assert slept[-1] == 60.0             # a slow server gets longer rests


def test_refusals_wait_longer_then_stop(monkeypatch):
    slept = []
    _serve(monkeypatch, [429, {"error": {"code": "maxlag"}}, 503, 503, 403])
    pacer = collect.Pacer(10.0, sleep=slept.append)
    with pytest.raises(collect.ServerBusy):
        pacer.get("http://x", {})
    assert slept == [300.0, 240.0, 480.0, 960.0]


def test_a_good_answer_clears_past_refusals(monkeypatch):
    _serve(monkeypatch, [503, {"ok": 1}])
    pacer = collect.Pacer(10.0, sleep=lambda s: None)
    assert pacer.get("http://x", {}) == {"ok": 1} and pacer.refusals == 0


def test_manners_fit_each_site():
    mixesdb_, musicbrainz_ = (collect.Pacer(
        **collect._MANNERS[name], sleep=lambda s: None)
        for name in ("mixesdb", "musicbrainz"))
    assert mixesdb_.gap >= 10 and mixesdb_.rest >= 120
    assert musicbrainz_.gap >= 1             # their published limit
    slept = []
    musicbrainz_._sleep = slept.append
    for _ in range(12):
        musicbrainz_.refused("busy")
    assert slept[0] == 5 and max(slept) == 120


def test_musicbrainz_keeps_what_came_before_a_refusal(conn):
    def get(url, params):
        if "query" in params:
            return {"count": 2, "releases": [
                {"id": "a", "release-group": {"id": "ga"}},
                {"id": "b", "release-group": {"id": "gb"}}]}
        if url.endswith("/b") and busy:
            raise collect.ServerBusy("busy")
        asked.append(url[-1])
        return {"id": url[-1], "title": "Mix", "media": []}

    asked, busy = [], True
    with pytest.raises(collect.ServerBusy):
        musicbrainz.fetch_next(get, conn)
    assert store.known(conn, "musicbrainz") == {"a"}
    busy = False
    assert musicbrainz.fetch_next(get, conn) == 1
    assert musicbrainz.fetch_next(get, conn) == 0     # the quarter before
    assert asked == ["a", "b"]                   # nothing asked twice


# ── Traits ───────────────────────────────────────────────────────

def test_traits_only_for_sets_that_tell_a_story(conn):
    from app.engine.sets import traits

    def dj_set(key, count, style):
        return store.DjSet("mixesdb", key, "t", "dj", "2024", [style], True,
                           [], [store.SetTrack(f"A{key}{i}", f"Song {key}{i}",
                                               follows=i > 0)
                                for i in range(count)])
    store.save(conn, [dj_set("long", 12, "Techno"),
                      dj_set("short", 4, "Techno"),
                      dj_set("other", 12, "Jazz")])
    store.identify(conn)
    assert {title.split()[1][:4] for _, _, title in traits.wanted(
        conn, 10_000)} == {"long"}


def test_traits_are_measured_and_the_missing_remembered(conn, monkeypatch):
    import numpy as np
    from app.engine.sets import traits
    store.save(conn, [store.DjSet(
        "mixesdb", "1", "t", "dj", "2024", ["Techno"], True, [],
        [store.SetTrack(f"Artist{i}", f"Title number {i}", follows=i > 0)
         for i in range(10)])])
    asked = []

    def fetch(recording):
        asked.append(recording[0])
        if recording[2].endswith("9"):
            raise OSError("offline")
        return None if recording[2].endswith("0") else traits.Preview(
            recording[0], 7, 200.0, np.zeros(1))

    monkeypatch.setattr(traits, "fetch", fetch)
    monkeypatch.setattr(traits.discreet, "wait_until_free", lambda over: None)
    monkeypatch.setattr(traits, "measure", lambda p: (140.0, "[]", b""))
    monkeypatch.setattr(traits, "listen", lambda previews: [
        b"" for _ in previews])
    turns = iter([False, False, True])
    assert traits.collect(conn, lambda: next(turns)) == 8
    rows = dict(conn.execute("SELECT recording_id, found FROM track_traits"))
    assert sorted(rows.values()) == [0] + [1] * 8      # the failure is not one
    assert len(asked) == len(set(asked))


def test_chroma_hears_the_notes():
    import numpy as np
    from app.engine import keys
    t = np.arange(22050 * 4) / 22050
    y = np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 65.4 * t)
    shares = keys.chroma(y, 22050)
    assert shares[:12].argmax() == 9 and shares[12:].argmax() == 0   # A, C


def test_musicbrainz_goes_by_quarter_and_never_past_its_limit(conn):
    asked = []

    def get(url, params):
        dates = params["query"].split("date:")[1]
        asked.append((dates, params["offset"]))
        busy = dates.startswith("[2026-10")
        return {"count": 900 if busy else 0,
                "releases": [{"id": "known"}] * 25 if busy else []}
    conn.execute("INSERT INTO sets (source, source_id, title, dj, date, "
                 "styles, complete, links, raw, fetched_at) VALUES "
                 "('musicbrainz', 'known', '', '', '', '[]', 1, '[\"g\"]', "
                 "'', 0)")
    while musicbrainz.fetch_next(get, conn) is not None:
        pass
    assert max(offset for _, offset in asked) + 25 == 500
    first_pages = [dates for dates, offset in asked if offset == 0]
    assert len(first_pages) == len(set(first_pages)) == 37 * 4
    assert first_pages[0] == "[2026-10-01 TO 2026-12-31]"
    assert first_pages[-1] == "[1990-01-01 TO 1990-03-31]"


def test_a_site_its_shield_cannot_reach_is_left_alone(monkeypatch):
    import urllib.error
    slept = []

    def unreachable(*args, **kwargs):
        raise urllib.error.HTTPError("u", 525, "handshake", {}, None)
    monkeypatch.setattr(collect.urllib.request, "urlopen", unreachable)
    pacer = collect.Pacer(**collect._MANNERS["mixesdb"], sleep=slept.append)
    with pytest.raises(collect.ServerBusy):
        pacer.get("https://x", {})
    assert slept == [600, 1200, 2400, 3600]
