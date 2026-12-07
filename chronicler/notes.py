"""World notes (§7.9): `- [n-NN] text (source: P-NNNN)` lines."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import Limits

_NOTE_RE = re.compile(r"^- \[([^\]]+)\] (.*?) \(source: ([^)]*)\)\s*$")


@dataclass
class Note:
    id: str
    text: str
    source: str


@dataclass
class NoteChange:
    content: str   # the whole new world_notes.md
    summary: str   # one line for the message


def render_notes(notes: list[Note]) -> str:
    return "".join(f"- [{n.id}] {n.text} (source: {n.source})\n" for n in notes)


def parse_notes(text: str) -> tuple[list[Note], list[str]]:
    notes: list[Note] = []
    errors: list[str] = []
    for raw in text.split("\n"):
        raw = raw.rstrip("\r")
        if not raw.startswith("- "):
            continue
        m = _NOTE_RE.match(raw)
        if m:
            notes.append(Note(m.group(1), m.group(2).strip(), m.group(3).strip()))
        else:
            errors.append(raw)
    return notes, errors


def validate_notes(notes: list[Note], limits: Limits) -> list[str]:
    msgs = []
    if len(notes) > limits.notes_max:
        msgs.append(f"{len(notes)} notes, cap is {limits.notes_max}")
    seen: set[str] = set()
    for n in notes:
        if n.id in seen:
            msgs.append(f"duplicate note id '{n.id}'")
        seen.add(n.id)
        if len(n.text) > limits.note_chars:
            msgs.append(f"note [{n.id}] has {len(n.text)} characters, cap is {limits.note_chars}")
    return msgs
