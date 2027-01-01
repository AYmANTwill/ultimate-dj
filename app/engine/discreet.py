"""
Long background work must never be felt: it runs at the lowest priority, on a
few cores, and waits while the DJ plays a full-screen game or mixes, or while
the computer is too hot.

    settle()              once, at the start of a long job
    wait_until_free(over) between two batches
"""
from __future__ import annotations

import os
import subprocess
import time
from typing import Callable

from app.logger import log_info, log_warning

_THREADS = 3
_IDLE_PRIORITY = 0x40                    # Windows IDLE_PRIORITY_CLASS
_CHECK_S = 20.0
# SHQueryUserNotificationState: full-screen application, Direct3D
# full screen, presentation mode.
_BUSY_STATES = (2, 3, 4)
_MIXING = ("rekordbox.exe",)
# A laptop near 97 C runs at a quarter of its speed: working on only keeps it
# there. Started again once it has really cooled down.
_HOT_C, _COOL_C = 90.0, 80.0


_mind_heat = True


def settle(mind_heat: bool = True) -> None:
    """Give way to every other program. Without `mind_heat`, only games and
    Rekordbox pause the work: the processor still slows itself to stay safe."""
    global _mind_heat
    _mind_heat = mind_heat
    os.environ.setdefault("OMP_NUM_THREADS", str(_THREADS))
    try:
        import torch
        torch.set_num_threads(_THREADS)
    except ImportError:
        pass
    if os.name != "nt":
        return
    import ctypes
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    if not kernel.SetPriorityClass(
            ctypes.c_void_p(kernel.GetCurrentProcess()), _IDLE_PRIORITY):
        log_warning("discreet: priority unchanged")


def _full_screen() -> bool:
    import ctypes
    state = ctypes.c_int()
    failed = ctypes.windll.shell32.SHQueryUserNotificationState(
        ctypes.byref(state))
    return not failed and state.value in _BUSY_STATES


def _mixing() -> bool:
    listed = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
        errors="replace", timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
    ).stdout.lower()
    return any(f'"{name}"' in listed for name in _MIXING)


class _Thermometer:
    """Windows' thermal zones, read in-process: starting a program to ask
    takes longest exactly when the computer suffers."""

    _DOUBLE, _MORE_DATA = 0x200, 0x800007D2

    def __init__(self) -> None:
        import ctypes
        self._c = ctypes
        self._pdh = ctypes.windll.pdh
        self._query, self._counter = ctypes.c_void_p(), ctypes.c_void_p()
        failed = self._pdh.PdhOpenQueryW(None, None, ctypes.byref(self._query))
        # The English name works whatever the language of Windows.
        if failed or self._pdh.PdhAddEnglishCounterW(
                self._query, r"\Thermal Zone Information(*)\Temperature",
                None, ctypes.byref(self._counter)):
            raise OSError("no thermal zone")

    def read(self) -> float:
        c = self._c

        class Item(c.Structure):
            _fields_ = [("name", c.c_wchar_p), ("status", c.c_ulong),
                        ("value", c.c_double)]
        if self._pdh.PdhCollectQueryData(self._query):
            raise OSError("thermal zones silent")
        size, count = c.c_ulong(0), c.c_ulong(0)
        ask = self._pdh.PdhGetFormattedCounterArrayW
        answer = ask(self._counter, self._DOUBLE, c.byref(size),
                     c.byref(count), None) & 0xFFFFFFFF
        if answer != self._MORE_DATA:
            raise OSError(f"thermal zones: {answer:#x}")
        room = c.create_string_buffer(size.value)
        if ask(self._counter, self._DOUBLE, c.byref(size), c.byref(count),
               room):
            raise OSError("thermal zones unreadable")
        items = c.cast(room, c.POINTER(Item))
        return max(items[n].value for n in range(count.value)) - 273.15


_thermometer: _Thermometer | None = None
_has_answered = False


def temperature() -> float | None:
    """Hottest thermal zone in Celsius. None when this computer never tells;
    once it has, a silence counts as hot: never work on blindly."""
    global _thermometer, _has_answered
    if os.name != "nt":
        return None
    try:
        if _thermometer is None:
            _thermometer = _Thermometer()
        heat = _thermometer.read()
    except (OSError, ValueError, AttributeError) as e:
        if _has_answered:
            log_warning(f"discreet: {e}")
            return float("inf")
        return None
    if heat <= 0:                        # some computers only ever say zero
        return None
    _has_answered = True
    return heat


def user_is_busy() -> bool:
    """A full-screen program is in front, or Rekordbox is open."""
    if os.name != "nt":
        return False
    try:
        return _full_screen() or _mixing()
    except (OSError, subprocess.SubprocessError) as e:
        log_warning(f"discreet: {e}")
        return False


def wait_until_free(over: Callable[[], bool],
                    sleep: Callable[[float], None] = time.sleep) -> None:
    """Return when the computer is free and cool, or when the job's time is
    up."""
    limit = _HOT_C
    while not over():
        heat = temperature() if _mind_heat else None
        hot = heat is not None and heat >= limit
        if not hot and not user_is_busy():
            return
        if limit == _HOT_C:
            log_info(f"discreet: paused, {f'{heat:.0f} C' if hot else 'in use'}")
            limit = _COOL_C
        sleep(_CHECK_S)
