"""The Explore action: clarification, Recall and Detail (spec §10.6)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from . import chron
from .calendar import Calendar
from .call import TickFailed
from .index import build_index
from .roles import DOMAIN_ROLES
from .state import load_state
from .step import StepError
from .textio import read_text, write_text
from .tick import App, _world_yaml, run_detail
from .tools import RecallTools

_STR = {"type": "string"}
PATHS = ("clarify", "unclear", "recall", "boundary", "not_recorded", "future", "detail")
_ROUTE_SCHEMA = {
    "type": "object", "required": ["path", "question", "owners", "answer", "records"],
    "additionalProperties": False,
    "properties": {"path": {"type": "string", "enum": list(PATHS)}, "question": _STR,
                   "owners": {"type": "array", "items": _STR}, "answer": _STR,
                   "records": {"type": "boolean"}}}
_RECALL_SCHEMA = {"type": "object", "required": ["answer"], "additionalProperties": False,
                  "properties": {"answer": _STR}}


@dataclass
class Route:
    path: str
    question: str
    owners: list[str]
    answer: str
    records: bool


@dataclass
class ExploreOutcome:
    answer: str
    prompt: int | None
    gave_up: bool
    question: str | None = None


def route(app: App, text: str, reply: str | None = None) -> Route:
    world, limits = app.main_world, app.cfg.limits
    paused = bool(load_state(world).paused)
    magic_none = str(_world_yaml(world).get("magic")) == "none"

    def check(data: dict) -> list[str]:
        path, errors = data["path"], []
        if path == "clarify":
            if reply is not None:
                errors.append("path clarify is not allowed after the user's reply; choose another path")
            if not data["question"].strip():
                errors.append("path clarify needs a question")
        elif path == "unclear":
            if reply is None:
                errors.append("path unclear is allowed only after the user's reply")
            if not data["answer"].strip():
                errors.append("path unclear needs an answer: the one-line explanation")
        elif path == "detail":
            owners = data["owners"]
            ordered = [r for r in DOMAIN_ROLES if r in owners]
            if not 1 <= len(owners) <= limits.explore_agents:
                errors.append(f"path detail needs 1 to {limits.explore_agents} owners")
            elif ordered != owners:
                errors.append("owners must be domain roles in pipeline order, without repeats")
            elif magic_none and "arcana" in owners:
                errors.append("arcana is not an owner in a world without magic")
        elif path in ("boundary", "not_recorded", "future") and not data["answer"].strip():
            errors.append(f"path {path} needs an answer")
        return errors

    data = chron.ask(app.env, "explore_route",
                     {"context": chron.context(world), "text": text, "clarification": reply,
                      "paused": paused}, _ROUTE_SCHEMA, check=check)
    found = Route(data["path"], data["question"], list(data["owners"]), data["answer"], data["records"])
    if paused and found.path == "detail":
        found.path = "recall"
    return found


def _log_reads(app: App, reads: list[str]) -> None:
    if not reads:
        return
    path = app.repo.local_dir / "app.log"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    old = read_text(path) if path.is_file() else ""
    write_text(path, old + "".join(f"{now} recall {p}\n" for p in reads))


def recall(app: App, text: str, *, newly: list[str] = (), detail_failed: bool = False,
           records: bool = False) -> str:
    world = app.main_world
    tools = RecallTools(world, build_index(world), allow_ticks=records)
    payload = {"context": chron.context(world), "text": text, "today": load_state(world).date,
               "newly_established": list(newly), "detail_failed": detail_failed,
               "paused": bool(load_state(world).paused)}
    try:
        data = chron.ask(app.env, "recall", payload, _RECALL_SCHEMA, tools=tools)
    finally:
        _log_reads(app, tools.reads)
        app.call_log.append({"kind": "recall", "reads": list(tools.reads)})
    return data["answer"]


def _detail(app: App, text: str, owners: list[str], records: bool) -> ExploreOutcome:
    repo = app.repo
    cal = Calendar.from_world(_world_yaml(app.main_world))
    prompt, base = repo.next_prompt(), repo.head()
    try:
        rec = run_detail(app, cal, prompt, owners, text)
    except TickFailed:
        repo.reset_main(base)
        return ExploreOutcome(recall(app, text, detail_failed=True, records=records), None, False)
    except BaseException:   # Stopped or any other failure leaves nothing committed
        repo.reset_main(base)
        raise
    repo.tag_prompt(prompt)
    repo.push_prompt(prompt)
    newly = list(dict.fromkeys(p for c in rec.calls for p in c.merged))
    return ExploreOutcome(recall(app, text, newly=newly, records=records), prompt, False)


def run_explore(app: App, text: str, ask_question: Callable[[str], str]) -> ExploreOutcome:
    if not text.strip():
        raise StepError("Write a question.")
    with app.repo.lock():
        g = app.repo.guard()
        if not g.ok:
            raise StepError(g.blocked)
        picked, asked = route(app, text), None
        if picked.path == "clarify":
            asked = picked.question
            picked = route(app, text, ask_question(asked))
            if picked.path == "unclear":
                return ExploreOutcome(picked.answer, None, True, asked)
        if picked.path in ("boundary", "not_recorded", "future"):
            return ExploreOutcome(picked.answer, None, False, asked)
        if picked.path == "detail":
            out = _detail(app, text, picked.owners, picked.records)
        else:
            out = ExploreOutcome(recall(app, text, records=picked.records), None, False)
        out.question = asked
        return out
