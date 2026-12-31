"""
Two-deck audio player with real beat sync.

Both decks are mixed inside ONE output stream, so they share one clock:
once their beats line up they cannot drift apart.

    load(deck, path)                    decode without playing (blocks)
    play(deck, path, start_seconds)     returns at once; the sound starts as
                                        soon as the track is decoded
    pause / stop / seek                 immediate too
    hand_over(source, target)           move a playing track to the other deck
    release()                           give the audio output back
    set_volume(deck, 0-1), crossfade(0-1)
    sync(deck, leader)                  match tempo AND beats, keep them locked
    unsync(deck), synced_bpm(deck)
    position / duration / current_path / is_playing

Positions are always seconds of the ORIGINAL track, even while the deck plays
a time-stretched version, so cues, grid and structure stay where they are.

Audio files are only ever read.
"""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import Literal

import numpy as np

from app.config import get_ffmpeg
from app.engine import beatgrid, waveform
from app.logger import log_error, log_warning


Deck = Literal["A", "B"]

_RATE = 44100
_HEADROOM = 0.8            # two loud masters summed must not clip
_CHUNK_BEATS = 32          # stretch 8 bars at a time
_CHUNK_MARGIN_S = 0.5      # context around a chunk, thrown away afterwards
_CHUNK_FADE = 256          # samples of crossfade between chunks
_SAME_TEMPO = 1e-5         # 0.001 %: 3 ms over a five-minute track


class _DeckState:
    __slots__ = ("path", "source", "audio", "speed", "frame", "volume",
                 "fader", "gain", "playing", "grid", "leader", "job",
                 "decoding", "start_at")

    def __init__(self) -> None:
        self.path = ""
        self.source: np.ndarray | None = None   # decoded track, (n, 2)
        self.audio: np.ndarray | None = None    # what is played
        self.speed = 1.0                        # source seconds per second
        self.frame = 0                          # read position in `audio`
        self.volume = 0.85
        self.fader = 1.0
        self.gain = 0.0                         # last applied, for ramps
        self.playing = False
        self.grid: list = []
        self.leader: Deck | None = None
        self.job = 0                            # bumps to cancel a stretch
        self.decoding = threading.Lock()        # one decode at a time
        self.start_at = 0.0                     # asked for before decoding

    def seconds(self) -> float:
        return self.frame / _RATE * self.speed

    def move_to(self, seconds: float) -> None:
        last = max(0, len(self.audio) - 1)
        self.frame = max(0, min(int(seconds / self.speed * _RATE), last))


_decks: dict[Deck, _DeckState] = {"A": _DeckState(), "B": _DeckState()}
_lock = threading.RLock()          # guards both decks and the read positions
_stream_lock = threading.Lock()
_stream = None


# ── Output stream ────────────────────────────────────────────────

def _render(out: np.ndarray) -> None:
    """Mix both decks into `out` (frames, 2) and advance them."""
    out.fill(0)
    with _lock:
        for state in _decks.values():
            target = state.volume * state.fader * _HEADROOM
            if not state.playing or state.audio is None:
                state.gain = target
                continue
            chunk = state.audio[state.frame:state.frame + len(out)]
            ramp = np.linspace(state.gain, target, len(out),
                               dtype=np.float32)[:len(chunk), None]
            out[:len(chunk)] += chunk * ramp
            state.gain = target
            state.frame += len(chunk)
            if len(chunk) < len(out):
                state.playing = False
    np.clip(out, -1.0, 1.0, out=out)


def _open_stream():
    """Low-latency WASAPI when Windows offers it, else the default output."""
    import sounddevice as sd
    options = {"samplerate": _RATE, "channels": 2, "dtype": "float32",
               "latency": "low",
               "callback": lambda out, frames, when, status: _render(out)}
    for api in sd.query_hostapis():
        if "WASAPI" in api["name"] and api["default_output_device"] >= 0:
            try:
                return sd.OutputStream(
                    device=api["default_output_device"],
                    extra_settings=sd.WasapiSettings(auto_convert=True),
                    **options)
            except Exception as e:
                log_warning(f"player: WASAPI refused, using default: {e}")
    return sd.OutputStream(**options)


def _ensure_stream() -> bool:
    """Open the output once. It then stays open, silent between tracks:
    reopening it at each Play would cost up to a second."""
    global _stream
    with _stream_lock:
        if _stream is not None and _stream.active:
            return True
        try:
            _stream = _open_stream()
            _stream.start()
            return True
        except Exception as e:
            log_error("player: cannot open the audio output", e)
            _stream = None
            return False


def _wake_stream() -> None:
    """Open the output without making the caller wait."""
    if _stream is None or not _stream.active:
        threading.Thread(target=_ensure_stream, daemon=True,
                         name="audio-output").start()


def release() -> None:
    """Close the output unless a deck is playing."""
    global _stream
    with _stream_lock:
        if _stream is None or any(s.playing for s in _decks.values()):
            return
        try:
            _stream.close()
        except Exception as e:
            log_warning(f"player: closing the output failed: {e}")
        _stream = None


# ── Loading ──────────────────────────────────────────────────────

def _load_audio(path: str) -> np.ndarray:
    """Decode any format to stereo float32 at _RATE."""
    try:
        import soundfile as sf
        audio, sr = sf.read(path, dtype="float32", always_2d=True)
        if sr != _RATE:
            import soxr
            audio = soxr.resample(audio, sr, _RATE)
    except Exception:
        audio = _ffmpeg(["-i", path], [])
    if audio.shape[1] == 1:
        audio = np.repeat(audio, 2, axis=1)
    return audio[:, :2].astype(np.float32, copy=False)


def _ffmpeg(source: list[str], filters: list[str],
            data: bytes | None = None) -> np.ndarray:
    """Run ffmpeg and return its output as (n, 2) float32 at _RATE."""
    ffmpeg = get_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg not configured — see Settings")
    done = subprocess.run(
        [ffmpeg, "-v", "error", *source, *filters,
         "-f", "f32le", "-ar", str(_RATE), "-ac", "2", "pipe:1"],
        input=data, capture_output=True, timeout=120, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return np.frombuffer(done.stdout, dtype="<f4").reshape(-1, 2)


def _claim(deck: Deck, path: str) -> _DeckState:
    """Assign `path` to `deck`, dropping what was there. Hold _lock."""
    state = _decks[deck]
    if state.path != path:
        state.job += 1
        state.path, state.playing, state.frame = path, False, 0
        for other, follower in _decks.items():
            if follower.leader == deck:
                unsync(other)
        state.source = state.audio = None
        state.speed, state.leader, state.grid = 1.0, None, []
        state.start_at = 0.0
    return state


def load(deck: Deck, path: str) -> bool:
    """Decode `path` onto `deck` at its original tempo. Starts the sound if
    Play was asked meanwhile. Callers asking for the same track share one
    decode. False when it cannot be read or when another track took over."""
    with _lock:
        state = _claim(deck, path)
    with state.decoding:
        if state.path != path:
            return False
        if state.source is not None:
            return True
        try:
            audio = _load_audio(path)
        except Exception as e:
            log_warning(f"player: cannot load {Path(path).name}: {e}")
            with _lock:
                if state.path == path:
                    state.playing = False
            return False
        with _lock:
            if state.path != path:
                return False
            state.source = state.audio = audio
            state.move_to(state.start_at)
            _relock()
    if waveform.cached(path) is None:
        waveform.store(path, audio)
    return True


# ── Transport ────────────────────────────────────────────────────
# None of these block: they are called from the UI thread.

def play(deck: Deck, path: str, *,
         start_seconds: float | None = None) -> None:
    """Play `path`, from `start_seconds` or from where the deck stands."""
    with _lock:
        state = _claim(deck, path)
        state.playing = True
        decoded = state.audio is not None
        if start_seconds is not None:
            state.start_at = start_seconds
            if decoded:
                state.move_to(start_seconds)
        _relock()
    _wake_stream()
    if not decoded:
        threading.Thread(target=load, args=(deck, path), daemon=True,
                         name="decode").start()


def pause(deck: Deck) -> None:
    with _lock:
        _decks[deck].playing = False


def resume(deck: Deck) -> None:
    if _decks[deck].path:
        play(deck, _decks[deck].path)


def stop(deck: Deck) -> None:
    state = _decks[deck]
    with _lock:
        state.playing = False
        state.frame, state.start_at = 0, 0.0


def seek(deck: Deck, position_seconds: float) -> None:
    """Jump to a position and play from there."""
    if _decks[deck].path:
        play(deck, _decks[deck].path, start_seconds=position_seconds)


def hand_over(source: Deck, target: Deck) -> None:
    """Move the track of `source` onto `target`, still playing, at the same
    place, tempo and loudness. `source` is left empty."""
    with _lock:
        moved, replaced = _decks[source], _decks[target]
        replaced.job += 1
        replaced.playing = False
        if moved.leader is None:
            moved.job += 1      # a sync still being prepared is dropped
        moved.leader = None
        emptied = _DeckState()
        emptied.volume, emptied.fader = replaced.volume, replaced.fader
        _decks[target], _decks[source] = moved, emptied


def set_volume(deck: Deck, volume: float) -> None:
    _decks[deck].volume = max(0.0, min(1.0, float(volume)))


def crossfade(position: float) -> None:
    """0 = A only, 1 = B only, equal power in between. Independent from
    each deck's volume slider."""
    p = max(0.0, min(1.0, float(position)))
    _decks["A"].fader = float(np.cos(p * np.pi / 2))
    _decks["B"].fader = float(np.sin(p * np.pi / 2))


def is_playing(deck: Deck) -> bool:
    """True from the moment Play is asked, even while still decoding."""
    return _decks[deck].playing


def is_ready(deck: Deck) -> bool:
    return _decks[deck].source is not None


def position(deck: Deck) -> float:
    state = _decks[deck]
    return state.start_at if state.audio is None else state.seconds()


def duration(deck: Deck) -> float:
    source = _decks[deck].source
    return 0.0 if source is None else len(source) / _RATE


def current_path(deck: Deck) -> str:
    return _decks[deck].path


def shutdown() -> None:
    """Stop all decks. Call on app exit."""
    for deck in _decks:
        unsync(deck)
        stop(deck)
    release()


# ── Beat sync ────────────────────────────────────────────────────

def sync(deck: Deck, leader: Deck) -> bool:
    """Lock `deck` onto `leader`: same tempo, beat on beat, bar on bar.

    Blocks about a second while the first bars are stretched, so call it
    from a worker thread. The rest of the track is stretched behind the
    playback. The lock survives play, pause, seek and cue jumps.
    """
    me, other = _decks[deck], _decks[leader]
    if me.source is None or other.source is None:
        return False
    for state in (me, other):
        if not state.grid:
            state.grid = _grid_of(state)
        if not state.grid:
            return False
    with _lock:
        speed = (_leader_bpm(other)
                 / beatgrid.bpm_at(me.grid, me.seconds()))
        speed /= _octave(speed)
        same_tempo = abs(speed - me.speed) < _SAME_TEMPO
        me.job += not same_tempo      # keeps a stretch under way alive
        job = me.job
    if not same_tempo and not _stretch(me, speed, job):
        return False
    with _lock:
        if me.job != job:
            return False
        me.leader = leader
        _relock()
    return True


def unsync(deck: Deck) -> None:
    """Back to the original tempo, at the same place in the track."""
    state = _decks[deck]
    with _lock:
        state.job += 1
        state.leader = None
        if state.source is not None and state.speed != 1.0:
            here = state.seconds()
            state.audio, state.speed = state.source, 1.0
            state.move_to(here)


def synced_bpm(deck: Deck) -> float:
    """Tempo shared with the leader, 0.0 when the deck is not synced."""
    leader = _decks[deck].leader
    return _leader_bpm(_decks[leader]) if leader else 0.0


def _leader_bpm(state: _DeckState) -> float:
    return beatgrid.bpm_at(state.grid, state.seconds()) * state.speed


def _octave(ratio: float) -> float:
    """2, 1 or 0.5: a 70 BPM track syncs to 140 at double time."""
    return min((0.5, 1.0, 2.0), key=lambda k: abs(np.log2(ratio / k)))


def _grid_of(state: _DeckState) -> list:
    """Rekordbox's grid (always current), else ours, else a fresh fit."""
    from app.engine import rekordbox_bridge
    grid = rekordbox_bridge.beat_grid(state.path)
    if grid:
        return grid
    try:
        from app.engine.library import get_connection, get_grid
        row = get_connection().execute(
            "SELECT path, beat_grid FROM tracks WHERE path = ?",
            (state.path,)).fetchone()
        grid = get_grid(dict(row)) if row else []
    except Exception as e:
        log_warning(f"player: stored grid unavailable: {e}")
        grid = []
    return grid or beatgrid.fit(state.source.mean(axis=1)[::2], _RATE // 2)


def _relock() -> None:
    """Put each synced deck back on its leader's beat. Hold _lock."""
    for state in _decks.values():
        if state.leader is None or not state.playing or state.audio is None:
            continue
        leader = _decks[state.leader]
        if not leader.playing or leader.audio is None:
            continue
        own_bpm = beatgrid.bpm_at(state.grid, state.seconds()) * state.speed
        per_beat = 1.0 / _octave(_leader_bpm(leader) / own_bpm)
        wanted = beatgrid.beat_at(leader.grid, leader.seconds()) * per_beat
        beat = beatgrid.beat_at(state.grid, state.seconds())
        shift = (wanted - beat + 2.0) % 4.0 - 2.0
        target = beatgrid.time_of(state.grid, beat + shift)
        if target < 0:
            target = beatgrid.time_of(state.grid, beat + shift + 4.0)
        state.move_to(target)


# ── Time-stretch ─────────────────────────────────────────────────

def _has_rubberband() -> bool:
    """Whether this ffmpeg build ships the rubberband filter."""
    cached = getattr(_has_rubberband, "cached", None)
    if cached is None:
        try:
            listing = subprocess.run(
                [get_ffmpeg(), "-hide_banner", "-filters"],
                capture_output=True, text=True, timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            cached = " rubberband " in listing.stdout
        except Exception as e:
            log_warning(f"player: cannot list ffmpeg filters: {e}")
            cached = False
        _has_rubberband.cached = cached
    return cached


def _stretch_chunk(source: np.ndarray, start: int, end: int,
                   speed: float) -> np.ndarray:
    """Stretch source[start:end] plus _CHUNK_FADE output samples after it,
    keeping the pitch. Neighbouring audio is fed in, then trimmed away."""
    margin = int(_CHUNK_MARGIN_S * _RATE)
    a, b = max(0, start - margin), min(len(source), end + margin)
    name = "rubberband=tempo" if _has_rubberband() else "atempo"
    out = _ffmpeg(["-f", "f32le", "-ar", str(_RATE), "-ac", "2",
                   "-i", "pipe:0"], ["-af", f"{name}={speed:.8f}"],
                  source[a:b].tobytes())
    first = round(start / speed) - round(a / speed)
    length = round(end / speed) - round(start / speed) + _CHUNK_FADE
    return out[first:first + length]


def _stretch(state: _DeckState, speed: float, job: int) -> bool:
    """Switch `state` to `speed`. Returns once the bars being played are
    ready; a thread stretches the others, nearest to the playhead first."""
    source = state.source
    step = beatgrid.time_of(state.grid, _CHUNK_BEATS) \
        - beatgrid.time_of(state.grid, 0)
    first = beatgrid.time_of(state.grid, 0) % step
    # Joints fall on downbeats, where the kick hides them.
    joints = [int(t * _RATE) for t in
              np.arange(first, len(source) / _RATE, step)]
    edges = sorted({0, *joints, len(source)})
    chunks = list(zip(edges, edges[1:]))
    out = np.zeros((round(len(source) / speed) + _CHUNK_FADE, 2),
                   dtype=np.float32)
    ready = [False] * len(chunks)
    fade = np.linspace(0, 1, _CHUNK_FADE, dtype=np.float32)[:, None]

    def make(index: int) -> None:
        start, end = chunks[index]
        piece = _stretch_chunk(source, start, end, speed).copy()
        at = round(start / speed)
        head, tail = len(piece) - _CHUNK_FADE, _CHUNK_FADE
        if index and len(piece) > tail:
            piece[:tail] *= fade
        if index < len(chunks) - 1 and head > 0:
            piece[head:] *= 1 - fade
        room = out[at:at + len(piece)]
        room += piece[:len(room)]
        ready[index] = True

    def nearest() -> int | None:
        here = int(state.seconds() * _RATE)
        waiting = [i for i, done in enumerate(ready) if not done]
        ahead = [i for i in waiting if chunks[i][1] > here]
        return (ahead or waiting or [None])[0]

    def finish() -> None:
        while state.job == job and (index := nearest()) is not None:
            try:
                make(index)
            except Exception as e:
                log_error("player: time-stretch failed", e)
                return

    try:
        # Two chunks: the playhead may cross into the next one meanwhile.
        for _ in range(min(2, len(chunks))):
            make(nearest())
    except Exception as e:
        log_error("player: time-stretch failed", e)
        return False
    with _lock:
        if state.job != job:
            return False
        here = state.seconds()
        state.audio, state.speed = out, speed
        state.move_to(here)
    threading.Thread(target=finish, daemon=True, name="stretch").start()
    return True


