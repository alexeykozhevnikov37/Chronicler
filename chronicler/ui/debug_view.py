"""The debug view of a message (v10 §17.6): its calls, timings, file lists and app moves."""
from PySide6.QtWidgets import QAbstractItemView, QDialog, QTableWidget, QTableWidgetItem, QVBoxLayout

from chronicler.logs import call_sections
from chronicler.roles import DISPLAY

COLUMNS = ["What", "Mode", "Started", "Seconds", "Model s", "Tokens in/out", "Read", "Dossier", "Foreign",
           "Extra reads", "Failed reads", "Written", "Merged", "Notes"]


def _seconds(value) -> str:
    return f"{float(value or 0):.1f}"


def _tokens(entry: dict) -> str:
    usage = entry.get("usage") or {}
    return f"{usage.get('input', 0)}/{usage.get('output', 0)}"


def _row(what: str, entry: dict, **cells: str) -> list[str]:
    row = [what, str(entry.get("mode", "")), str(entry.get("started", "")), _seconds(entry.get("seconds")),
           _seconds(entry.get("model_seconds")), _tokens(entry)] + [""] * (len(COLUMNS) - 6)
    for column, value in cells.items():
        row[COLUMNS.index(column)] = value
    return row


def _agent(e: dict) -> list[str]:
    minimal = list(e.get("minimal", []))
    sections = call_sections(e)
    notes = list(e.get("notes", []))
    if e.get("failed"):
        notes.append(f"failed: {e.get('failed')}")
    role = str(e.get("role", ""))
    return _row(DISPLAY.get(role, role.capitalize()), e, **{
        "Read": "\n".join(minimal), "Dossier": "\n".join(sections["dossier"]),
        "Foreign": "\n".join(sections["foreign"]), "Extra reads": "\n".join(sections["voluntary reads"]),
        "Failed reads": "\n".join(sections["failed reads"]), "Written": "\n".join(e.get("written", [])),
        "Merged": "\n".join(e.get("merged", [])), "Notes": "\n".join(notes)})


def debug_rows(debug: list[dict]) -> list[list[str]]:
    rows = []
    for e in debug:
        kind = e.get("kind")
        if kind == "agent":
            rows.append(_agent(e))
        elif kind == "chronicler":
            rows.append(_row(f"Chronicler: {e.get('call', '')}", e))
        elif kind == "moves":
            notes = ", ".join(f"{k}: {', '.join(e.get(k, []))}" for k in ("archived", "revived", "restored"))
            rows.append(_row("App moves", e, Notes=notes))
        elif kind == "recall":
            rows.append(_row("Recall", e, **{"Extra reads": "\n".join(e.get("reads", []))}))
    return rows


class DebugDialog(QDialog):
    def __init__(self, message, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Debug: {message.text}")
        rows = debug_rows(message.debug)
        self.table = QTableWidget(len(rows), len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                self.table.setItem(r, c, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()
        self.table.resizeRowsToContents()
        QVBoxLayout(self).addWidget(self.table)
