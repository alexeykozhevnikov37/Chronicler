import sys
import threading

import pytest

from chronicler import gitops
from chronicler.config import Limits
from chronicler.logs import LOG_ENV, close_logging, log_call, setup_logging


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    path = tmp_path / "logs" / "chronicler.log"
    monkeypatch.setenv(LOG_ENV, str(path))
    monkeypatch.setattr(sys, "excepthook", lambda *a: None)       # what the app chains to
    monkeypatch.setattr(threading, "excepthook", lambda args: None)
    yield path
    close_logging()


def _text(path) -> str:
    for h in __import__("logging").getLogger("chronicler").handlers:
        h.flush()
    return path.read_text(encoding="utf-8")


def test_setup_logging_creates_file_and_logs_start(log_file):
    assert setup_logging(Limits()) == log_file
    assert log_file.exists() and "start" in _text(log_file) and str(log_file) in _text(log_file)


def test_uncaught_exception_is_logged_with_traceback(log_file):
    setup_logging(Limits())
    try:
        raise ValueError("kaboom")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    text = _text(log_file)
    assert "kaboom" in text and "Traceback" in text


def test_uncaught_thread_exception_is_logged(log_file):
    setup_logging(Limits())

    def boom():
        raise RuntimeError("in a thread")
    t = threading.Thread(target=boom)
    t.start()
    t.join()
    assert "in a thread" in _text(log_file)


def test_git_failure_is_logged(log_file, tmp_path):
    setup_logging(Limits())
    with pytest.raises(gitops.GitError):
        gitops._git(tmp_path, "no-such-command")
    text = _text(log_file)
    assert "no-such-command" in text and "failed" in text


def test_call_outcome_is_logged_without_model_text(log_file):
    setup_logging(Limits())
    log_call({"kind": "chronicler", "call": "intake", "seconds": 1.5, "usage": {"input": 10, "output": 5},
              "failed": "invalid_report", "text": "SECRET MODEL TEXT"})
    text = _text(log_file)
    assert "intake" in text and "10/5" in text and "invalid_report" in text and "SECRET" not in text


def test_the_previous_excepthook_still_runs(log_file):
    seen = []
    sys.excepthook = lambda *a: seen.append(a[1])
    setup_logging(Limits())
    try:
        raise ValueError("startup")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    assert len(seen) == 1 and "startup" in _text(log_file)
