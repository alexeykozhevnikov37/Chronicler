"""The file tools an agent may call (batch read and write), with a read log."""
import copy
import random
from dataclasses import dataclass
from pathlib import Path

from chronicler.config import Limits
from chronicler.index import Index
from chronicler.observations import path_of as observations_path
from chronicler.policy import PathError, can_read, can_write, classify, normalize_path
from chronicler.reports import report_path
from chronicler.entity import EntityError, parse_entity
from chronicler.roles import CANON_FILE, DOMAIN_ROLES, FOLDER, TECH_FILE, TECH_READ
from chronicler.textio import dump_yaml, read_text, write_text


class ToolError(Exception):
    pass


@dataclass(frozen=True)
class ReadEntry:
    path: str
    cls: str


@dataclass(frozen=True)
class FailedRead:
    path: str
    reason: str


def shared_files(world: Path) -> list[str]:
    """The observations files, then the report files, that exist in the world, in pipeline order."""
    out = []
    for path_of in (observations_path, report_path):
        for role in DOMAIN_ROLES:
            path = path_of(role)
            if (Path(world) / path).is_file():
                out.append(path)
    return out


def minimal_set(role: str, dossier_own: list[str], dossier_foreign: list[str],
                changed_domains: list[str] = (), shared: list[str] = ()) -> list[str]:
    if role == "continuity":
        out = ["world.yaml", "canon/general.md", "technology/general.yaml"]
        for d in changed_domains:
            if d not in DOMAIN_ROLES:
                continue
            if CANON_FILE[d] is not None:
                out.append(f"canon/{CANON_FILE[d]}.md")
            stem = TECH_FILE[d]
            if stem is not None:
                out.append(f"technology/{stem}.yaml")
    else:
        out = ["world.yaml", "canon/general.md"]
        if CANON_FILE[role] is not None:
            out.append(f"canon/{CANON_FILE[role]}.md")
        out += [f"technology/{s}.yaml" for s in TECH_READ[role]]
        out += list(shared)
        out += list(dossier_own) + list(dossier_foreign)
    return list(dict.fromkeys(out))


class ToolBox:
    def __init__(self, role: str, world: Path, minimal: list[str], mode: str, limits: Limits,
                 read_only: bool = False):
        self.role = role
        self.world = Path(world)
        self.minimal = list(minimal)
        self.mode = mode
        self.read_mode = mode  # fixed at construction: decides reads and listings, also after begin_revision
        self.read_only = read_only
        self.limits = limits
        self.read_log: list[ReadEntry] = []
        self.written: list[str] = []
        self.failed_reads: list[FailedRead] = []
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

    def _read_one(self, path: str) -> tuple[str, str]:
        p, full = self._resolve(path, lambda r, q: can_read(r, q, self.read_mode))
        if not full.is_file():
            raise ToolError(f"file {p!r} does not exist")
        try:
            text = read_text(full)
        except (OSError, UnicodeDecodeError) as e:
            raise ToolError(f"cannot read {p!r}: {e}") from e
        if p not in self.minimal and all(e.path != p for e in self.read_log):
            self.read_log.append(ReadEntry(p, classify(self.role, p)))
        return p, text

    def read_files(self, paths: list[str]) -> dict:
        """Read several files; a path that fails is reported in `errors` and in `failed_reads`."""
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            raise ToolError("read_files needs a list of string paths.")
        if len(paths) > self.limits.tool_batch_files:
            raise ToolError(f"read_files takes at most {self.limits.tool_batch_files} paths per call.")
        files: dict[str, str] = {}
        errors: dict[str, str] = {}
        for path in paths:
            try:
                _, text = self._read_one(path)
                files[path] = text
            except ToolError as e:
                errors[path] = str(e)
                self.failed_reads.append(FailedRead(path, str(e)))
        return {"files": files, "errors": errors}

    def list_files(self, folder: str) -> str:
        """One line `<path> | <name> | <type>` per entity file of a domain folder, read from the agent folder.

        A listing is not a read: nothing goes to the read log."""
        folders = set(listable_folders(self.role, self.read_mode))
        if not isinstance(folder, str) or folder not in folders:
            raise ToolError(f"list_files needs one of these folders: {', '.join(sorted(folders))}.")
        lines = []
        for file in sorted((self.world / folder).glob("*.md")):
            if not file.is_file():
                continue
            path = f"{folder}/{file.name}"
            try:
                e = parse_entity(read_text(file), path)
                lines.append(f"{path} | {e.name} | {e.type}")
            except (EntityError, OSError, UnicodeDecodeError):
                lines.append(path)
        return "\n".join(lines) if lines else "(no files)"

    def write_files(self, files: list[dict]) -> list[str]:
        """Write a batch of files, all or none. The error names every bad entry."""
        if self.read_only:
            raise ToolError("A step is paused: this call may not write.")
        if self.mode == "preflight":
            raise ToolError(f"writes are not allowed in {self.mode} mode")
        if not isinstance(files, list):
            raise ToolError("write_files needs a list of {path, content} entries.")
        if len(files) > self.limits.tool_batch_files:
            raise ToolError(f"write_files takes at most {self.limits.tool_batch_files} files per call.")
        problems: list[str] = []
        planned: list[tuple[str, Path, str]] = []
        seen: set[str] = set()
        new_paths: list[str] = []
        for i, entry in enumerate(files):
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                problems.append(f"entry {i}: needs a string 'path' and a string 'content'")
                continue
            try:
                p, full = self._resolve(entry["path"], can_write)
            except ToolError as e:
                problems.append(f"{entry['path']!r}: {e}")
                continue
            if not isinstance(entry.get("content"), str):
                problems.append(f"{p!r}: content must be a string")
                continue
            if p in seen:
                problems.append(f"{p!r}: listed twice in one batch")
                continue
            seen.add(p)
            if p not in self._capped:
                new_paths.append(p)
            planned.append((p, full, entry["content"]))
        cap = {"revision": self.limits.revision_files, "explore": self.limits.explore_files}.get(self.mode)
        if cap is not None and len(self._capped) + len(new_paths) > cap:
            problems.append(f"at most {cap} distinct files may be written in {self.mode} mode "
                            f"({len(self._capped)} already written, {len(new_paths)} new in this batch)")
        if problems:
            raise ToolError("Nothing was written. " + "\n".join(problems))
        done: list[str] = []
        for p, full, content in planned:
            try:
                write_text(full, content)
            except (OSError, ValueError) as e:
                raise ToolError(f"cannot write {p!r}: {e}; already written in this batch: "
                                f"{', '.join(done) or 'none'}") from e
            done.append(p)
            if p not in self._capped:
                self._capped.append(p)
            if p not in self.written:
                self.written.append(p)
        return done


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
        "name": "read_files",
        "description": "Read several files you are allowed to see, by their paths relative to the world "
                       "folder, for example factions/karth.md. Returns the text of every file that could be "
                       "read under `files`, and the reason each failing path failed under `errors`.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"paths": {"type": "array", "items": {"type": "string"},
                                     "description": "Paths relative to the world folder."}},
            "required": ["paths"],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_files",
        "description": "Create or replace files you own, by their paths relative to the world folder. "
                       "Give the complete new content of every file. The batch is all or nothing: if any "
                       "entry is not allowed, nothing is written and the error names every bad entry.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"files": {"type": "array", "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path relative to the world folder."},
                    "content": {"type": "string", "description": "Complete new text of the file."},
                },
                "required": ["path", "content"],
                "additionalProperties": False,
            }}},
            "required": ["files"],
            "additionalProperties": False,
        },
    },
]

LIST_FILES_TOOL_SCHEMA: dict = {
    "name": "list_files",
    "description": "List the entity files of one domain folder, one line per file as "
                   "`path | name | type`, sorted by path. Use it to find a file outside the ones you were "
                   "given and to check that a thing does not exist before you create it. A listing is "
                   "not a read.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"folder": {"type": "string", "enum": [FOLDER[r] for r in DOMAIN_ROLES],
                                  "description": "A domain folder, for example factions."}},
        "required": ["folder"],
        "additionalProperties": False,
    },
}


def listable_folders(role: str, mode: str = "tick") -> list[str]:
    """What `list_files` accepts: the domain folders; in an explore call also the chronicle and the
    archive of the role's own folder (exact names, nothing else)."""
    folders = [FOLDER[r] for r in DOMAIN_ROLES]
    if mode == "explore" and role in DOMAIN_ROLES:
        folders += ["chronicle", f"_archive/{FOLDER[role]}"]
    return folders


def tool_schemas(role: str, mode: str = "tick") -> list[dict]:
    """The tools of a sub-agent role: the three file tools, and `list_files` for a domain role."""
    if role not in DOMAIN_ROLES:
        return list(TOOL_SCHEMAS)
    schema = copy.deepcopy(LIST_FILES_TOOL_SCHEMA)
    schema["input_schema"]["properties"]["folder"]["enum"] = listable_folders(role, mode)
    return TOOL_SCHEMAS + [schema]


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
