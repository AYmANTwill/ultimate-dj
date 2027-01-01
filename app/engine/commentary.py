"""
The DJ's spoken comments during a recorded set: captured next to the gestures,
then written down on this computer. Nothing is sent anywhere.

    VoiceRecorder(device).start(path) / .stop()      FLAC, mono
    speech(audio)              -> [(start, end)] where someone talks
    transcribe(path)           -> [Remark(start, end, text)]
    write_beside(set_file)     the same, kept in "<set>.paroles.txt"
    python -m app.engine.commentary <set.json>      waits for a free computer

Times are seconds since the recording began, the clock of the gestures.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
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
_VOICE_SURE = 0.35           # below the usual 0.5: a word missed is lost
_MIN_SPEECH_S = 0.35
_JOIN_S = 2.0                # a shorter silence is a breath, not the end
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


def speech(audio: np.ndarray, rate: int = _WHISPER_RATE
           ) -> list[tuple[float, float]]:
    """Passages where someone talks, music or not (Silero's detector). Close
    sentences stay together: Whisper needs the words around a short one."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    if len(audio) < rate * _MIN_SPEECH_S:
        return []
    found = get_speech_timestamps(audio, VadOptions(
        threshold=_VOICE_SURE, min_speech_duration_ms=int(1000 * _MIN_SPEECH_S),
        min_silence_duration_ms=300, speech_pad_ms=int(1000 * _MARGIN_S),
        max_speech_duration_s=_LONGEST_S), sampling_rate=rate)
    return _together([(f["start"] / rate, f["end"] / rate) for f in found])


def _together(passages: list[tuple[float, float]]
              ) -> list[tuple[float, float]]:
    joined: list[tuple[float, float]] = []
    for start, end in passages:
        if joined and start - joined[-1][1] < _JOIN_S \
                and end - joined[-1][0] <= _LONGEST_S:
            joined[-1] = (joined[-1][0], end)
        else:
            joined.append((start, end))
    return [(round(a, 2), round(b, 2)) for a, b in joined]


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
    for start, end in speech(audio):
        text = _write_down(audio[int(start * _WHISPER_RATE):
                                 int(end * _WHISPER_RATE)])
        if text:
            remarks.append(Remark(start, end, text))
    return remarks


def write_beside(set_file: Path) -> Path | None:
    """Write down the voice of a saved set, on the clock of its gestures.
    Kept apart from the set, which the DJ may be answering meanwhile."""
    voice = json.loads(set_file.read_text(encoding="utf-8")).get("voice")
    if not voice:
        return None
    offset = float(voice.get("offset_s") or 0)
    lines = [f"{r.start + offset:.1f} | {int(r.start + offset) // 60}:"
             f"{int(r.start + offset) % 60:02d} | {r.text}"
             for r in transcribe(set_file.with_name(voice["file"]))]
    target = set_file.with_suffix(".paroles.txt")
    draft = set_file.with_suffix(".paroles.tmp")
    draft.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(draft, target)
    log_info(f"commentary: {len(lines)} remarks in {target.name}")
    return target


def write_later(set_file: Path) -> bool:
    """Start the transcription in a program of its own, so that closing the
    app or playing again changes nothing."""
    if not can_transcribe() or getattr(sys, "frozen", False):
        log_info("commentary: no Whisper here, the voice is kept as sound")
        return False
    subprocess.Popen(
        [sys.executable, "-m", "app.engine.commentary", str(set_file)],
        cwd=Path(__file__).resolve().parents[2],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return True


if __name__ == "__main__":
    from app.engine import discreet
    # This laptop is never cool: only games and Rekordbox make it wait.
    discreet.settle(mind_heat=False)
    discreet.wait_until_free(lambda: False)
    write_beside(Path(sys.argv[1]))
