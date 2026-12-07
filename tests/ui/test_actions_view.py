from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from chronicler.blocks import Choice, ChoiceBlock
from chronicler.calendar import Span
from chronicler.session import Rejected, Status
from chronicler.ui.actions_view import ChoiceBlockWidget, QuestionWidget, SpanInput


def test_span_input_reveal_and_defaults(qtbot):
    s = SpanInput(); qtbot.addWidget(s); s.show()
    assert s.span() is None and s.proceed_text() == "Let the Chronicler decide" and not s.months_edit.isVisible()
    qtbot.mouseClick(s.years_edit, Qt.LeftButton)
    assert s.years_edit.text() == "0" and s.months_edit.isVisible() and not s.days_edit.isVisible()
    qtbot.keyClicks(s.years_edit, "23")
    assert s.years_edit.text() == "23"
    qtbot.mouseClick(s.months_edit, Qt.LeftButton)
    assert s.months_edit.text() == "0" and s.days_edit.isVisible() and s.days_edit.text() == ""
    assert s.span() == Span(23, 0, 0) and s.proceed_text() == "Proceed"


def test_zero_span_error(qtbot, actions, fake_session):
    actions.observe_radio.click()
    qtbot.mouseClick(actions.span_input.years_edit, Qt.LeftButton)
    fake_session.span_error = "Choose a span longer than zero."
    actions.proceed_button.click()
    assert actions.span_error.text() == "Choose a span longer than zero." and fake_session.calls == []


def test_intervene_flow_and_rejection(qtbot, actions, fake_session):
    fake_session.intervene_result = Rejected("Which king?", "The king dies.")
    actions.intervene_radio.click()
    assert actions.intervene_label.text() == "Describe the intervention" and not actions.intervene_proceed.isEnabled()
    actions.intervene_edit.setPlainText("The king dies.")
    actions.intervene_proceed.click()
    actions.proceed_button.click()                     # span left to the Chronicler
    qtbot.waitUntil(lambda: actions.intervene_error.text() == "Which king?")
    assert actions.intervene_edit.toPlainText() == "The king dies."
    assert fake_session.calls[0][:3] == ("intervene", "The king dies.", None)


def test_choice_block_validation(qtbot):
    w = ChoiceBlockWidget(ChoiceBlock("inquiry", "Who rules?", ["A.", "B.", "C."], [], "Say who rules."))
    qtbot.addWidget(w)
    got = []
    w.chosen.connect(got.append)
    assert w.error_label.text() == "Say who rules." and [b.text() for b in w.option_buttons[1:]] == ["A.", "B.", "C."]
    w.option_buttons[0].click(); w.proceed_button.click()
    assert got == [] and w.error_label.text() == "Write your answer, or pick another option."
    w.option_buttons[3].click(); w.proceed_button.click()
    assert got == [Choice(4, "C.")]


def test_choice_block_read_only(qtbot):
    w = ChoiceBlockWidget(ChoiceBlock("inquiry", "Who rules?", ["A.", "B.", "C."]))
    qtbot.addWidget(w)
    w.read_only({"option": 1, "text": "Me."})
    assert w.option_buttons[0].isChecked() and w.own_edit.text() == "Me." and not w.proceed_button.isEnabled()


def test_undo_dialog(qtbot, actions, fake_session, monkeypatch):
    seen = []
    monkeypatch.setattr(QMessageBox, "question", lambda parent, title, text, *a: seen.append(text) or QMessageBox.No)
    actions.undo_radio.click()
    assert seen == ["This action will erase the previous step progress. Are you sure?"] and fake_session.calls == []


def test_undo_yes_shows_notice(qtbot, world_view, actions, fake_session, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    fake_session.status_value = Status("V Year 1", [], False, True, False)
    actions.refresh()
    actions.undo_radio.click()
    qtbot.waitUntil(lambda: world_view.notice_label.text() == "Undone.")
    assert fake_session.calls == [("undo",)]


def test_paused_allows_only_explore_and_undo(qtbot, actions, fake_session):
    fake_session.status_value = Status("V Year 1", [], True, True, False)
    actions.refresh()
    assert not actions.observe_radio.isEnabled() and not actions.intervene_radio.isEnabled()
    assert actions.explore_radio.isEnabled() and actions.undo_radio.isEnabled()


def test_explore_question_routed_to_answer(qtbot, world_view, actions, fake_session):
    fake_session.explore = lambda text, ask: (fake_session.calls.append(("explore", text, ask("Which?"))),
                                              fake_session._add("explore", text))[1]
    actions.explore_radio.click()
    actions.explore_edit.setPlainText("Tell me of Velm.")
    actions.explore_proceed.click()
    qtbot.waitUntil(lambda: world_view.question_widget is not None)
    q = world_view.question_widget
    assert isinstance(q, QuestionWidget) and q.question_label.text() == "Which?" and not q.send_button.isEnabled()
    q.answer_edit.setPlainText("The hold.")
    q.send_button.click()
    qtbot.waitUntil(lambda: ("explore", "Tell me of Velm.", "The hold.") in fake_session.calls)


def test_choice_block_asked_routed(qtbot, world_view, window, fake_session):
    got = []
    fake_session.messages.items[-1].state = "running"
    window.runner.start(lambda: got.append(window.runner.ask(ChoiceBlock("confirm", "Sure?", ["A.", "B.", "C."]))))
    qtbot.waitUntil(lambda: world_view.block_widget is not None)
    world_view.block_widget.option_buttons[1].click()
    world_view.block_widget.proceed_button.click()
    qtbot.waitUntil(lambda: got == [Choice(2, "A.")])
