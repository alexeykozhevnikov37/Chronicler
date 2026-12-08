import threading

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from chronicler.session import SessionError
from chronicler.ui.app import MainWindow
from chronicler.ui.runner import Runner
from tests.ui.fake_session import FakeSession


def test_runner_ask_and_stop(qtbot):
    r = Runner()
    got = []
    r.asked.connect(lambda obj: r.answer(obj * 2))
    r.finished.connect(got.append)
    r.start(lambda: r.ask(21))
    qtbot.waitUntil(lambda: got == [42])
    flag = threading.Event()
    r.asked.disconnect()
    r.start(lambda: r.ask(1))
    qtbot.waitUntil(lambda: r.busy)
    r.stop(flag.set)
    qtbot.waitUntil(lambda: not r.busy)
    assert flag.is_set() and got == [42]


def test_runner_failed(qtbot):
    r = Runner()
    errors = []
    r.failed.connect(errors.append)
    r.start(lambda: 1 / 0)
    qtbot.waitUntil(lambda: errors == ["division by zero"])
    assert not r.busy


def test_start_menu_without_key(qtbot, monkeypatch, settings):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    w = MainWindow(settings, lambda: None); qtbot.addWidget(w)
    assert not w.start.new_button.isEnabled() and "ANTHROPIC_API_KEY" in w.start.notice.text()
    assert not w.start.load_button.isEnabled()


def test_load_world_scrolls_and_font(qtbot, settings, monkeypatch, many_worlds):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    w = MainWindow(settings, lambda: None); qtbot.addWidget(w)
    w.start.load_button.click()
    lst = w.load.list
    assert lst.count() == 7 and lst.maximumHeight() <= lst.sizeHintForRow(0) * 5 + 2 * lst.frameWidth() + 1
    assert QApplication.instance().font().family() == "Verdana" or "Verdana" in QApplication.instance().styleSheet()


def test_load_world_opens_and_shows_errors(qtbot, settings, monkeypatch, many_worlds):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    opened = []

    def factory(s, wid, client, progress):
        opened.append(wid)
        if len(opened) == 1:
            raise SessionError("locked by another process")
        return FakeSession()

    w = MainWindow(settings, lambda: "client", session_factory=factory); qtbot.addWidget(w)
    w.start.load_button.click()
    w.load.list.itemActivated.emit(w.load.list.item(0))
    assert "locked" in w.load.error.text() and w.load.list.count() == 7
    assert w.stack.currentWidget() is w.load
    w.load.list.itemActivated.emit(w.load.list.item(0))
    assert len(opened) == 2 and w.stack.currentWidget() is w.world_view


def test_close_while_busy_asks(qtbot, settings, monkeypatch):
    w = MainWindow(settings, lambda: None); qtbot.addWidget(w)
    w.runner.busy = True
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    ev = QCloseEvent(); w.closeEvent(ev)
    assert not ev.isAccepted()
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    ev = QCloseEvent(); w.closeEvent(ev)
    assert ev.isAccepted()
    w.runner.busy = False


def test_close_waits_for_worker_before_releasing(qtbot, settings, monkeypatch):
    import threading
    order, flag, released = [], threading.Event(), threading.Event()
    w = MainWindow(settings, lambda: None); qtbot.addWidget(w)

    class S:
        def stop(self): order.append("stop"); flag.set()
        def close(self): order.append("close")
    w.session = S()
    def work():
        flag.wait(5)
        released.wait(0.3)
        order.append("worker done")
    w.runner.start(work)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    ev = QCloseEvent(); w.closeEvent(ev)
    assert ev.isAccepted() and order == ["stop", "worker done", "close"]


def test_runner_failure_is_logged(qtbot, tmp_path, monkeypatch):
    from chronicler.logs import LOG_ENV, close_logging, setup_logging
    from chronicler.config import Limits
    log = tmp_path / "run.log"
    monkeypatch.setenv(LOG_ENV, str(log))
    setup_logging(Limits())
    try:
        r = Runner()
        errors = []
        r.failed.connect(errors.append)
        r.start(lambda: (_ for _ in ()).throw(ValueError("boom")))
        qtbot.waitUntil(lambda: errors == ["boom"])
        close_logging()
        text = log.read_text(encoding="utf-8")
        assert "boom" in text and "Traceback" in text
    finally:
        close_logging()


def test_start_menu_shows_log_path(qtbot, settings, monkeypatch, tmp_path):
    monkeypatch.setenv("CHRONICLER_LOG", str(tmp_path / "x.log"))
    w = MainWindow(settings, lambda: None); qtbot.addWidget(w)
    assert str(tmp_path / "x.log") in w.start.log_label.text()
