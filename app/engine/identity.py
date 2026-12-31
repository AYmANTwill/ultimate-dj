"""
Track identity: is this the same music, written another way?

Three levels, because a DJ needs all three:

    song        what the crowd recognises: "Around the World"
    recording   one precise version of it: original, extended, X remix, live
    name        how one source spells that recording

Two names are compared with every clue at hand and get one of four answers:
SAME (same recording), VERSION (same song, other version), DIFFERENT, or
MAYBE: not enough to decide, never merged, worth listening to.

    parse(artist, title)      -> TrackName
    compare(a, b)             -> Match(relation, confidence, why)
    fingerprint(path), listen(a, b)   the same question asked to the audio
    Catalogue(conn).resolve() -> ids of the song and recording, created when
                                 the music is new

Clues, strongest first: ISRC, audio fingerprint when files are available,
then title, artists, version and duration.
"""
from __future__ import annotations

import re
import sqlite3
import subprocess
import unicodedata
from contextlib import contextmanager, nullcontext
from difflib import SequenceMatcher
from typing import NamedTuple

import numpy as np

SAME, VERSION, MAYBE, DIFFERENT = "same", "version", "maybe", "different"

# Words that name a version. The plain original has no kind.
_KINDS = (
    ("karaoke", r"karaoke|backing track|made famous by|in the style of"),
    ("cover", r"cover|tribute"),
    ("live", r"live(?: at| @| from| in)?|unplugged"),
    ("instrumental", r"instrumental"),
    ("acapella", r"a ?cappella|acapella|vocals only"),
    ("sped up", r"sped ?up|nightcore|speed ?up"),
    ("slowed", r"slowed(?: ?(?:\+|and|&) ?reverb)?"),
    ("extended", r"extended|12[\"'”]?(?: inch)?|club mix"),
    ("radio", r"radio|7[\"'”]+(?: inch)?|short(?: edit| version)?|single (?:edit|version)"),
    ("demo", r"demo"),
    ("vip", r"vip"),
    ("dub", r"dub"),
    ("remix", r"re-?mix|rmx|re-?work|flip|re-?fix|mix"),
    ("bootleg", r"bootleg|boot|mash ?-?up|edit|tool"),
)
_KIND_RE = [(kind, re.compile(rf"\b(?:{words})(?!\w)", re.I))
            for kind, words in _KINDS]
# Version words trusted even when nothing separates them from the title.
_BARE_KIND_RE = re.compile(
    r"^(.+\S)\s+(dub|vip|instrumental|acapella|bootleg|remix|rmx)$", re.I)
_ORIGINAL_RE = re.compile(
    r"^(?:the )?(?:original|album|main)(?: (?:mix|version|edit))?$", re.I)
_REMASTER_RE = re.compile(r"\bre-?master(?:ed)?\b|\b(?:19|20)\d\d\b", re.I)

# Uploads carry advertising that says nothing about the music.
_NOISE_RE = re.compile(
    r"\b(?:official|lyrics?|video|visuali[sz]er|audio|hd|hq|4k|"
    r"free ?(?:dl|download)|out now|premi[eè]re|unreleased|teaser|"
    r"full (?:track|version|ep)|exclusive|explicit|clean)\b|"
    r"\b[A-Z]{2,}[A-Z0-9]*[ -]?\d{2,4}[A-Z]?\b|\.(?:mp3|wav|flac|m4a|aiff?)$",
    re.I)
_FEAT_RE = re.compile(r"\b(?:feat|ft|featuring|with|w/)\b\.? *", re.I)
_ARTIST_SPLIT_RE = re.compile(
    r"\s*(?:,|;|&|\+|/|\bx\b|\band\b|\bvs\.?|\bb2b\b|"
    r"\bfeat\b\.?|\bft\b\.?|\bfeaturing\b|\bpres\.?(?:ents)?\b)\s*", re.I)
_GROUP_RE = re.compile(r"[(\[{【]([^()\[\]{}【】]*)[)\]}】]")


class TrackName(NamedTuple):
    song: str                     # comparable title, version removed
    artists: frozenset[str]
    kind: str                     # "" for the original
    by: frozenset[str]            # who made the remix / edit
    duration: float
    isrc: str


class Match(NamedTuple):
    relation: str
    confidence: float
    why: str


def _plain(text: str) -> str:
    """Lowercase letters and digits only, accents and look-alikes folded."""
    text = (text or "").replace("ø", "o").replace("Ø", "o").replace(
        "$", "s").replace("ß", "ss").replace("æ", "ae").replace("Æ", "ae")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = text.replace("&", " and ").replace("'", "").replace("’", "")
    return " ".join(re.findall(r"\w+", text.replace("_", " ")))


def _people(text: str) -> frozenset[str]:
    names = (_plain(re.sub(r"\((?:uk|us|fr|de|it|be|nl|br)\)", "", n,
                           flags=re.I))
             for n in _ARTIST_SPLIT_RE.split(text or ""))
    return frozenset(n for n in names if n)


def _read_version(text: str) -> tuple[str, frozenset[str]] | None:
    """('remix', {'fisher'}) for 'FISHER Remix', None when `text` does not
    describe a version."""
    text = " ".join(text.split()).strip(" -")
    if _ORIGINAL_RE.match(text):
        return "", frozenset()
    found = [(kind, m) for kind, pattern in _KIND_RE
             if (m := pattern.search(text))]
    if not found:
        return ("", frozenset()) if _REMASTER_RE.search(text) else None
    who = text
    for _, pattern in _KIND_RE:
        who = pattern.sub(" ", who)
    who = _REMASTER_RE.sub(" ", who)
    who = re.sub(r"\b(?:version|original|the|official|vocal|club|hard|"
                 r"schranz|techno|house|garage|trance|rave|hardstyle)\b", " ",
                 who, flags=re.I)
    kinds = [kind for kind, _ in found]
    by = _people(who)
    # "X Extended Remix" is X's remix; "Extended Mix" is the long original.
    if by and any(k in kinds for k in ("remix", "bootleg")):
        return ("remix" if "remix" in kinds else "bootleg"), by
    kinds = [k for k in kinds if k != "remix"] or kinds
    if len(kinds) > 1:
        kinds = [k for k in kinds if k != "bootleg"] or kinds
    return kinds[0], frozenset() if kinds[0] in ("live", "cover") else by


def parse(artist: str, title: str, *, duration: float = 0.0,
          isrc: str = "") -> TrackName:
    """Read a name as any site may write it. `artist` may be empty when the
    title holds everything ("Artist - Title (X Remix) [FREE DL]")."""
    title = re.sub(r"\.(?:mp3|wav|flac|m4a|aiff?)$", "",
                   (title or "").replace("–", "-").replace("—", "-").strip(),
                   flags=re.I)
    title = re.sub(r"^\d{1,3}\s*[-_.]\s*", "", title)
    title = re.sub(r"^(?:premi[eè]re|exclusive|out now|free ?dl|track of the "
                   r"day)\s*[:：|]\s*", "", title, flags=re.I)
    people = _people(artist)
    kind, by, guests = "", frozenset(), frozenset()

    def take(text: str) -> bool:
        """Use a piece of the title that is not the song's name."""
        nonlocal kind, by, guests
        if _FEAT_RE.match(text.strip()):
            guests |= _people(_FEAT_RE.sub("", text, count=1))
            return True
        version = _read_version(text)
        if version is not None:
            if version[0] and (not kind or version[1]):
                kind, by = version
            return True
        return not _plain(_NOISE_RE.sub(" ", text))

    for group in _GROUP_RE.findall(title):
        if take(group):
            title = title.replace(group, " ", 1)
    title = re.sub(r"[(\[{【]\s*[)\]}】]", " ", title)
    pieces = [p for p in re.split(r"\s+-\s+|\s+-$|^-\s+", title) if p.strip()]
    pieces = [p for p in pieces if _plain(_NOISE_RE.sub(" ", p))] or pieces
    while len(pieces) > 1:
        # "N4TEE - Shineye Dub" without a separate artist is artist - title.
        version = _read_version(pieces[-1])
        if (len(pieces) == 2 and not people and version and version[1]) \
                or not take(pieces[-1]):
            break
        pieces.pop()
    if len(pieces) > 1:
        lead = _people(pieces[0])
        if not people or lead & people:
            people |= lead
            pieces = pieces[1:]
    song = " ".join(pieces)
    if (feat := re.search(r"\s+(?:feat|ft|featuring)\b\.?\s+(.+)$", song,
                          re.I)):
        guests |= _people(feat.group(1))
        song = song[:feat.start()]
    if not kind and (bare := _BARE_KIND_RE.match(
            _NOISE_RE.sub(" ", song).strip())):
        song = bare.group(1)
        kind, by = _read_version(bare.group(2)) or ("", frozenset())
    song = _plain(_NOISE_RE.sub(" ", song)) or _plain(song)
    return TrackName(song, people | guests, kind, by, float(duration or 0),
                     (isrc or "").upper().replace("-", ""))


_ALIKE = 0.85


def _alike(a: str, b: str) -> float:
    """Similarity of two plain names, 0 when they cannot reach _ALIKE."""
    if a == b:
        return 1.0
    short, long = sorted((a.replace(" ", ""), b.replace(" ", "")), key=len)
    if short == long:
        return 1.0
    if 2 * len(short) < _ALIKE * (len(short) + len(long)):
        return 0.0                         # too different in length to reach it
    matcher = SequenceMatcher(None, short, long, autojunk=False)
    return matcher.ratio() if matcher.quick_ratio() >= _ALIKE else 0.0


def _share(a: frozenset[str], b: frozenset[str]) -> float:
    """1 when the smaller list of people is inside the other one."""
    if not a or not b:
        return 0.5                                   # one source is silent
    small, big = sorted((a, b), key=len)
    return sum(max(_alike(x, y) >= 0.85 for y in big) for x in small) \
        / len(small)


def _strangers(a: frozenset[str], b: frozenset[str]) -> bool:
    """Someone in one list has no counterpart in the other."""
    small, big = sorted((a, b), key=len)
    return any(max((_alike(x, y) for y in small), default=0.0) < 0.85
               for x in big)


def compare(a: TrackName, b: TrackName) -> Match:
    """Relation between two names, from the text alone."""
    if a.isrc and a.isrc == b.isrc:
        return Match(SAME, 0.99, "même code ISRC")
    title = _alike(a.song, b.song) if a.song and b.song else 0.0
    if re.findall(r"\d+", a.song) != re.findall(r"\d+", b.song):
        title = 0.0                        # "Part 3" is not "Part 4"
    if title < _ALIKE:
        return Match(DIFFERENT, 1.0, "titre différent")
    gap = abs(a.duration - b.duration) if a.duration and b.duration else None
    # A remixer is often credited as an artist, or the other way round.
    people = max(_share(a.artists, b.artists),
                 _share(a.artists | a.by, b.artists | b.by)
                 if a.by or b.by else 0.0)
    if a.artists and b.artists:
        if people < 0.5:
            return Match(DIFFERENT, 1.0, "artistes différents")
        sure = title * (0.6 + 0.4 * people)
    else:
        # One side has no artist: the title must speak for itself.
        telling = title == 1.0 and (
            (gap is not None and gap <= 3) or len(a.song.split()) >= 3)
        if not telling:
            return Match(MAYBE, 0.4, "même titre, artiste inconnu")
        sure = 0.75

    if a.kind != b.kind or (a.by and b.by and _share(a.by, b.by) < 0.5):
        names = [f"{t.kind or 'original'}"
                 + (f" par {', '.join(sorted(t.by))}" if t.by else "")
                 for t in (a, b)]
        return Match(VERSION, sure, " / ".join(names))
    if a.isrc and b.isrc and _strangers(a.artists, b.artists):
        # Two codes and a guest only one of them credits: "X with Sean Paul".
        return Match(VERSION, sure, "invités différents")
    if gap is not None:
        if gap > max(12.0, 0.06 * max(a.duration, b.duration)):
            return Match(VERSION, sure, f"même nom mais {gap:.0f} s d'écart")
        sure = min(1.0, sure + 0.05)
    return Match(SAME, sure, "même titre, mêmes artistes, même version")


# ── Audio ────────────────────────────────────────────────────────

_FP_RATE = 8.0               # Chromaprint gives about 8 codes per second
_FP_BIT_ERRORS = 10          # out of 32: same sound despite encoding
_FP_MIN_CODES = 80           # ten seconds in common mean something


def fingerprint(path: str) -> np.ndarray:
    """Chromaprint codes of a whole file. Read-only."""
    from app.config import get_ffmpeg
    done = subprocess.run(
        [get_ffmpeg(), "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "1",
         "-ar", "11025", "-f", "chromaprint", "-fp_format", "raw", "pipe:1"],
        capture_output=True, timeout=120, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return np.frombuffer(done.stdout, dtype="<u4")


def _overlap(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """(share of the shorter track found in the longer one, share of the
    longer one covered), at the best alignment."""
    if len(a) > len(b):
        a, b = b, a
    if len(a) < _FP_MIN_CODES:
        return 0.0, 0.0
    # Rare identical codes vote for an offset, then only the best are heard.
    where: dict[int, list[int]] = {}
    for i, code in enumerate(b.tolist()):
        where.setdefault(code >> 12, []).append(i)
    votes: dict[int, int] = {}
    for i, code in enumerate(a.tolist()):
        hits = where.get(code >> 12, ())
        if len(hits) <= 20:
            for j in hits:
                votes[j - i] = votes.get(j - i, 0) + 1
    best = 0
    for offset in sorted(votes, key=votes.get, reverse=True)[:8]:
        start, end = max(0, -offset), min(len(a), len(b) - offset)
        if end - start < _FP_MIN_CODES:
            continue
        errors = np.bitwise_count(a[start:end] ^ b[start + offset:end + offset])
        best = max(best, int((errors <= _FP_BIT_ERRORS).sum()))
    return best / len(a), best / len(b)


def listen(a: np.ndarray, b: np.ndarray) -> Match:
    """Relation between two fingerprints."""
    short, long = _overlap(a, b)
    if long >= 0.7:
        return Match(SAME, long, f"{long:.0%} du son en commun")
    if short >= 0.25:
        return Match(VERSION, short, f"{short:.0%} du son en commun")
    return Match(DIFFERENT, 1 - short, "sons différents")


def decide(text: Match, audio: Match) -> Match:
    """Both judges together. Sound proves that two files are the same; it
    cannot link a remix to its original, which only shares the name."""
    if audio.relation == SAME:
        return audio
    if text.relation == VERSION:
        return text
    if audio.relation == VERSION:
        return Match(VERSION, audio.confidence, audio.why)
    if text.relation == SAME:
        return Match(DIFFERENT, 0.9, "même nom, mais sons différents")
    return audio


# ── Catalogue ────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS id_songs (
    id INTEGER PRIMARY KEY, song TEXT NOT NULL, artists TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS id_recordings (
    id INTEGER PRIMARY KEY, song_id INTEGER NOT NULL REFERENCES id_songs(id),
    kind TEXT NOT NULL, made_by TEXT NOT NULL, duration REAL);
CREATE TABLE IF NOT EXISTS id_names (
    source TEXT NOT NULL, source_id TEXT NOT NULL,
    recording_id INTEGER NOT NULL REFERENCES id_recordings(id),
    artist TEXT, title TEXT, duration REAL, isrc TEXT,
    song TEXT NOT NULL, artists TEXT NOT NULL, kind TEXT NOT NULL,
    made_by TEXT NOT NULL, confidence REAL NOT NULL, why TEXT NOT NULL,
    PRIMARY KEY (source, source_id));
CREATE INDEX IF NOT EXISTS idx_id_names_isrc ON id_names(isrc)
    WHERE isrc != '';
CREATE INDEX IF NOT EXISTS idx_id_names_recording ON id_names(recording_id);
CREATE INDEX IF NOT EXISTS idx_id_recordings_song ON id_recordings(song_id);
CREATE TABLE IF NOT EXISTS id_keys (
    key TEXT NOT NULL, recording_id INTEGER NOT NULL,
    PRIMARY KEY (key, recording_id)) WITHOUT ROWID;
"""
_MAX_CANDIDATES = 300


class Resolved(NamedTuple):
    song_id: int
    recording_id: int
    is_new: bool
    confidence: float
    why: str


def _keys(name: TrackName) -> set[str]:
    """Short codes two spellings of one song should share: comparing a new
    name with a few candidates instead of the whole catalogue."""
    packed = name.song.replace(" ", "")
    words = sorted(name.song.split(), key=len, reverse=True)[:2]
    keys = {f"t:{packed[:6]}", f"e:{packed[-6:]}"}
    for person in name.artists:
        keys |= {f"a:{person.replace(' ', '')[:5]}:{w[:4]}" for w in words}
    return keys


def _join(people: frozenset[str]) -> str:
    return "|".join(sorted(people))


def _split(text: str) -> frozenset[str]:
    return frozenset(text.split("|")) - {""}


class Catalogue:
    """Songs and recordings met so far, across every source."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self._in_bulk = False
        conn.executescript(_SCHEMA)

    @contextmanager
    def bulk(self):
        """One transaction for many resolve() calls: much faster on disk."""
        with self.conn:
            self._in_bulk = True
            try:
                yield self
            finally:
                self._in_bulk = False

    def resolve(self, source: str, source_id: str, artist: str, title: str,
                *, duration: float = 0.0, isrc: str = "") -> Resolved:
        """Identify one name, adding it to the catalogue. Idempotent."""
        known = self.conn.execute(
            "SELECT r.song_id, r.id, n.confidence, n.why FROM id_names n "
            "JOIN id_recordings r ON r.id = n.recording_id "
            "WHERE n.source = ? AND n.source_id = ?",
            (source, source_id)).fetchone()
        if known:
            return Resolved(known[0], known[1], False, known[2], known[3])
        name = parse(artist, title, duration=duration, isrc=isrc)
        best = self._best(name)
        with nullcontext() if self._in_bulk else self.conn:
            if best and best[0].relation == SAME:
                match, recording, song = best
            else:
                song = best[2] if best else self._add_song(name)
                match = best[0] if best else Match(SAME, 1.0, "nouveau")
                recording = self.conn.execute(
                    "INSERT INTO id_recordings (song_id, kind, made_by, "
                    "duration) VALUES (?, ?, ?, ?)",
                    (song, name.kind, _join(name.by),
                     name.duration or None)).lastrowid
            self.conn.execute(
                "INSERT INTO id_names VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (source, source_id, recording, artist, title, name.duration,
                 name.isrc, name.song, _join(name.artists), name.kind,
                 _join(name.by), match.confidence, match.why))
            self.conn.executemany(
                "INSERT OR IGNORE INTO id_keys VALUES (?, ?)",
                [(key, recording) for key in _keys(name)])
        return Resolved(song, recording, not best or best[0].relation != SAME,
                        match.confidence, match.why)

    def _add_song(self, name: TrackName) -> int:
        return self.conn.execute(
            "INSERT INTO id_songs (song, artists) VALUES (?, ?)",
            (name.song, _join(name.artists))).lastrowid

    def _best(self, name: TrackName) -> tuple[Match, int, int] | None:
        """(match, recording, song) of the closest known recording."""
        rows = self.conn.execute(
            "SELECT recording_id FROM id_names WHERE isrc = ? AND isrc != ''",
            (name.isrc,)).fetchall()
        keys = sorted(_keys(name))
        marks = ",".join("?" * len(keys))
        rows += self.conn.execute(
            f"SELECT recording_id FROM id_keys WHERE key IN ({marks}) "
            "GROUP BY recording_id ORDER BY COUNT(*) DESC LIMIT ?",
            (*keys, _MAX_CANDIDATES)).fetchall()
        ids = list(dict.fromkeys(r[0] for r in rows))
        if not ids:
            return None
        marks = ",".join("?" * len(ids))
        best: tuple[Match, int, int] | None = None
        for r in self.conn.execute(
                "SELECT n.song, n.artists, n.kind, n.made_by, n.duration, "
                "n.isrc, n.recording_id, r.song_id FROM id_names n "
                "JOIN id_recordings r ON r.id = n.recording_id "
                f"WHERE n.recording_id IN ({marks})", ids):
            match = compare(name, TrackName(
                r[0], _split(r[1]), r[2], _split(r[3]), r[4] or 0.0, r[5]))
            rank = (match.relation == SAME, match.confidence)
            if match.relation in (SAME, VERSION) and (
                    best is None or rank > (best[0].relation == SAME,
                                            best[0].confidence)):
                best = (match, r[6], r[7])
        return best
