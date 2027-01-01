"""Track structure, beat grids, and what Sync really sounds like."""
import time

import numpy as np
import pytest
import soundfile as sf

from app.config import get_ffmpeg
from app.engine import beatgrid, library, player, segmentation

SR = 44100
KICK_T = np.arange(int(0.12 * SR)) / SR
KICK = (np.sin(2 * np.pi * (52 * KICK_T + 4 * np.exp(-KICK_T * 60)))
        * np.exp(-KICK_T * 30)).astype(np.float32)

INTRO = {"hats": True}
FULL = {"kick": True, "bass": True, "pad": True, "hats": True}
KICK_ONLY = {"kick": True}
BREAK = {"pad": True}
THIN = {"kick": True, "bass": True}      # the kick stays, the rest empties


def _track(bpm, plan, start=0.05):
    """plan = [(bars, layers)]; the first downbeat is at `start` seconds."""
    rng = np.random.default_rng(0)
    step = 60.0 / bpm
    bars = sum(n for n, _ in plan)
    y = np.zeros(int((start + bars * 4 * step + 0.2) * SR), dtype=np.float32)
    t = np.arange(len(y)) / SR
    pad = 0.12 * (np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 1500 * t))
    bass = 0.2 * np.sin(2 * np.pi * 180 * t)
    hats = 0.05 * rng.standard_normal(len(y))
    beat = 0
    for count, layers in plan:
        a = int((start + beat * step) * SR)
        b = int((start + (beat + count * 4) * step) * SR)
        for name, layer in (("pad", pad), ("bass", bass), ("hats", hats)):
            if name in layers:
                y[a:b] += layer[a:b].astype(np.float32)
        if "kick" in layers:
            for i in range(count * 4):
                k = int((start + (beat + i) * step) * SR)
                y[k:k + len(KICK)] += 0.8 * KICK[:len(y) - k]
        beat += count * 4
    return y


def _describe(tmp_path, bpm, plan):
    path = tmp_path / "t.wav"
    sf.write(path, _track(bpm, plan), SR)
    return segmentation.detect_structure(str(path), [[0.05, bpm, 1]])


# ── Structure ────────────────────────────────────────────────────

@pytest.mark.parametrize("plan, drops", [
    ([(16, KICK_ONLY), (64, FULL), (16, KICK_ONLY)], []),
    ([(16, INTRO), (16, BREAK), (48, FULL), (16, KICK_ONLY)], [32]),
    ([(16, INTRO), (24, FULL), (16, BREAK), (24, FULL),
      (8, BREAK), (24, FULL), (16, KICK_ONLY)], [16, 56, 88]),
    ([(16, INTRO), (16, FULL), (16, THIN), (16, FULL), (16, THIN),
      (16, KICK_ONLY)], [16, 48]),
])
def test_each_track_gets_its_own_number_of_drops(tmp_path, plan, drops):
    bpm = 140.0
    found = _describe(tmp_path, bpm, plan)
    bar = 240.0 / bpm
    assert len(found["drops"]) == len(drops), found["sections"]
    for got, bars in zip(found["drops"], drops):
        assert got == pytest.approx(0.05 + bars * bar, abs=0.1)
    assert found["intro_end"] == pytest.approx(0.05 + 16 * bar, abs=0.1) \
        or plan[1][1] is BREAK


def test_sections_cover_the_track_without_gap(tmp_path):
    r = _describe(tmp_path, 128.0, [
        (16, INTRO), (32, FULL), (16, BREAK), (32, FULL), (16, KICK_ONLY)])
    sections = r["sections"]
    assert sections[0]["start"] == 0.0
    assert sections[-1]["end"] == pytest.approx(r["duration"], abs=0.02)
    assert all(a["end"] == b["start"] for a, b in zip(sections, sections[1:]))
    assert {s["label"] for s in sections} <= set(segmentation.LABELS)
    assert sections[0]["label"] == "intro"
    assert sections[-1]["label"] == "outro"
    assert "break" in [s["label"] for s in sections]


def test_neighbouring_sections_never_share_a_name(tmp_path):
    r = _describe(tmp_path, 126.0, [
        (16, INTRO), (16, FULL), (16, THIN), (16, FULL), (16, THIN),
        (16, KICK_ONLY | {"hats": True}), (16, KICK_ONLY)])
    from app.ui.deck import section_names
    names = [name for name, _ in section_names(r["sections"])]
    assert len(set(names)) == len(names) or all(
        a != b for a, b in zip(names, names[1:])), names


def _with_stops(y, bpm, bars, beats, start=0.05):
    """Silence the last `beats` before each of these bars."""
    step = 60.0 / bpm
    for bar in bars:
        a = int((start + (bar * 4 - beats) * step - 0.01) * SR)
        b = int((start + bar * 4 * step - 0.01) * SR)
        y[a:b] = 0
    return y


def _describe_audio(tmp_path, y, bpm):
    path = tmp_path / "s.wav"
    sf.write(path, y, SR)
    return segmentation.detect_structure(str(path), [[0.05, bpm, 1]])


def test_short_stops_split_a_track_that_never_empties(tmp_path):
    """Hard techno: no break at all, just a beat or two of silence."""
    y = _with_stops(_track(150.0, [(96, FULL), (4, KICK_ONLY)]), 150.0,
                    (24, 56), 3)
    r = _describe_audio(tmp_path, y, 150.0)
    starts = [round((s["start"] - 0.05) / 1.6) for s in r["sections"]]
    assert 24 in starts and 56 in starts, r["sections"]
    assert r["drops"] == []


def test_a_part_says_whether_it_climbs():
    beats = np.zeros((96 * 4, 4))
    beats[:48 * 4, 1:] = -2.5              # first half a little thinner
    beats[48 * 4 - 2:48 * 4] = -30.0       # two beats of silence, then up
    r = segmentation.describe(beats, np.arange(len(beats)) * 0.4, 153.6)
    assert [(s["label"], s["part"], s["trend"]) for s in r["sections"]] == [
        ("groove", 1, "same"), ("groove", 2, "up")]


def test_a_discreet_stop_still_splits_a_very_long_part():
    beats = np.zeros((128 * 4, 4))
    beats[64 * 4 - 1] = -30.0              # one single beat
    r = segmentation.describe(beats, np.arange(len(beats)) * 0.4, 204.8)
    assert [s["bars"] for s in r["sections"]] == [64, 64]


def test_a_broken_beat_is_not_a_chain_of_stops():
    pattern = np.tile([0.0, -20.0, 0.0, -20.0], 64)
    assert segmentation._stops(pattern) == {}
    pattern[126:128] = -30.0
    assert segmentation._stops(pattern) == {32: 1} or 32 in \
        segmentation._stops(pattern)


def test_sections_can_be_recomputed_without_the_audio(tmp_path):
    r = _describe(tmp_path, 140.0, [
        (16, INTRO), (24, FULL), (16, BREAK), (24, FULL), (16, KICK_ONLY)])
    again = segmentation.describe(
        segmentation.unpack_levels(r["levels"]),
        beatgrid.beat_times(r["grid"], r["duration"]), r["duration"])
    assert again["sections"] == r["sections"]


def test_analysis_leaves_a_waveform_ready_for_the_deck(tmp_path):
    from app.engine import waveform
    _describe(tmp_path, 140.0, [(16, INTRO), (24, FULL)])
    peaks = waveform.cached(str(tmp_path / "t.wav"))
    assert peaks.shape == (waveform.BUCKETS,)
    assert peaks.max() == pytest.approx(1.0)
    waveform.cache_path(str(tmp_path / "t.wav")).unlink()


def test_structure_round_trips_through_the_library(tmp_path):
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    library.init_schema(conn)
    library.upsert_track(conn, {
        "path": "/a", "title": "a", "bpm": 140, "key": "A minor",
        "camelot": "8A", "energy": 5, "duration": 100, "drops": [9.0]})
    assert len(library.tracks_without_structure(conn)) == 1
    found = _describe(tmp_path, 140.0, [
        (16, KICK_ONLY), (48, FULL), (16, KICK_ONLY)])
    library.set_structure(conn, "/a", found)
    row = dict(conn.execute("SELECT * FROM tracks").fetchone())
    assert library.get_sections(row) == found["sections"]
    assert library.get_grid(row) == [[0.05, 140.0, 1]]
    assert library.get_drops(row) == []          # the stale drop is gone
    assert library.structure_count(conn) == (1, 1)
    assert np.array_equal(library.get_beat_levels(row),
                          segmentation.unpack_levels(found["levels"]))
    conn.close()


# ── Beat grids ───────────────────────────────────────────────────

def test_grid_from_explicit_beats_keeps_tempo_changes():
    slow = 1.0 + np.arange(64) * 0.5
    fast = slow[-1] + np.arange(1, 65) * 0.4
    times = np.concatenate([slow, fast])
    grid = beatgrid.from_beats(times, np.arange(128) % 4 + 1)
    assert len(grid) == 2
    for i in (0, 10, 63, 64, 100, 127):
        assert beatgrid.beat_at(grid, times[i]) == pytest.approx(i, abs=0.02)
        assert beatgrid.time_of(grid, i) == pytest.approx(times[i], abs=0.01)


def test_downbeats_start_on_the_first_bar():
    bars = beatgrid.downbeats([[0.5, 120.0, 3]], 10.0)
    assert bars.tolist() == pytest.approx([1.5, 3.5, 5.5, 7.5, 9.5])


def test_fit_ignores_an_off_beat_bass_louder_than_the_kick():
    y = _track(140.0, [(48, KICK_ONLY)], start=0.13)
    t = np.arange(len(y)) / SR
    phase = (t - 0.13) / (60 / 140.0) % 1.0
    y = y + 0.9 * np.sin(2 * np.pi * 70 * t) * ((phase > .5) & (phase < .8))
    grid = beatgrid.fit(y[::2].astype(np.float32), SR // 2)
    assert grid[0][1] == pytest.approx(140.0, abs=0.02)
    beat = beatgrid.beat_at(grid, 0.13)
    assert abs(beat - round(beat)) * 60 / 140 < 0.02


# ── Sync, judged on the rendered sound ───────────────────────────

def _four_on_the_floor(shift, bpm=140, sr=22050, seconds=30):
    """Kicks (click and low end) `shift` seconds after each beat."""
    t = np.arange(seconds * sr) / sr
    since = (t - shift) % (60 / bpm)
    return ((np.sin(2 * np.pi * 60 * since) * np.exp(-since * 18)
             + 0.4 * np.sin(2 * np.pi * 900 * since) * np.exp(-since * 90))
            .astype(np.float32))


@pytest.mark.parametrize("shift", [0.0, 0.05, -0.1, 0.2])
def test_a_shifted_grid_is_noticed(shift):
    gap = beatgrid.kick_offset(_four_on_the_floor(shift), 22050, 140)
    assert gap == pytest.approx(shift, abs=0.015)


def test_nothing_is_said_without_a_clear_kick():
    noise = np.random.default_rng(1).normal(0, 0.1, 30 * 22050)
    assert beatgrid.kick_offset(noise.astype(np.float32), 22050, 140) is None
    # Clicks on the beat, low end off the beat: the two disagree.
    t = np.arange(30 * 22050) / 22050
    click, low = t % (60 / 140), (t - 30 / 140) % (60 / 140)
    y = (0.4 * np.sin(2 * np.pi * 900 * click) * np.exp(-click * 90)
         + np.sin(2 * np.pi * 60 * low) * np.exp(-low * 18))
    assert beatgrid.kick_offset(y.astype(np.float32), 22050, 140) is None


def _put(deck, y, grid):
    state = player._decks[deck]
    state.__init__()
    state.path = f"/{deck}"
    state.source = state.audio = np.repeat(y[:, None], 2, axis=1)
    state.grid = grid


def _render(seconds):
    out = np.zeros((int(seconds * SR) // 1024 * 1024, 2), dtype=np.float32)
    for i in range(0, len(out), 1024):
        player._render(out[i:i + 1024])
    return out[:, 0]


def _kicks(y):
    """Attack time of each kick in a rendered signal."""
    level = np.convolve(np.abs(y), np.ones(64) / 64, mode="same")
    loud = level > 0.3 * level.max()
    starts = np.flatnonzero(loud[1:] & ~loud[:-1])
    keep = [starts[0]]
    for s in starts[1:]:
        if s - keep[-1] > 0.2 * SR:
            keep.append(s)
    return np.array(keep) / SR


def _wait_until_stretched():
    import threading
    for t in threading.enumerate():
        if t.name == "stretch":
            t.join(60)


@pytest.fixture
def no_speaker(monkeypatch):
    monkeypatch.setattr(player, "_ensure_stream", lambda: True)
    yield
    for deck in "AB":
        player._decks[deck].__init__()


@pytest.mark.skipif(not get_ffmpeg(), reason="needs ffmpeg")
@pytest.mark.parametrize("bpm_b", [133.0, 138.0, 140.0, 70.5])
def test_synced_kicks_land_together_and_stay_together(no_speaker, bpm_b):
    _put("A", _track(140.0, [(48, KICK_ONLY)]), [[0.05, 140.0, 1]])
    _put("B", _track(bpm_b, [(48, KICK_ONLY)], 0.3), [[0.3, bpm_b, 1]])
    player.resume("A")
    _render(5.3)
    assert player.sync("B", "A")
    player.seek("B", 11.0)
    _wait_until_stretched()
    here = player.position("A"), player.position("B")

    def solo(deck):
        for d, at in zip("AB", here):
            player._decks[d].move_to(at)
            player.set_volume(d, 1.0 if d == deck else 0.0)
        _render(0.1)                       # let the volume ramp settle
        return _kicks(_render(40.0))

    a, b = solo("A"), solo("B")
    gaps = np.array([b[np.argmin(abs(b - k))] - k for k in a
                     if abs(b - k).min() < 0.1])
    assert len(gaps) >= (40 if bpm_b > 100 else 20)
    assert abs(np.median(gaps)) < 0.006
    assert np.percentile(abs(gaps), 95) < 0.02
    assert abs(gaps[-8:].mean() - gaps[:8].mean()) < 0.004     # no drift
    assert player.synced_bpm("B") == pytest.approx(140.0)


@pytest.mark.skipif(not get_ffmpeg(), reason="needs ffmpeg")
def test_lock_survives_jumps_and_matches_bars(no_speaker):
    _put("A", _track(140.0, [(48, KICK_ONLY)]), [[0.05, 140.0, 1]])
    _put("B", _track(136.0, [(48, KICK_ONLY)], 0.3), [[0.3, 136.0, 1]])
    player.resume("A")
    assert player.sync("B", "A")
    for where in (7.0, 31.4, 2.2):
        player.seek("B", where)
        _render(0.7)
        a = beatgrid.beat_at(player._decks["A"].grid, player.position("A"))
        b = beatgrid.beat_at(player._decks["B"].grid, player.position("B"))
        assert (a - b + 2) % 4 - 2 == pytest.approx(0, abs=0.01)
        assert abs(player.position("B") - 0.7 - where) < 2.0


@pytest.mark.skipif(not get_ffmpeg(), reason="needs ffmpeg")
def test_syncing_twice_changes_nothing_and_unsync_restores(no_speaker):
    _put("A", _track(140.0, [(24, KICK_ONLY)]), [[0.05, 140.0, 1]])
    _put("B", _track(133.0, [(24, KICK_ONLY)]), [[0.05, 133.0, 1]])
    assert player.sync("B", "A")
    speed = player._decks["B"].speed
    assert player.sync("B", "A")
    assert player._decks["B"].speed == speed
    player.seek("B", 10.0)
    at = player.position("B")
    player.unsync("B")
    assert player._decks["B"].speed == 1.0
    assert player.position("B") == pytest.approx(at, abs=0.001)
    assert player.synced_bpm("B") == 0.0


@pytest.mark.skipif(not get_ffmpeg(), reason="needs ffmpeg")
def test_stretched_track_has_no_hole(no_speaker):
    y = np.sin(2 * np.pi * 220 * np.arange(60 * SR) / SR).astype(np.float32)
    _put("B", y * 0.5, [[0.05, 133.0, 1]])
    _put("A", y * 0.5, [[0.05, 140.0, 1]])
    assert player.sync("B", "A")
    _wait_until_stretched()
    out = player._decks["B"].audio[:, 0]
    body = out[SR // 2:-SR].reshape(-1)[:50 * SR // 441 * 441 // 100 * 100]
    level = np.sqrt((body[:len(body) // 441 * 441]
                     .reshape(-1, 441) ** 2).mean(axis=1))
    assert level.min() > 0.6 * np.median(level)


def test_player_never_clips_two_loud_decks(no_speaker):
    loud = np.ones(SR, dtype=np.float32)
    _put("A", loud, [[0.0, 120.0, 1]])
    _put("B", loud, [[0.0, 120.0, 1]])
    player.crossfade(0.5)
    for deck in "AB":
        player.resume(deck)
    assert _render(0.5).max() < 1.0


def test_concurrent_loads_of_one_track_all_succeed(no_speaker, tmp_path):
    """The deck preloads while Sync or Play asks for the same track."""
    from concurrent.futures import ThreadPoolExecutor
    path = tmp_path / "a.wav"
    sf.write(path, _track(140.0, [(24, KICK_ONLY)]), SR)
    before = path.read_bytes()
    with ThreadPoolExecutor(4) as pool:
        assert all(pool.map(lambda _: player.load("A", str(path)), range(4)))
    assert player.duration("A") == pytest.approx(
        sf.info(str(path)).duration, abs=0.01)
    assert path.read_bytes() == before


def test_the_last_requested_track_wins(no_speaker, tmp_path, monkeypatch):
    import threading
    release = threading.Event()

    def decode(path):
        if path == "old":
            release.wait(5)
        return np.zeros((10 if path == "old" else 20, 2), dtype=np.float32)

    monkeypatch.setattr(player, "read_audio", decode)
    results = {}
    old = threading.Thread(
        target=lambda: results.update(old=player.load("A", "old")))
    old.start()
    time.sleep(0.05)
    new = threading.Thread(
        target=lambda: results.update(new=player.load("A", "new")))
    new.start()
    time.sleep(0.05)
    release.set()
    old.join(5)
    new.join(5)
    assert results == {"old": False, "new": True}
    assert len(player._decks["A"].source) == 20


# ── Buttons answer at once ───────────────────────────────────────

@pytest.fixture
def slow_decode(no_speaker, monkeypatch):
    """Decoding waits for the test, as with a big file on a busy disk."""
    import threading
    gate = threading.Event()

    def decode(path):
        gate.wait(5)
        return np.full((SR * 3, 2), 0.5, dtype=np.float32)

    monkeypatch.setattr(player, "read_audio", decode)
    monkeypatch.setattr(player.waveform, "cached", lambda path: 1)
    yield gate
    gate.set()


def _until(condition):
    end = time.time() + 5
    while not condition() and time.time() < end:
        time.sleep(0.005)
    assert condition()


def test_one_play_click_is_enough_while_the_track_loads(slow_decode):
    import threading
    threading.Thread(target=player.load, args=("A", "x")).start()
    start = time.time()
    player.play("A", "x")
    assert time.time() - start < 0.05            # the window never freezes
    assert player.is_playing("A") and not player.is_ready("A")
    assert _render(0.1).max() == 0.0
    slow_decode.set()
    _until(lambda: player.is_ready("A"))
    assert _render(0.1).max() > 0.1              # sound, without a 2nd click


def test_pause_during_loading_is_respected(slow_decode):
    player.play("A", "x")
    player.pause("A")
    slow_decode.set()
    _until(lambda: player.is_ready("A"))
    assert not player.is_playing("A") and _render(0.1).max() == 0.0


def test_a_jump_asked_during_loading_lands_there(slow_decode):
    player.seek("A", 1.5) if player.current_path("A") else player.play(
        "A", "x", start_seconds=1.5)
    assert player.position("A") == 1.5
    slow_decode.set()
    _until(lambda: player.is_ready("A"))
    assert player.position("A") == pytest.approx(1.5, abs=0.01)


def test_pause_and_play_keep_the_position_and_the_output_open(
        no_speaker, monkeypatch):
    closed = []
    monkeypatch.setattr(player, "release", lambda: closed.append(1))
    _put("A", _track(140.0, [(8, KICK_ONLY)]), [[0.05, 140.0, 1]])
    player.play("A", "/A")
    _render(2.0)
    at = player.position("A")
    player.pause("A")
    _render(0.5)
    assert player.position("A") == at
    player.play("A", "/A")
    assert player.position("A") == at and player.is_playing("A")
    assert not closed


def test_an_unreadable_file_releases_the_play_button(no_speaker):
    player.play("A", "/does/not/exist.wav")
    _until(lambda: not player.is_playing("A"))


# ── Deck B becomes Deck A ────────────────────────────────────────

@pytest.mark.skipif(not get_ffmpeg(), reason="needs ffmpeg")
def test_handing_a_track_over_does_not_disturb_the_sound(no_speaker):
    _put("A", _track(140.0, [(48, KICK_ONLY)]), [[0.05, 140.0, 1]])
    _put("B", _track(136.0, [(48, KICK_ONLY)], 0.3), [[0.3, 136.0, 1]])
    player.crossfade(1.0)                          # only B is heard
    player.resume("A")
    assert player.sync("B", "A")
    player.seek("B", 20.0)
    _wait_until_stretched()
    before = _render(4.0)
    at, speed = player.position("B"), player._decks["B"].speed

    player.hand_over("B", "A")
    player.crossfade(0.0)
    assert player.current_path("A") == "/B" and player.current_path("B") == ""
    assert player.position("A") == at
    assert player._decks["A"].speed == speed
    assert player.synced_bpm("A") == 0.0 and player.is_playing("A")
    gaps = np.diff(_kicks(np.concatenate([before, _render(4.0)])))
    assert np.abs(gaps - 60 / 140.0).max() < 0.02  # not one beat is lost


def test_the_next_track_syncs_to_the_one_handed_over(no_speaker):
    _put("B", _track(136.0, [(24, KICK_ONLY)]), [[0.05, 136.0, 1]])
    player.resume("B")
    player.hand_over("B", "A")
    _put("B", _track(136.0, [(24, KICK_ONLY)]), [[0.05, 136.0, 1]])
    assert player.sync("B", "A")
    assert player.synced_bpm("B") == pytest.approx(136.0)


def test_handing_over_during_a_sync_drops_that_sync(no_speaker, monkeypatch):
    _put("A", _track(140.0, [(24, KICK_ONLY)]), [[0.05, 140.0, 1]])
    _put("B", _track(136.0, [(24, KICK_ONLY)]), [[0.05, 136.0, 1]])

    def slow_chunk(source, start, end, speed):
        if player.current_path("B"):
            player.hand_over("B", "A")
        return np.zeros((round(end / speed) - round(start / speed)
                         + player.CHUNK_FADE, 2), dtype=np.float32)

    monkeypatch.setattr(player, "stretch_chunk", slow_chunk)
    assert not player.sync("B", "A")
    assert player.current_path("A") == "/B"
    assert player._decks["A"].speed == 1.0
    assert player._decks["A"].leader is None
