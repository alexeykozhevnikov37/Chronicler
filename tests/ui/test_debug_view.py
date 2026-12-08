from chronicler.ui.debug_view import COLUMNS, debug_rows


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
    assert rows[0][COLUMNS.index("Extra reads")] == "factions/velm.md (foreign)"
    assert "failed: refusal" in rows[0][COLUMNS.index("Notes")]
    assert rows[1][0] == "Chronicler: intake" and rows[2][COLUMNS.index("Notes")] == "archived: old, revived: , restored: velm"
    assert rows[3][0] == "Recall" and rows[3][COLUMNS.index("Extra reads")] == "a.md\nb.md"
    assert all(len(r) == len(COLUMNS) for r in rows)


def test_debug_dialog_opens(qtbot, world_view, fake_session):
    fake_session.messages.items[-1].debug = [{"kind": "chronicler", "call": "recall", "seconds": 1.0}]
    world_view.refresh()
    world_view.panel.list.setCurrentRow(world_view.panel.list.count() - 1)
    world_view.debug_button.click()
    d = world_view.debug_dialog
    assert d.table.columnCount() == len(COLUMNS) and d.windowTitle().startswith("Debug: ")
    assert d.table.rowCount() == 1 and d.table.item(0, 0).text() == "Chronicler: recall"


def test_debug_rows_tolerate_missing_keys():
    rows = debug_rows([{"kind": "agent", "reads": [{}, {"path": "a.md"}], "minimal": []}])
    assert len(rows) == 1 and len(rows[0]) == len(COLUMNS)


def test_debug_rows_show_dossier_foreign_and_failed_reads():
    from chronicler.ui.debug_view import COLUMNS
    rows = debug_rows([{"kind": "agent", "role": "factions", "minimal": ["a.md"],
                        "dossier": [{"path": "factions/a.md", "reason": "ongoing"}],
                        "foreign": ["population/b.md"],
                        "failed_reads": [{"path": "x.md", "reason": "gone"}],
                        "reads": [{"path": "y.md", "class": "own"}]}])
    r = rows[0]
    assert r[COLUMNS.index("Dossier")] == "factions/a.md (ongoing)"
    assert r[COLUMNS.index("Foreign")] == "population/b.md"
    assert "x.md" in r[COLUMNS.index("Failed reads")] and "gone" in r[COLUMNS.index("Failed reads")]
    assert r[COLUMNS.index("Extra reads")] == "y.md (own)"
    assert len(r) == len(COLUMNS)
