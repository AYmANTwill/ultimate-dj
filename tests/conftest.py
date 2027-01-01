"""Tests never write in the DJ's own log."""
import tempfile
from pathlib import Path

from app import logger

logger.LOG_FILE = Path(tempfile.mkdtemp(prefix="ultimate-dj-")) / "errors.log"
