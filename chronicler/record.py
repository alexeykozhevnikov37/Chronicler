"""Pass records `ticks/NNNN.md` (§7.7); their frontmatter is the app's tick memory."""
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .calendar import Period
from .runner import Usage
from .textio import dump_yaml, load_yaml, read_text, write_text
from .tools import ReadEntry


@dataclass
class CallRecord:
    name: str
    role: str
    mode: str
    brief: dict
    minimal: list[str]
    reads: list[ReadEntry]
    written: list[str]
    report: dict | None
    merged: list[str]
    usage: Usage
    turns: int
    notes: list[str] = field(default_factory=list)
    base: str = ""
    commit: str | None = None


@dataclass
class PassRecord:
    tick: int
    period: Period
    open_threads: str
    digest: str
    calls: list[CallRecord]
    changed: list[str] = field(default_factory=list)
    ended: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def record_path(tick: int) -> str:
    return f"ticks/{tick:04d}.md"


def _bullets(items) -> str:
    return "".join(f"- {i}\n" for i in items) if items else "(none)\n"


def _fence(obj) -> str:
    return "```yaml\n" + dump_yaml(obj) + "```\n"


def _reads_by_role(rec: PassRecord) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for c in rec.calls:
        seen = out.setdefault(c.role, [])
        for r in c.reads:
            if r.path not in seen:
                seen.append(r.path)
    return out


def render_record(rec: PassRecord) -> str:
    front = {
        "tick": rec.tick,
        "period": {"start": str(rec.period.start), "end": str(rec.period.end)},
        "calls": len(rec.calls),
        "reads": _reads_by_role(rec),
        "changed": list(rec.changed),
        "ended": list(rec.ended),
    }
    out = ["---\n", dump_yaml(front), "---\n", f"# Tick {rec.tick}\n\n"]
    out.append("## Header\n\n")
    out.append(f"- Period: {rec.period.start} to {rec.period.end}\n")
    out.append(f"- Open threads: {rec.open_threads}\n")
    out.append(f"- Digest: {rec.digest}\n")
    out.append(f"- Calls: {len(rec.calls)}\n\n")
    for c in rec.calls:
        out.append(f"## {c.name}\n\n### Brief\n\n{_fence(c.brief)}\n")
        out.append(f"### Minimal set\n\n{_bullets(c.minimal)}\n")
        out.append("### Read log\n\n| path | class |\n| --- | --- |\n")
        out.extend(f"| {r.path} | {r.cls} |\n" for r in c.reads)
        out.append(f"\n### Written\n\n{_bullets(c.written)}\n")
        out.append(f"### Merged\n\n{_bullets(c.merged)}\n")
        out.append("### Report\n\n" + (_fence(c.report) if c.report is not None else "(none)\n") + "\n")
        u = c.usage
        out.append(f"### Usage\n\ninput {u.input}, output {u.output}, cache read {u.cache_read}, "
                   f"cache write {u.cache_write}, turns {c.turns}\n\n")
        if c.notes:
            out.append(f"### Notes\n\n{_bullets(c.notes)}\n")
    out.append("## Reads\n\n| agent | minimal set size | extra reads |\n| --- | --- | --- |\n")
    for c in rec.calls:
        extra = [r for r in c.reads if r.path not in set(c.minimal)]
        out.append(f"| {c.name} | {len(c.minimal)} | {len(extra)} |\n")
    out.append(f"\n## Chronicler notes\n\n{_bullets(rec.notes)}\n")
    out.append("## Verdict\n\nNo audit in this version.\n")
    return "".join(out)


def write_record(world: Path, rec: PassRecord) -> str:
    path = record_path(rec.tick)
    write_text(Path(world) / path, render_record(rec))
    return path


def _frontmatter(path: Path) -> dict | None:
    try:
        text = read_text(path)
    except (OSError, UnicodeDecodeError):
        return None
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 3)
    if end < 0:
        return None
    try:
        fm = load_yaml(text[4:end + 1])
    except yaml.YAMLError:
        return None
    return fm if isinstance(fm, dict) else None


def read_recent(world: Path, tick: int, n: int) -> list[dict]:
    out = []
    for t in range(tick - 1, tick - n - 1, -1):
        if t < 0:
            break
        fm = _frontmatter(Path(world) / record_path(t))
        if fm is not None:
            out.append(fm)
    return out


def last_reads(recent: list[dict], role: str) -> list[str]:
    for fm in recent:
        reads = fm.get("reads")
        if isinstance(reads, dict) and role in reads:
            return list(reads[role])
    return []


def ids_in(recent: list[dict], key: str, n: int) -> set[str]:
    out: set[str] = set()
    for fm in recent[:n]:
        v = fm.get(key)
        if isinstance(v, list):
            out.update(v)
    return out
