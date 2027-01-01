"""
What to play next, learned from the DJ's own Rekordbox sets.

Every transition ever played is an example: this track was chosen over all
the others in the library. A small ranking model (conditional logit) learns
how much tempo, key, crates and habits weigh in those choices.

Measured on later sets it had never seen, the track really played next is in
its top 10 about half of the time, against 18 % for the former hand-written
score (docs/PROJECT_MAP.md, 2026-12-31).

    suggest(conn, track, played, limit, criteria) -> [Suggestion] or None
    score(conn, a, b)                   -> 0-100 or None

None means "not enough history": callers fall back to transition_score().
A score of 70 means the pairing suits the DJ better than 70 % of the
transitions he really played.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import NamedTuple

import numpy as np

from app.config import DATA_DIR, to_camelot
from app.engine import mood
from app.logger import log_info, log_warning

_MODEL_FILE = DATA_DIR / "models" / "next_track.json"
_VERSION = 3

FEATURES = ("bpm_gap", "bpm_gap_small", "bpm_up", "key_gap", "same_folder",
            "played_together", "times_played", "played_recently",
            "set_folder", "set_bpm_gap", "mood_near", "mood_set")

# What the DJ can switch on and off, and the signals behind each.
CRITERIA = {
    "history": ("played_together", "times_played", "played_recently"),
    "tempo": ("bpm_gap", "bpm_gap_small", "bpm_up", "set_bpm_gap"),
    "key": ("key_gap",),
    "folder": ("same_folder", "set_folder"),
    "mood": ("mood_near", "mood_set"),
}
# Mood repeats what well-kept folders already say, so it is off by default. It
# takes over from them when folders are ignored.
DEFAULT_CRITERIA = frozenset({"history", "tempo", "key", "folder"})
_SAMPLE = 400                # real transitions kept to grade any criteria

_MOOD_NEAR = 95              # closest 5 % of the library

# What the DJ wants to do with the floor (planner.GOALS). "hold" is the plain
# ranking. Energy steps are on the 0-10 scale of engine.mood.
_GOAL_STEP = {"lift": 1.5, "rest": -2.5, "tease": -1.0, "end": -1.5,
              "shock": 1.0}
_GOAL_POINTS = 100.0         # weight of a goal, in points of score
_STEP_WIDTH = 2.5            # this far from the wanted step, no help left
_BRIDGE_STRETCH = 0.03

_MIN_SET = 4                 # shorter sessions are tests, not sets
_MIN_MOVES = 150             # below that, habits are not measurable
_WARM_UP_SETS = 3            # habits need some past before we learn from them
_RETRAIN_GROWTH = 1.05
_NEGATIVES = 60
_WINDOW = 8                  # tracks this close in a set go together
_CONTEXT = 5
_CACHE_SECONDS = 600


class Suggestion(NamedTuple):
    track: dict
    score: float
    reason: str


class _Library:
    """Track properties as arrays."""

    def __init__(self, tracks: list[dict]) -> None:
        from app.engine.library import _normalise_title
        self.tracks = tracks
        self.index = {_norm(t["path"]): i for i, t in enumerate(tracks)}
        self.tempo = np.log2([float(t["bpm"]) for t in tracks])
        self.energy = np.array([float(t.get("energy") or np.nan)
                                for t in tracks])
        codes = [to_camelot(t.get("camelot") or "") for t in tracks]
        self.key = np.array([0 if c == "?" else int(c[:-1]) for c in codes])
        self.mode = np.array([c[-1] for c in codes])
        self.folder = np.unique([os.path.dirname(t["path"]) for t in tracks],
                                return_inverse=True)[1]
        self.name = np.unique([_normalise_title(t.get("title") or "")
                               or t["path"] for t in tracks],
                              return_inverse=True)[1]

        vectors = [mood.unpack(t.get("mood_vec")) for t in tracks]
        heard = [v for v in vectors if v is not None]
        # Centred on this library: what makes a track stand out in it.
        centre = np.mean(heard, axis=0) if heard else 0.0
        self.mood = np.zeros((len(tracks), 512), dtype=np.float32)
        for i, v in enumerate(vectors):
            if v is not None:
                v = v - centre
                self.mood[i] = v / (np.linalg.norm(v) + 1e-9)

    def key_gap(self, a: int) -> np.ndarray:
        """Steps on the Camelot wheel, 3 when a key is unknown."""
        gap = (self.key - self.key[a]) % 12
        gap = np.minimum(gap, 12 - gap) + (self.mode != self.mode[a])
        known = (self.key > 0) & (self.key[a] > 0)
        return np.where(known, np.minimum(gap, 4), 3)


class _Habits:
    """What past sets say about each track and pair."""

    def __init__(self, size: int) -> None:
        self.together = np.zeros((size, size), dtype=np.float32)
        self.moves = np.zeros((size, size), dtype=np.int16)
        self.plays = np.zeros(size)
        self.last = np.full(size, -1e3)
        self.sets = 0

    def add(self, played: list[int]) -> None:
        for i, a in enumerate(played):
            for distance, b in enumerate(played[i + 1:i + 1 + _WINDOW], 1):
                if a != b:
                    self.together[a, b] += 1.0 / distance
                    self.together[b, a] += 1.0 / distance
        for a, b in zip(played, played[1:]):
            self.moves[a, b] += 1
        unique = list(set(played))
        self.plays[unique] += 1
        self.last[unique] = self.sets
        self.sets += 1


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def _features(lib: _Library, habits: _Habits, played: list[int]) -> np.ndarray:
    """(tracks, FEATURES): every track as a follower of played[-1]."""
    current, recent = played[-1], played[-_CONTEXT:]
    one_percent = np.log2(1.01)
    step = lib.tempo - lib.tempo[current]
    # Half and double time mix, at a small cost.
    gap = np.minimum(np.abs(step), np.minimum(
        np.abs(step - 1), np.abs(step + 1)) + 0.03) / one_percent
    drift = np.abs(lib.tempo - lib.tempo[recent].mean()) / one_percent
    return np.stack([
        np.minimum(gap, 15), np.minimum(gap, 2),
        np.clip(step / one_percent, -5, 5), lib.key_gap(current),
        lib.folder == lib.folder[current],
        np.log1p(habits.together[current]), np.log1p(habits.plays),
        np.exp((habits.last - habits.sets) / 8.0),
        (lib.folder[:, None] == lib.folder[recent]).mean(axis=1),
        np.minimum(drift, 15),
        lib.mood @ lib.mood[current],
        lib.mood @ lib.mood[recent].mean(axis=0),
    ], axis=1).astype(np.float64)


def _playable(lib: _Library, played: list[int]) -> np.ndarray:
    """Tracks not played yet, other copies of played tracks excluded."""
    return ~np.isin(lib.name, lib.name[played])


def _to_sets(lib: _Library, history: list[dict]) -> list[list[int]]:
    sets = []
    for session in history:
        played: list[int] = []
        for track in session["tracks"]:
            i = lib.index.get(_norm(track["path"]))
            if i is not None and (not played or played[-1] != i):
                played.append(i)
        if len(played) >= _MIN_SET:
            sets.append(played)
    return sets


def _examples(lib: _Library, sets: list[list[int]]) -> np.ndarray:
    """(moves, 1 + _NEGATIVES, FEATURES): the track played, then random
    ones. Habits only include what came BEFORE each set."""
    rng = np.random.default_rng(0)
    habits, rows = _Habits(len(lib.tracks)), []
    for number, played in enumerate(sets):
        if number >= _WARM_UP_SETS:
            for i in range(1, len(played)):
                playable = _playable(lib, played[:i])
                if not playable[played[i]]:
                    continue
                playable[played[i]] = False
                others = rng.choice(np.flatnonzero(playable), _NEGATIVES)
                table = _features(lib, habits, played[:i])
                rows.append(table[[played[i], *others]])
        habits.add(played)
    return np.array(rows).reshape(-1, 1 + _NEGATIVES, len(FEATURES))


def _fit(examples: np.ndarray, steps: int = 400) -> np.ndarray:
    """Weights making the played track win its softmax (Adam, L2)."""
    flat = examples.reshape(-1, examples.shape[-1])
    spread = flat.std(axis=0) + 1e-6
    x = (examples - flat.mean(axis=0)) / spread
    w = np.zeros(x.shape[-1])
    mean, var = np.zeros_like(w), np.zeros_like(w)
    for t in range(1, steps + 1):
        u = x @ w
        p = np.exp(u - u.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        expected = np.einsum("mk,mkf->mf", p, x)
        grad = (expected - x[:, 0]).mean(axis=0) + 4e-3 * w
        mean = 0.9 * mean + 0.1 * grad
        var = 0.99 * var + 0.01 * grad ** 2
        w -= 0.05 * (mean / (1 - 0.9 ** t)
                     / (np.sqrt(var / (1 - 0.99 ** t)) + 1e-9))
    return w / spread


class Recommender:
    """The DJ's habits, and one set of weights per choice of criteria."""

    def __init__(self, tracks: list[dict], history: list[dict],
                 saved: dict | None = None) -> None:
        self.lib = _Library(tracks)
        self._sets = _to_sets(self.lib, history)
        self.moves = sum(len(s) - 1 for s in self._sets)
        if self.moves < _MIN_MOVES:
            raise ValueError(f"only {self.moves} transitions in the history")
        self._examples: np.ndarray | None = None
        self._training = threading.Lock()
        self.heard = int((np.abs(self.lib.mood).sum(axis=1) > 0).sum())
        if (saved and saved.get("version") == _VERSION
                and self.moves <= saved["moves"] * _RETRAIN_GROWTH
                and self.heard <= saved["heard"] * _RETRAIN_GROWTH):
            self.trained_on = saved["moves"]
            self.heard = saved["heard"]
            self.weights = {frozenset(k.split("+")): np.array(w)
                            for k, w in saved["weights"].items()}
            self.sample = np.array(saved["sample"])
        else:
            self.trained_on = self.moves
            self.weights = {}
            real = self._load_examples()[:, 0]
            step = max(1, len(real) // _SAMPLE)
            self.sample = np.round(real[::step], 3)
            self._weights_for(DEFAULT_CRITERIA)
        self.habits = _Habits(len(tracks))
        for played in self._sets:
            self.habits.add(played)

    def _load_examples(self) -> np.ndarray:
        if self._examples is None:
            self._examples = _examples(self.lib, self._sets)
        return self._examples

    def _weights_for(self, criteria: frozenset[str]) -> np.ndarray:
        """Learned for these criteria alone: without folders, tempo and mood
        have to weigh more. Trained once, a few seconds, then kept."""
        with self._training:
            if criteria not in self.weights:
                kept = [i for i, name in enumerate(FEATURES)
                        if any(name in CRITERIA[c] for c in criteria)]
                weights = np.zeros(len(FEATURES))
                weights[kept] = _fit(self._load_examples()[:, :, kept])
                self.weights[criteria] = weights
            return self.weights[criteria]

    def saved(self) -> dict:
        return {"version": _VERSION, "moves": self.trained_on,
                "heard": self.heard,
                "weights": {"+".join(sorted(k)): w.tolist()
                            for k, w in self.weights.items()},
                "sample": self.sample.tolist()}

    def _indexes(self, tracks: list[dict]) -> list[int]:
        found = (self.lib.index.get(_norm(t["path"])) for t in tracks)
        return [i for i in found if i is not None]

    def _serves(self, a: int, goal: str) -> np.ndarray:
        """0-1, how well each track serves a goal after track a."""
        lib = self.lib
        step = np.nan_to_num(lib.energy - lib.energy[a])
        fit = np.clip(1 - np.abs(step - _GOAL_STEP.get(goal, 0.0))
                      / _STEP_WIDTH, 0, 1)
        if goal == "shock":              # louder AND from somewhere else
            away = 1 - np.clip(lib.mood @ lib.mood[a], 0, 1)
            fit = (fit + away) / 2
        return fit

    def _allowed(self, a: int, goal: str) -> np.ndarray:
        """Tracks that can serve the goal at all."""
        lib = self.lib
        if goal == "style":
            return lib.folder != lib.folder[a]
        if goal == "tempo":
            from app.engine import planner
            links = [planner.bridge(float(lib.tracks[a]["bpm"]),
                                    float(t["bpm"])) for t in lib.tracks]
            return np.array([bool(
                link and link.ratio != 1
                and abs(link.stretch) <= _BRIDGE_STRETCH) for link in links])
        return np.ones(len(lib.tracks), dtype=bool)

    def rate(self, played: list[int],
             criteria: frozenset[str] | None = None, goal: str = "hold"
             ) -> tuple[np.ndarray, np.ndarray]:
        """(utility, score) of every track after played[-1], 👍 / 👎
        included. Scores stop at 100; utility ranks without ties."""
        criteria = criteria or DEFAULT_CRITERIA
        # These two leave the crate, or the tempo, on purpose.
        criteria = (criteria - {"style": {"folder"},
                                "tempo": {"folder", "tempo"}}.get(goal, set())
                    or frozenset({"key"}))
        weights = self._weights_for(criteria)
        out = _features(self.lib, self.habits, played) @ weights
        scale = np.percentile(self.sample @ weights, np.arange(101))
        point = (scale[90] - scale[10]) / 100
        for path, points in _votes(
                self.lib.tracks[played[-1]]["path"]).items():
            i = self.lib.index.get(_norm(path))
            if i is not None:
                out[i] += points * point
        if goal in _GOAL_STEP:
            out = out + _GOAL_POINTS * point * (
                self._serves(played[-1], goal) - 1)
        return out, np.interp(out, scale, np.arange(101))

    def suggest(self, track: dict, played: list[dict] = (),
                limit: int = 10, criteria: frozenset[str] | None = None,
                goal: str = "hold") -> list[Suggestion] | None:
        current = self._indexes([track])
        if not current:
            return None
        before = [i for i in self._indexes(played) if i != current[0]]
        order = [*before, current[0]]
        utility, scores = self.rate(order, criteria, goal)
        utility[~(_playable(self.lib, order)
                  & self._allowed(order[-1], goal))] = -np.inf
        out, names = [], set()
        for i in np.argsort(-utility):
            if len(out) == limit or utility[i] == -np.inf:
                break
            if self.lib.name[i] not in names:
                names.add(self.lib.name[i])
                out.append(Suggestion(self.lib.tracks[i],
                                      round(float(scores[i]), 1),
                                      self.reason(order[-1], int(i), goal)))
        return out

    def score(self, a: dict, b: dict) -> float | None:
        pair = self._indexes([a]) + self._indexes([b])
        if len(pair) < 2:
            return None
        return round(float(
            self.rate(pair[:1])[1][pair[1]]), 1)

    def _goal_fact(self, a: int, b: int, goal: str) -> str:
        """What the DJ asked for, when this track really brings it."""
        lib = self.lib
        step = lib.energy[b] - lib.energy[a]
        if goal in _GOAL_STEP and step * _GOAL_STEP[goal] > 0.25:
            return f"énergie {step:+.1f}".replace(".", ",")
        if goal == "style":
            return "autre dossier"
        if goal == "tempo":
            from app.engine import planner
            return planner.bridge(float(lib.tracks[a]["bpm"]),
                                  float(lib.tracks[b]["bpm"])).name
        return ""

    def reason(self, a: int, b: int, goal: str = "hold") -> str:
        """Why b after a, strongest fact first."""
        lib, habits = self.lib, self.habits
        asked = self._goal_fact(a, b, goal)
        facts = [asked] if asked else []
        moves = int(habits.moves[a, b])
        if moves:
            facts.append(f"déjà enchaînés {moves}×")
        elif habits.together[a, b] > 0:
            facts.append("déjà joués dans le même set")
        gap = float(lib.tracks[b]["bpm"]) - float(lib.tracks[a]["bpm"])
        if abs(gap) < 0.5:
            facts.append("même tempo")
        elif abs(gap) <= 8:
            facts.append(f"{gap:+.0f} BPM")
        elif abs(abs(lib.tempo[b] - lib.tempo[a]) - 1) < 0.05:
            facts.append("double tempo")
        if lib.key_gap(a)[b] <= 1:
            facts.append("clé compatible")
        near = lib.mood @ lib.mood[a]
        if near[b] > 0 and near[b] >= np.percentile(near, _MOOD_NEAR):
            facts.append("ambiance proche")
        if lib.folder[a] == lib.folder[b]:
            facts.append("même dossier")
        if habits.plays[b] >= 3:
            facts.append(f"joué dans {int(habits.plays[b])} sets")
        return " · ".join(facts[:4])


def _votes(path: str) -> dict[str, float]:
    """{next track: points} from the 👍 / 👎 given after `path`."""
    from app.engine import feedback, library
    rows = library.get_connection().execute(
        "SELECT path_b FROM transition_feedback WHERE path_a = ?",
        (path,)).fetchall()
    return {r[0]: feedback.score_modifier(path, r[0]) for r in rows}


# ── Shared instance ──────────────────────────────────────────────

_lock = threading.Lock()
_model: Recommender | None = None
_built: tuple | None = None          # library state the model was built on
_built_at = 0.0


def get(conn: sqlite3.Connection) -> Recommender | None:
    """The recommender, None without enough history.

    The first call takes a few seconds: use a worker thread. Later ones
    answer at once; new sets are picked up in the background."""
    global _built_at
    state = tuple(conn.execute(
        "SELECT COUNT(*), MAX(added_at), COUNT(mood_vec) / 100 FROM tracks "
        "WHERE COALESCE(source, 'user') = 'user'").fetchone())
    with _lock:
        if state != _built:
            _build(conn, state)
        elif time.time() - _built_at > _CACHE_SECONDS:
            _built_at = time.time()
            threading.Thread(target=_refresh, args=(state,), daemon=True,
                             name="recommender").start()
        return _model


def _refresh(state: tuple) -> None:
    from app.engine.library import get_connection
    _build(get_connection(), state)


def _save(model: Recommender) -> None:
    _MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    _MODEL_FILE.write_text(json.dumps(model.saved()), encoding="utf8")


def _build(conn: sqlite3.Connection, state: tuple) -> None:
    global _model, _built, _built_at
    from app.engine import rekordbox_bridge
    from app.engine.library import all_tracks
    model = None
    try:
        tracks = [t for t in all_tracks(conn) if (t.get("bpm") or 0) > 0]
        saved = (json.loads(_MODEL_FILE.read_text(encoding="utf8"))
                 if _MODEL_FILE.exists() else None)
        model = Recommender(tracks, rekordbox_bridge.play_history(), saved)
        if saved != model.saved():
            _save(model)
            log_info(f"recommender: trained on {model.moves} transitions")
    except ValueError as e:
        log_info(f"recommender: off, {e}")
    except Exception as e:
        log_warning(f"recommender: unavailable, {e}")
    _model, _built, _built_at = model, state, time.time()


def suggest(conn: sqlite3.Connection, track: dict, played: list[dict] = (),
            limit: int = 10, criteria: frozenset[str] | None = None,
            goal: str = "hold") -> list[Suggestion] | None:
    model = get(conn)
    if model is None:
        return None
    known = len(model.weights)
    found = model.suggest(track, played, limit, criteria, goal)
    if len(model.weights) > known:
        _save(model)
    return found


def score(conn: sqlite3.Connection, a: dict, b: dict) -> float | None:
    # Any loaded model will do: screens call this while drawing.
    model = _model or get(conn)
    return model.score(a, b) if model else None
