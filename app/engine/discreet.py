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


def settle() -> None:
    """Give way to every other program."""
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


def temperature() -> float | None:
    """Hottest thermal zone in Celsius, None when Windows does not say."""
    if os.name != "nt":
        return None
    try:
        told = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_PerfFormattedData_Counters_"
             "ThermalZoneInformation | Measure-Object Temperature "
             "-Maximum).Maximum"],
            capture_output=True, text=True, timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        kelvin = float(told.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return kelvin - 273.15 if kelvin > 273 else None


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
        heat = temperature()
        hot = heat is not None and heat >= limit
        if not hot and not user_is_busy():
            return
        if limit == _HOT_C:
            log_info(f"discreet: paused, {f'{heat:.0f} C' if hot else 'in use'}")
            limit = _COOL_C
        sleep(_CHECK_S)
