"""The three file tools an agent may call, with a read log."""
import random
from dataclasses import dataclass
from pathlib import Path

from chronicler.config import Limits
from chronicler.index import Index
from chronicler.policy import PathError, can_read, can_write, classify, normalize_path
from chronicler.roles import DOMAIN_ROLES, FOLDER, TECH_FILE, TECH_READ
from chronicler.textio import dump_yaml, read_text, write_text


class ToolError(Exception):
    pass


@dataclass(frozen=True)
class ReadEntry:
    path: str
    cls: str


def minimal_set(role: str, dossier_own: list[str], dossier_foreign: list[str],
                changed_domains: list[str] = ()) -> list[str]:
    if role == "continuity":
        out = ["world.yaml", "canon/general.md", "technology/general.yaml"]
        for d in changed_domains:
            if d not in DOMAIN_ROLES:
                continue
            out.append(f"canon/{FOLDER[d]}.md")
            stem = TECH_FILE[d]
            if stem is not None:
                out.append(f"technology/{stem}.yaml")
    else:
        out = ["world.yaml", "canon/general.md", f"canon/{FOLDER[role]}.md"]
        out += [f"technology/{s}.yaml" for s in TECH_READ[role]]
        out += list(dossier_own) + list(dossier_foreign)
    return list(dict.fromkeys(out))


class ToolBox:
    def __init__(self, role: str, world: Path, minimal: list[str], mode: str, limits: Limits):
        self.role = role
        self.world = Path(world)
        self.minimal = list(minimal)
        self.mode = mode
        self.limits = limits
        self.read_log: list[ReadEntry] = []
        self.written: list[str] = []
        self._capped: list[str] = []

    def _resolve(self, path: str, check=None) -> tuple[str, Path]:
        try:
            p = normalize_path(path)
        except PathError as e:
            raise ToolError(str(e)) from e
        if check is not None and not check(self.role, p):
            raise ToolError(f"path {p!r} is not allowed for role {self.role}")
        full = (self.world / p).resolve()
        if not full.is_relative_to(self.world.resolve()):
            raise ToolError(f"path {p!r} resolves outside the world folder")
        return p, full

    def begin_revision(self) -> None:
        self.mode = "revision"
        self._capped = []

    def read_necessary_files(self) -> dict[str, str]:
        out = {}
        for p in self.minimal:
            # A minimal path that is malformed or escapes the world reads as missing ("").
            try:
                _, f = self._resolve(p)
                out[p] = read_text(f) if f.is_file() else ""
            except (ToolError, OSError, UnicodeDecodeError):
                out[p] = ""
        return out

    def read_file(self, path: str) -> str:
        p, full = self._resolve(path, can_read)
        if not full.is_file():
            raise ToolError(f"file {p!r} does not exist")
        try:
            text = read_text(full)
        except (OSError, UnicodeDecodeError) as e:
            raise ToolError(f"cannot read {p!r}: {e}") from e
        if p not in self.minimal and all(e.path != p for e in self.read_log):
            self.read_log.append(ReadEntry(p, classify(self.role, p)))
        return text

    def write_file(self, path: str, content: str) -> None:
        if self.mode == "preflight":
            raise ToolError(f"writes are not allowed in {self.mode} mode")
        p, full = self._resolve(path, can_write)
        cap = {"revision": self.limits.revision_files, "explore": self.limits.explore_files}.get(self.mode)
        if cap is not None and p not in self._capped and len(self._capped) >= cap:
            raise ToolError(f"cannot write {p!r}: at most {cap} distinct files may be written in {self.mode} mode")
        if not isinstance(content, str):
            raise ToolError(f"cannot write {p!r}: content must be a string")
        try:
            write_text(full, content)
        except (OSError, ValueError) as e:
            raise ToolError(f"cannot write {p!r}: {e}") from e
        if p not in self._capped:
            self._capped.append(p)
        if p not in self.written:
            self.written.append(p)


class RecallTools:
    """Read-only tools of the Chronicler model: a name lookup and a policed file read."""

    def __init__(self, world: Path, index: Index, allow_ticks: bool):
        self.world = Path(world)
        self.index = index
        self.allow_ticks = allow_ticks
        self.reads: list[str] = []

    def find(self, name: str) -> str:
        out = []
        for h in self.index.find(name):
            if hasattr(h, "summary"):
                out.append({"id": h.id, "name": h.name, "type": h.type, "status": h.status,
                            "path": h.path, "summary": h.summary, "as_of": h.as_of})
            else:
                out.append({"id": h.id, "name": h.name, "type": h.type, "fate": h.fate,
                            "epitaph": h.epitaph, "ended": h.ended})
        return dump_yaml(out)

    def _allowed(self, p: str) -> bool:
        if classify("chronicler", p) in ("own", "foreign", "canon", "technology"):
            return True
        parts = p.split("/")
        folders = ("chronicle", "ticks") if self.allow_ticks else ("chronicle",)
        return len(parts) == 2 and parts[0] in folders and parts[1].endswith(".md") and len(parts[1]) > 3

    def read_file(self, path: str) -> str:
        try:
            p = normalize_path(path)
        except PathError as e:
            raise ToolError(str(e)) from e
        if not self._allowed(p):
            raise ToolError(f"path {p!r} cannot be read")
        full = (self.world / p).resolve()
        if not full.is_relative_to(self.world.resolve()) or not full.is_file():
            raise ToolError(f"file {p!r} does not exist")
        try:
            text = read_text(full)
        except (OSError, UnicodeDecodeError) as e:
            raise ToolError(f"cannot read {p!r}: {e}") from e
        self.reads.append(p)
        return text


class RollTool:
    """The Chronicler model's dice: a whole number from a to b inclusive, drawn by the app."""

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.rolls: list[tuple[int, int, int]] = []

    def roll_rnd(self, a, b) -> str:
        for v in (a, b):
            if isinstance(v, bool) or not isinstance(v, int):
                raise ToolError("roll_rnd needs whole numbers 'a' and 'b'.")
        if a > b:
            raise ToolError(f"roll_rnd needs a <= b, got a={a}, b={b}.")
        n = self.rng.randint(a, b)
        self.rolls.append((a, b, n))
        return str(n)


def render_minimal(files: dict[str, str]) -> str:
    out = []
    for path, text in files.items():
        text = text or "(empty)"
        out.append(f"=== {path} ===\n{text}" + ("" if text.endswith("\n") else "\n"))
    return "".join(out)


TOOL_SCHEMAS: list[dict] = [
    {
        "name": "read_necessary_files",
        "description": "Return the text of every file you are expected to read first: the world definition, "
                       "canon, technology files and your dossier. Missing files come back empty.",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "read_file",
        "description": "Read one file you are allowed to see, by its path relative to the world folder, "
                       "for example factions/karth.md.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Path relative to the world folder."}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_file",
        "description": "Create or replace one file you own, by its path relative to the world folder. "
                       "Give the complete new content of the file.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path relative to the world folder."},
                "content": {"type": "string", "description": "Complete new text of the file."},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
]

ROLL_TOOL_SCHEMA: dict = {
    "name": "roll_rnd",
    "description": "Roll a random whole number from a to b inclusive. Use the result as it is.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"a": {"type": "integer", "description": "Lowest possible number."},
                       "b": {"type": "integer", "description": "Highest possible number, not below a."}},
        "required": ["a", "b"],
        "additionalProperties": False,
    },
}

RECALL_TOOL_SCHEMAS: list[dict] = [
    {
        "name": "find",
        "description": "Look up a name or alias of an entity in the index, tombstones included.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "A name, alias or id."}},
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_file",
        "description": "Read one entity file, canon, technology or chronicle file by its path "
                       "relative to the world folder, for example factions/karth.md.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Path relative to the world folder."}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
]
