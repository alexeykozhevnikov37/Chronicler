from chronicler.ui.debug_view import debug_rows


def test_debug_rows():
    rows = debug_rows([
        {"kind": "agent", "name": "T1-1-economy", "role": "economy", "mode": "tick", "started": "2026-12-07T10:00:00",
         "seconds": 12.34, "model_seconds": 10.0, "usage": {"input": 100, "output": 20},
         "minimal": ["world.yaml"], "reads": [{"path": "world.yaml", "class": "canon"},
                                              {"path": "factions/velm.md", "class": "foreign"}],
         "written": ["economy/x.md"], "merged": ["economy/x.md"], "notes": [], "failed": "refusal"},
        {"kind": "chronicler", "call": "intake", "started": "s", "seconds": 1.0, "model_seconds": 0.9,
         "usage": {"input": 5, "output": 6}},
        {"kind": "moves", "archived": ["old"], "revived": [], "restored": ["velm"]},
        {"kind": "recall", "reads": ["a.md", "b.md"]}])
    assert rows[0][0] == "Economy" and rows[0][3] == "12.3" and rows[0][5] == "100/20"
    assert rows[0][7] == "factions/velm.md (foreign)" and "failed: refusal" in rows[0][10]
    assert rows[1][0] == "Chronicler: intake" and rows[2][10] == "archived: old, revived: , restored: velm"
    assert rows[3][0] == "Recall" and rows[3][7] == "a.md\nb.md"
    assert all(len(r) == 11 for r in rows)


def test_debug_dialog_opens(qtbot, world_view, fake_session):
    fake_session.messages.items[-1].debug = [{"kind": "chronicler", "call": "recall", "seconds": 1.0}]
    world_view.refresh()
    world_view.panel.list.setCurrentRow(world_view.panel.list.count() - 1)
    world_view.debug_button.click()
    d = world_view.debug_dialog
    assert d.table.columnCount() == 11 and d.windowTitle().startswith("Debug: ")
    assert d.table.rowCount() == 1 and d.table.item(0, 0).text() == "Chronicler: recall"


def test_debug_rows_tolerate_missing_keys():
    rows = debug_rows([{"kind": "agent", "reads": [{}, {"path": "a.md"}], "minimal": []}])
    assert len(rows) == 1 and len(rows[0]) == 11
