"""The three file tools an agent may call, with a read log."""
from dataclasses import dataclass
from pathlib import Path

from chronicler.config import Limits
from chronicler.policy import PathError, can_read, can_write, classify, normalize_path
from chronicler.roles import DOMAIN_ROLES, FOLDER, TECH_FILE, TECH_READ
from chronicler.textio import read_text, write_text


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
        if self.mode in ("preflight", "delegate"):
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
