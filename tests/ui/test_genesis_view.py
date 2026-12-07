import threading

from PySide6.QtGui import QCloseEvent, QImage
from PySide6.QtWidgets import QFileDialog, QMessageBox

from chronicler.genesis import GenesisFailed, Question, Sheet
from tests.ui.fake_flow import SHEET


def _fill(g, name="Valdoria", text="A grain world."):
    g.name_edit.setText(name)
    g.description_edit.setPlainText(text)


def test_premise_page(qtbot, window):
    g = window.show_genesis()
    assert g.name_edit.toolTip() == "World name cannot be changed" and not g.send_button.isEnabled()
    g.name_edit.setText("Valdoria"); g.description_edit.setPlainText("A grain world.")
    assert g.send_button.isEnabled()
    g.description_edit.setPlainText("  ")
    assert not g.send_button.isEnabled()


def test_question_then_sheet_then_deny(qtbot, window, fake_flow):
    fake_flow.steps = [Question("How long are ticks?"), Sheet(SHEET), Sheet({**SHEET, "tone": "grim"})]
    g = window.show_genesis()
    g.name_edit.setText("Valdoria"); g.description_edit.setPlainText("A grain world.")
    g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "question")
    assert g.question_label.text() == "How long are ticks?"
    assert not g.answer_send.isEnabled()
    g.answer_edit.setPlainText("Default."); g.answer_send.click()
    qtbot.waitUntil(lambda: g.current() == "sheet")
    assert g.sheet_fields["prolog"].text() == SHEET["prolog"]
    assert g.sheet_fields["world_notes"].text() == "Keep the tone gentle.\nFew wars."
    assert "Sowing" in g.sheet_fields["calendar"].text() and "431-01-01" in g.sheet_fields["calendar"].text()
    g.deny_button.click()
    assert g.changes_label.text() == "Things to change" and g.changes_edit.isVisible()
    assert not g.changes_send.isEnabled()
    g.changes_edit.setPlainText("Grimmer."); g.changes_send.click()
    qtbot.waitUntil(lambda: g.sheet_fields["tone"].text() == "grim")
    assert fake_flow.calls == [("start", "Valdoria"), ("answer", "Default."), ("deny", "Grimmer.")]
    assert not g.changes_edit.isVisible()


def test_thinking_shown(qtbot, window, fake_flow):
    fake_flow.block = threading.Event()
    g = window.show_genesis()
    g.name_edit.setText("V"); g.description_edit.setPlainText("d"); g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "thinking")
    assert g.thinking_label.text() == "Thinking..."
    fake_flow.block.set()
    qtbot.waitUntil(lambda: g.current() == "sheet")


def test_value_error_shown_on_source_page(qtbot, window, fake_flow):
    fake_flow.steps = [ValueError("a world with the id 'valdoria' already exists")]
    g = window.show_genesis(); _fill(g); g.send_button.click()
    qtbot.waitUntil(lambda: "already exists" in g.error_label.text())
    assert g.current() == "premise" and "color" in g.error_label.styleSheet()


def test_confirm_failure_returns_to_sheet(qtbot, window, fake_flow):
    fake_flow.steps = [Sheet(SHEET)]; fake_flow.confirm_error = GenesisFailed("Canon too long.")
    g = window.show_genesis()
    g.name_edit.setText("Valdoria"); g.description_edit.setPlainText("x"); g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "sheet")
    g.confirm_button.click()
    qtbot.waitUntil(lambda: "Canon too long." in g.error_label.text())
    assert g.current() == "sheet"


def test_confirm_opens_world(qtbot, window, opened):
    g = window.show_genesis(); _fill(g); g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "sheet")
    g.confirm_button.click()
    qtbot.waitUntil(lambda: window.stack.currentWidget() is window.world_view)
    assert opened == ["valdoria"]


def test_confirm_open_failure_shown(qtbot, window):
    def boom(*a):
        raise RuntimeError("cannot open")
    window.session_factory = boom
    g = window.show_genesis(); _fill(g); g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "sheet")
    g.confirm_button.click()
    qtbot.waitUntil(lambda: "cannot open" in g.error_label.text())
    assert g.current() == "sheet" and window.stack.currentWidget() is g


def test_back_returns_to_start(qtbot, window):
    g = window.show_genesis(); g.back_button.click()
    assert window.stack.currentWidget() is window.start


def test_map_picked(qtbot, window, fake_flow, monkeypatch, tmp_path):
    png = tmp_path / "m.png"
    img = QImage(600, 400, QImage.Format_RGB32)
    img.fill(0xff0000)
    img.save(str(png))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(png), ""))
    seen = []
    orig = fake_flow.start
    fake_flow.start = lambda p: (seen.append(p.image), orig(p))[1]
    g = window.show_genesis(); _fill(g)
    g.map_button.click()
    pm = g.map_preview.pixmap()
    assert pm is not None and not pm.isNull() and pm.width() <= window.settings.limits.map_preview_px
    g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "sheet")
    assert seen[0][0] == "image/png" and seen[0][1] == png.read_bytes()


def test_close_during_genesis_call_stops_flow(qtbot, window, fake_flow, monkeypatch):
    fake_flow.block = threading.Event()
    g = window.show_genesis(); _fill(g); g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "thinking")
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    ev = QCloseEvent(); window.closeEvent(ev)
    assert ev.isAccepted() and window.genesis_stop.is_set()
    fake_flow.block.set()


def test_open_failure_retry_does_not_confirm_again(qtbot, window, fake_flow, opened):
    real = window.session_factory
    attempts = []
    def flaky(*a):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("cannot open")
        return real(*a)
    window.session_factory = flaky
    g = window.show_genesis(); _fill(g); g.send_button.click()
    qtbot.waitUntil(lambda: g.current() == "sheet")
    g.confirm_button.click()
    qtbot.waitUntil(lambda: "cannot open" in g.error_label.text())
    g.confirm_button.click()
    qtbot.waitUntil(lambda: window.stack.currentWidget() is window.world_view)
    assert fake_flow.calls.count(("confirm",)) == 1 and opened == ["valdoria"]
