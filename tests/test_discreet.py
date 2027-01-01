"""Background work gives way to games and to Rekordbox."""
import subprocess

import pytest

from app.engine import discreet


_read_heat = discreet.temperature


@pytest.fixture(autouse=True)
def cool(monkeypatch):
    monkeypatch.setattr(discreet, "temperature", lambda: 60.0)


def test_waits_until_the_computer_has_really_cooled(monkeypatch):
    heat, naps = iter([97.0, 88.0, 79.0]), []
    monkeypatch.setattr(discreet, "user_is_busy", lambda: False)
    monkeypatch.setattr(discreet, "temperature", lambda: next(heat))
    discreet.wait_until_free(lambda: False, naps.append)
    assert len(naps) == 2


@pytest.mark.parametrize("heat", [85.0, None])
def test_works_when_warm_or_when_heat_is_unknown(monkeypatch, heat):
    monkeypatch.setattr(discreet, "user_is_busy", lambda: False)
    monkeypatch.setattr(discreet, "temperature", lambda: heat)
    discreet.wait_until_free(lambda: False, lambda s: pytest.fail("slept"))


def test_heat_can_be_ignored_but_never_the_user(monkeypatch):
    states, naps = iter([True, False]), []
    monkeypatch.setattr(discreet, "_mind_heat", False)
    monkeypatch.setattr(discreet, "temperature", lambda: 97.0)
    monkeypatch.setattr(discreet, "user_is_busy", lambda: next(states))
    discreet.wait_until_free(lambda: False, naps.append)
    assert len(naps) == 1


def test_waits_while_busy_then_goes_on(monkeypatch):
    states, naps = iter([True, True, False]), []
    monkeypatch.setattr(discreet, "user_is_busy", lambda: next(states))
    discreet.wait_until_free(lambda: False, naps.append)
    assert len(naps) == 2


def test_a_job_out_of_time_stops_waiting(monkeypatch):
    monkeypatch.setattr(discreet, "user_is_busy", lambda: True)
    discreet.wait_until_free(lambda: True, lambda s: pytest.fail("slept"))


@pytest.mark.parametrize("listed, mixing", [
    ('"rekordbox.exe","1234","Console","1","900 000 K"', True),
    ('"rekordboxAgent.exe","1234","Console","1","9 000 K"', False)])
def test_only_rekordbox_itself_counts(monkeypatch, listed, mixing):
    monkeypatch.setattr(discreet.os, "name", "nt")
    monkeypatch.setattr(discreet, "_full_screen", lambda: False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k:
                        subprocess.CompletedProcess(a, 0, listed, ""))
    assert discreet.user_is_busy() is mixing


def test_a_failed_check_never_blocks_the_work(monkeypatch):
    monkeypatch.setattr(discreet.os, "name", "nt")

    def broken():
        raise OSError("no shell")
    monkeypatch.setattr(discreet, "_full_screen", broken)
    assert discreet.user_is_busy() is False


@pytest.mark.parametrize("has_answered, expected", [
    (True, float("inf")), (False, None)])
def test_a_thermometer_gone_silent_counts_as_hot(monkeypatch, has_answered,
                                                 expected):
    class Silent:
        def read(self):
            raise OSError("silent")
    monkeypatch.setattr(discreet.os, "name", "nt")
    monkeypatch.setattr(discreet, "_thermometer", Silent())
    monkeypatch.setattr(discreet, "_has_answered", has_answered)
    assert _read_heat() == expected
