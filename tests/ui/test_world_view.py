import threading

from chronicler.session import Status


def test_panel_header_and_selection(qtbot, world_view, fake_session):
    v = world_view
    assert v.panel.header.text() == "Chronicle" and v.panel.list.count() == len(fake_session.messages.items)
    assert v.panel.list.currentRow() == v.panel.list.count() - 1


def test_status_only_on_last(qtbot, world_view, fake_session):
    fake_session.status_value = Status("Valdoria Year 3899 Month 11", ["Karth: famine"], False, True, False)
    world_view.refresh()
    assert world_view.status.status_label.text() == "Valdoria Year 3899 Month 11"
    assert [l.text() for l in world_view.status.ongoing_labels] == ["Karth: famine"]
    world_view.panel.list.setCurrentRow(0)
    assert not world_view.status.isVisible() and not world_view.actions.isVisible()


def test_waiting_header_and_hourglass(qtbot, world_view, fake_session):
    fake_session.block = threading.Event()
    world_view.actions.run_observe(None)
    qtbot.waitUntil(lambda: world_view.header_label.text() == "Choosing time span duration")
    world_view.runner.progress.emit({"kind": "span", "years": 23, "months": 0, "days": 0})
    world_view.runner.progress.emit({"kind": "agent", "role": "factions", "mode": "tick"})
    qtbot.waitUntil(lambda: world_view.waiting_label.text() == "The Chronicler thinks about politics...")
    assert world_view.header_label.text() == "Generating the chronicle for next 23 years"
    world_view.panel.list.setCurrentRow(0)
    qtbot.waitUntil(lambda: world_view.panel.hourglass_text() in ("⏳", "⌛"))
    assert not world_view.waiting_label.isVisible()
    fake_session.block.set()
    qtbot.waitUntil(lambda: world_view.panel.hourglass_text() == "")


def test_older_message_has_no_actions(qtbot, world_view, fake_session):
    world_view.panel.list.setCurrentRow(0)
    assert world_view.actions.isHidden() and world_view.debug_button.isVisible()


def test_paused_block_stays_answerable_after_explore(qtbot, world_view, fake_session):
    from chronicler.messages import Part
    older = fake_session.messages.items[-1]
    older.state = "paused"
    older.parts.append(Part("block", 3, block={"kind": "inquiry", "brief": "Who rules?", "options": ["A", "B", "C"]}))
    fake_session._add("explore", "More?")
    world_view.refresh()
    world_view.panel.list.setCurrentRow(len(fake_session.messages.items) - 2)
    block = world_view.message_view.open_block()
    assert block is not None
    block.option_buttons[1].setChecked(True)
    block.proceed_button.click()
    qtbot.waitUntil(lambda: any(c[0] == "answer_inquiry" for c in fake_session.calls))
