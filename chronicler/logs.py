"""The application log: one rotating file with tracebacks and call outcomes (v10 §17.1)."""
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from chronicler.config import Limits

LOG_ENV = "CHRONICLER_LOG"
LOGGER = "chronicler"
_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_logger = logging.getLogger(LOGGER)
_previous_hooks: dict = {}


def log_path() -> Path:
    env = os.environ.get(LOG_ENV)
    return Path(env) if env else Path.home() / ".chronicler" / "logs" / "chronicler.log"


def _uncaught(exc_type, exc, tb) -> None:
    _logger.error("uncaught exception", exc_info=(exc_type, exc, tb))
    _previous_hooks.get("sys", sys.__excepthook__)(exc_type, exc, tb)   # the console still shows it


def _uncaught_thread(args) -> None:
    _logger.error("uncaught exception in thread %s", getattr(args.thread, "name", "?"),
                  exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    _previous_hooks.get("thread", threading.__excepthook__)(args)


def close_logging() -> None:
    for handler in list(_logger.handlers):
        _logger.removeHandler(handler)
        handler.close()


def setup_logging(limits: Limits) -> Path:
    """Write the log to `log_path()`, keep tracebacks of uncaught exceptions, and return the path."""
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    close_logging()
    handler = RotatingFileHandler(path, maxBytes=limits.log_bytes, backupCount=limits.log_backups,
                                  encoding="utf-8")
    handler.setFormatter(logging.Formatter(_FORMAT))
    _logger.addHandler(handler)
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    if sys.excepthook is not _uncaught:
        _previous_hooks["sys"] = sys.excepthook
        _previous_hooks["thread"] = threading.excepthook
    sys.excepthook = _uncaught
    threading.excepthook = _uncaught_thread
    _logger.info("start, log file %s", path)
    return path


def log_call(entry: dict) -> None:
    """One line for a finished model call: what it was, how long it took, its tokens and why it failed."""
    usage = entry.get("usage") or {}
    what = entry.get("call") or entry.get("name") or entry.get("kind")
    line = (f"call {entry.get('kind')} {what} role={entry.get('role', '')} "
            f"seconds={float(entry.get('seconds') or 0):.1f} tokens={usage.get('input', 0)}/{usage.get('output', 0)}")
    if entry.get("failed"):
        _logger.warning("%s failed=%s", line, entry["failed"])
    else:
        _logger.info(line)
