"""
The DJ's spoken comments during a recorded set: captured next to the gestures,
then written down on this computer. Nothing is sent anywhere.

    VoiceRecorder(device).start(path) / .stop()      FLAC, mono
    speech(audio, rate)        -> [(start, end)] where someone talks
    transcribe(path)           -> [Remark(start, end, text)]

Times are seconds since the recording began, the clock of the gestures.
"""
from __future__ import annotations

import queue
import threading
from pathlib import Path
from typing import NamedTuple

import numpy as np

from app.config import DATA_DIR
from app.logger import log_info, log_warning

_MODEL_DIR = DATA_DIR / "models" / "whisper-turbo-int8"
_THREADS = 4
_NO_SPEECH = 0.8
_WHISPER_RATE = 16000
_BLOCK_S = 0.1
_FRAME_S = 0.03
_OVER_FLOOR_DB = 10.0        # a voice close to the microphone stands out
_MIN_SPEECH_S = 0.35
_JOIN_S = 0.9                # a shorter silence is a breath, not the end
_MARGIN_S = 0.3
_LONGEST_S = 28.0            # Whisper listens thirty seconds at a time
# Whisper spells the words of the trade better when it has just read them.
_HINT = ("Commentaire d'un DJ : je monte, je tiens, je repose, je prépare, je "
         "choque, je change de style, je change de tempo, je finis. Boucle, "
         "break, drop, kick, grave, hot cue, sync, raté.")


class Remark(NamedTuple):
    start: float
    end: float
    text: str


def microphones() -> list[str]:
    """Names of the inputs, without the duplicates of each sound system."""
    import sounddevice as sd
    apis = sd.query_hostapis()
    return [d["name"] for d in sd.query_devices() if d["max_input_channels"]
            and "WASAPI" in apis[d["hostapi"]]["name"]]


def _device(name: str) -> int | None:
    import sounddevice as sd
    apis = sd.query_hostapis()
    return next((i for i, d in enumerate(sd.query_devices())
                 if d["name"] == name and d["max_input_channels"]
                 and "WASAPI" in apis[d["hostapi"]]["name"]), None)


class VoiceRecorder:
    """Writes the microphone to disk as it comes: a crash loses nothing."""

    def __init__(self, device: str = "") -> None:
        self.device = device
        self.path: Path | None = None
        self.level = 0.0                 # 0-1, loudest of the last block
        self.heard = False               # a voice has been loud enough
        self._blocks: queue.Queue = queue.Queue()
        self._stream = None
        self._writer: threading.Thread | None = None

    def start(self, path: Path) -> bool:
        import sounddevice as sd
        import soundfile as sf
        try:
            index = _device(self.device) if self.device else None
            if self.device and index is None:
                log_warning(f"commentary: microphone absent: {self.device}")
                return False
            rate = int(sd.query_devices(index, "input")["default_samplerate"])
            path.parent.mkdir(parents=True, exist_ok=True)
            file = sf.SoundFile(path, "w", samplerate=rate, channels=1,
                                format="FLAC", subtype="PCM_16")
            self._stream = sd.InputStream(
                device=index, samplerate=rate, channels=1, dtype="float32",
                blocksize=int(rate * _BLOCK_S), callback=self._take)
            self._stream.start()
        except Exception as e:
            log_warning(f"commentary: no voice recording: {e}")
            self._stream = None
            return False
        self.path = path
        self._writer = threading.Thread(target=self._write, args=(file,),
                                        daemon=True, name="voice-writer")
        self._writer.start()
        log_info(f"commentary: recording {self.device or 'default'} at {rate}")
        return True

    def _take(self, data, _frames, _time, _status) -> None:
        self.level = float(np.abs(data).max())
        self.heard = self.heard or self.level > 0.05
        self._blocks.put(data.copy())

    def _write(self, file) -> None:
        with file:
            while (block := self._blocks.get()) is not None:
                file.write(block)

    def stop(self) -> Path | None:
        if self._stream is None:
            return None
        try:
            self._stream.stop()
            self._stream.close()
        except Exception as e:
            log_warning(f"commentary: microphone closed badly: {e}")
        self._stream = None
        self._blocks.put(None)
        self._writer.join(timeout=10)
        return self.path


def speech(audio: np.ndarray, rate: int) -> list[tuple[float, float]]:
    """Passages well above the usual noise of the room."""
    size = int(rate * _FRAME_S)
    count = len(audio) // size
    if not count:
        return []
    frames = audio[:count * size].reshape(count, size)
    level = 10 * np.log10((frames ** 2).mean(axis=1) + 1e-10)
    loud = level > max(np.percentile(level, 40) + _OVER_FLOOR_DB, -55.0)
    edges = np.flatnonzero(np.diff(np.r_[False, loud, False].astype(int)))
    found: list[list[float]] = []
    for start, end in edges.reshape(-1, 2) * _FRAME_S:
        if found and start - found[-1][1] < _JOIN_S \
                and end - found[-1][0] < _LONGEST_S:
            found[-1][1] = end
        else:
            found.append([start, end])
    total = len(audio) / rate
    return [(round(max(0.0, a - _MARGIN_S), 2),
             round(min(total, b + _MARGIN_S), 2))
            for a, b in found if b - a >= _MIN_SPEECH_S]


_whisper = None
_lock = threading.Lock()


def can_transcribe() -> bool:
    return (_MODEL_DIR / "model.bin").exists()


def _listener():
    """Whisper large v3 turbo in eight bits, run by CTranslate2: the same
    model takes minutes per sentence through transformers without a GPU."""
    global _whisper
    with _lock:
        if _whisper is None:
            from faster_whisper import WhisperModel
            _whisper = WhisperModel(str(_MODEL_DIR), device="cpu",
                                    compute_type="int8", cpu_threads=_THREADS)
        return _whisper


def _write_down(audio: np.ndarray) -> str:
    heard, _ = _listener().transcribe(
        audio, language="fr", initial_prompt=_HINT, beam_size=5,
        condition_on_previous_text=False, without_timestamps=True)
    return " ".join(s.text.strip() for s in heard
                    if s.no_speech_prob < _NO_SPEECH).strip()


def transcribe(path: str | Path) -> list[Remark]:
    """What was said, and when. Only the passages with a voice are read, so
    silence costs nothing and cannot be turned into invented words."""
    import soundfile as sf
    import soxr
    audio, rate = sf.read(path, dtype="float32", always_2d=True)
    audio = soxr.resample(audio.mean(axis=1), rate, _WHISPER_RATE)
    remarks = []
    for start, end in speech(audio, _WHISPER_RATE):
        text = _write_down(audio[int(start * _WHISPER_RATE):
                                 int(end * _WHISPER_RATE)])
        if text:
            remarks.append(Remark(start, end, text))
    return remarks
