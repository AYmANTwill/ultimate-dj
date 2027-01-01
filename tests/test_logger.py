"""The log must survive several programs writing in it at once."""
import logging
import os

import pytest

from app import logger


def _handler(path):
    return logger._SharedFile(str(path), maxBytes=200, backupCount=2,
                              encoding="utf-8")


def _write(handler, *messages):
    for message in messages:
        handler.emit(logging.makeLogRecord({"msg": message}))


@pytest.mark.skipif(os.name != "nt", reason="only Windows locks the file")
def test_nothing_is_lost_while_another_program_holds_the_log(tmp_path):
    path = tmp_path / "errors.log"
    (tmp_path / "errors.log.1").write_text("older", encoding="utf-8")
    handler = _handler(path)
    with open(path, "a", encoding="utf-8"):
        _write(handler, *(f"message {i} " + "x" * 40 for i in range(20)))
    text = path.read_text(encoding="utf-8")
    assert all(f"message {i} " in text for i in range(20))
    assert (tmp_path / "errors.log.1").read_text(encoding="utf-8") == "older"
    _write(handler, "free again")
    handler.close()
    assert path.read_text(encoding="utf-8") == "free again\n"
    assert "message 19 " in (tmp_path / "errors.log.1").read_text(
        encoding="utf-8")


def test_the_log_is_still_archived_when_alone(tmp_path):
    handler = _handler(tmp_path / "errors.log")
    _write(handler, *("y" * 90 for _ in range(12)))
    handler.close()
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "errors.log", "errors.log.1", "errors.log.2"]
