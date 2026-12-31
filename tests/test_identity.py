"""The same music under different names."""
import sqlite3

import numpy as np
import pytest
import soundfile as sf

from app.config import get_ffmpeg
from app.engine import identity as I


def _relation(a, b):
    return I.compare(I.parse(*a[:2], **(a[2] if len(a) > 2 else {})),
                     I.parse(*b[:2], **(b[2] if len(b) > 2 else {}))).relation


@pytest.mark.parametrize("a, b", [
    # Spellings met on Deezer, Spotify, YouTube and in real DJ sets
    (("MAXI MERAKI", "Dare Your Move (Extended Mix)"),
     ("MAXI MERAKI", "Dare Your Move - Extended Mix")),
    (("Kayrós, Mentalecho", "Downtown Jazz"),
     ("Kayros, Mentalecho", "Downtown Jazz")),
    (("Unknown T, Sammy Virji, Sammy Virji", "Goodums (Sammy Virji Remix)"),
     ("Unknown T, Sammy Virji", "Goodums - Sammy Virji Remix")),
    (("", "Gorillaz, Bobby Womack, Mos Def - Stylo (feat. Mos Def and Bobby "
          "Womack)"),
     ("Gorillaz", "Gorillaz ft. Mos Def & Bobby Womack - Stylo")),
    (("", "PREMIERE: Osmos - Drop That Bass (Original Mix) [FREE DL]"),
     ("Osmos", "Drop That Bass")),
    (("Stromae", "Alors On Danse [Official Video]"),
     ("Stromae", "Alors on danse")),
    (("Bronski Beat", "Smalltown Boy - 2012 Remaster"),
     ("Bronski Beat", "Smalltown Boy")),
    (("", "07 - FLØW STATE - Beat Rockin'.mp3"),
     ("Flow State", "Beat Rockin")),
])
def test_same_recording(a, b):
    assert _relation(a, b) == I.SAME
    assert _relation(b, a) == I.SAME


@pytest.mark.parametrize("version", [
    "Extended Mix", "Radio Edit", "Live at Wembley", "Karaoke Version",
    "Instrumental", "FISHER Remix", "Pola & Bryson Bootleg", "Sped Up",
    "Acapella", "VIP Mix"])
def test_versions_belong_to_the_song_but_stay_apart(version):
    original = ("Marlon Hoffstadt", "It's That Time")
    assert _relation(original, ("Marlon Hoffstadt",
                                f"It's That Time ({version})")) == I.VERSION
    assert _relation(original, ("Marlon Hoffstadt",
                                f"It's That Time - {version}")) == I.VERSION


def test_two_remixes_are_two_versions():
    assert _relation(("Nova", "Song (FISHER Remix)"),
                     ("Nova", "Song (Dimension Remix)")) == I.VERSION
    assert _relation(("Gorillaz", "Feel Good Inc."),
                     ("Gorillaz", "FEEL GOOD INC. DUB")) == I.VERSION


def test_different_music():
    assert _relation(("EDX", "Voyage"), ("Moby", "Voyage")) == I.DIFFERENT
    assert _relation(("Daft Punk", "Aerodynamic"),
                     ("Daft Punk", "Digital Love")) == I.DIFFERENT
    assert _relation(("", "n4tee - shineye dub"),
                     ("", "N4TEE - Weekend Dub")) == I.DIFFERENT


def test_numbers_are_not_typos():
    assert _relation(("Brno Transit", "Music Part 3"),
                     ("Brno Transit", "Music Part 4")) == I.DIFFERENT
    assert _relation(("Cassius", "Cassius 1999"),
                     ("Cassius", "Cassius 99")) == I.DIFFERENT


def test_a_common_title_without_artist_is_left_open():
    assert _relation(("Four Tet", "Baby"), ("", "Baby")) == I.MAYBE
    assert _relation(("Four Tet", "Baby", {"duration": 201}),
                     ("", "Baby", {"duration": 200})) == I.SAME


def test_isrc_settles_it_and_duration_separates():
    assert _relation(("A", "One", {"isrc": "FR-X01-24-00001"}),
                     ("B", "Other", {"isrc": "FRX012400001"})) == I.SAME
    assert _relation(("A", "One", {"duration": 200}),
                     ("A", "One", {"duration": 380})) == I.VERSION


def test_catalogue_groups_every_spelling():
    c = I.Catalogue(sqlite3.connect(":memory:"))
    first = c.resolve("deezer", "1", "Marlon Hoffstadt", "It's That Time",
                      duration=170, isrc="DEA1")
    same = [c.resolve("spotify", "s1", "MARLON HOFFSTADT",
                      "Its That Time", duration=171, isrc="DEA2"),
            c.resolve("youtube", "y1", "",
                      "Marlon Hoffstadt - It's That Time (Official Audio)")]
    remix = c.resolve("set", "2024#7", "Marlon Hoffstadt",
                      "It's That Time (FISHER Remix)")
    other = c.resolve("set", "2024#8", "Marlon Hoffstadt", "Mitsubishi")
    assert {r.recording_id for r in same} == {first.recording_id}
    assert remix.song_id == first.song_id
    assert remix.recording_id != first.recording_id
    assert other.song_id != first.song_id
    again = c.resolve("set", "2024#8", "Marlon Hoffstadt", "Mitsubishi")
    assert again.recording_id == other.recording_id and not again.is_new


def test_a_doubtful_name_never_joins_an_existing_song():
    c = I.Catalogue(sqlite3.connect(":memory:"))
    known = c.resolve("a", "1", "Four Tet", "Baby")
    assert c.resolve("b", "1", "", "Baby").song_id != known.song_id


@pytest.mark.skipif(not get_ffmpeg(), reason="needs ffmpeg")
def test_listening_recognises_the_same_sound(tmp_path):
    rng = np.random.default_rng(0)

    def music(seed, seconds=40, sr=22050):
        notes = np.random.default_rng(seed).integers(40, 80, seconds * 4)
        t = np.arange(sr // 4) / sr
        return np.concatenate([
            np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * t)
            * np.exp(-3 * t) for n in notes]).astype("float32") * 0.5

    song, other = music(1), music(2)
    files = {"a": song, "noisy": song * 0.6 + rng.normal(0, .005, len(song)),
             "cut": song[:len(song) // 2], "other": other}
    prints = {}
    for name, y in files.items():
        sf.write(tmp_path / f"{name}.wav", y, 22050)
        prints[name] = I.fingerprint(str(tmp_path / f"{name}.wav"))
    assert I.listen(prints["a"], prints["noisy"]).relation == I.SAME
    assert I.listen(prints["a"], prints["cut"]).relation == I.VERSION
    assert I.listen(prints["a"], prints["other"]).relation == I.DIFFERENT


def test_both_judges_together():
    m = I.Match
    same, version = m(I.SAME, .9, ""), m(I.VERSION, .9, "")
    maybe, different = m(I.MAYBE, .4, ""), m(I.DIFFERENT, 1, "")
    assert I.decide(maybe, same).relation == I.SAME
    assert I.decide(same, different).relation == I.DIFFERENT
    assert I.decide(version, different).relation == I.VERSION
    assert I.decide(maybe, version).relation == I.VERSION
