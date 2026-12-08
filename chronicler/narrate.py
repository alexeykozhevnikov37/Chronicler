"""The Chronicler's two judgments wired into the engine: the end-of-tick digest and status
items, and the chronicle entry of a step (§7.8, §10.3, §11)."""
from dataclasses import asdict
from functools import partial
from pathlib import Path

from . import chron
from .call import CallContext
from .decree import canon_ids
from .entity import EntityError, load_entity
from .index import build_index
from .prompts import tone_guideline
from .record import read_recent
from .state import load_state
from .step import StepState
from .textio import dump_yaml, read_text, write_text
from .tick import App, TickState

_STR = {"type": "string"}
_IDS = {"type": "array", "items": _STR}
_ITEMS = {"type": "array", "items": {
    "type": "object", "required": ["entity", "what"], "additionalProperties": False,
    "properties": {"entity": _STR, "what": _STR}}}

_TICK_SCHEMA = {
    "type": "object",
    "required": ["digest", "open_threads", "texture", "used_texture", "ongoing_shown"],
    "additionalProperties": False,
    "properties": {"digest": _STR, "open_threads": _STR, "texture": _IDS, "used_texture": _IDS,
                   "ongoing_shown": _ITEMS}}

_CHRONICLE_SCHEMA = {
    "type": "object", "required": ["title", "narrative", "facts_used"], "additionalProperties": False,
    "properties": {"title": _STR, "narrative": _STR, "facts_used": _IDS}}


def _ongoing(world: Path) -> list[dict]:
    return [{"entity": r.id, "name": r.name, "what": o["what"], "since": o["since"]}
            for r in build_index(world).active.values() if r.status == "active"
            for o in r.ongoing]


def end_of_tick(app: App, ts: TickState, ctx: CallContext) -> None:
    world, limits, state = app.main_world, app.cfg.limits, ctx.state
    event_ids = {e["id"] for e in ts.events}
    pool_ids = {t["event"] for t in state.texture_pool}
    ongoing = _ongoing(world)
    known = {(o["entity"], o["what"]) for o in ongoing}

    def check(data: dict) -> list[str]:
        errors = [f"texture id {i!r} is not an event of this tick"
                  for i in data["texture"] if i not in event_ids]
        errors += [f"texture id {i!r} is already in the texture pool"
                   for i in data["texture"] if i in pool_ids]
        if len(set(data["texture"])) != len(data["texture"]):
            errors.append("texture lists an id twice")
        errors += [f"used_texture id {i!r} is not in the texture pool"
                   for i in data["used_texture"] if i not in pool_ids]
        shown = [(i["entity"], i["what"]) for i in data["ongoing_shown"]]
        errors += [f"ongoing_shown item {e!r}/{w!r} is not an ongoing item"
                   for e, w in shown if (e, w) not in known]
        if len(set(shown)) != len(shown):
            errors.append("ongoing_shown lists an item twice")
        if len(shown) > limits.ongoing_shown:
            errors.append(f"ongoing_shown has more than {limits.ongoing_shown} items")
        return errors

    # The state of this tick is still in memory: the context shows it, not the file.
    context = chron.context(world)
    context["state"] = {k: v for k, v in asdict(state).items() if k != "paused"}
    payload = {"context": context,
               "period": {"start": str(ts.period.start), "end": str(ts.period.end)},
               "events": ts.events, "verdict_notes": (ts.verdict or {}).get("notes") or "",
               "texture_pool": state.texture_pool, "ongoing": ongoing}
    data = chron.ask(app.env, "end_of_tick", payload, _TICK_SCHEMA, check=check)
    state.last_tick_digest = data["digest"]
    state.open_threads = data["open_threads"]
    summaries = {e["id"]: e.get("summary", "") for e in ts.events}
    state.texture_pool += [{"event": i, "summary": summaries[i], "added_tick": ts.tick}
                           for i in data["texture"]]
    state.use_texture(data["used_texture"])
    state.age_texture(ts.tick, limits)
    shown = ongoing if len(ongoing) <= limits.ongoing_shown else data["ongoing_shown"]
    state.ongoing_shown = [{"entity": i["entity"], "what": i["what"]} for i in shown]


def _entry_path(world: Path, prompt: int, date: str | None = None) -> Path | None:
    if date is not None:
        return world / "chronicle" / f"P-{prompt:04d}-{date}.md"
    return next(iter(sorted((world / "chronicle").glob(f"P-{prompt:04d}-*.md"))), None)


def chronicle_traits(world, events: list[dict]) -> dict[str, list[dict]]:
    """The traits of the active entities that the events affect, for the chronicle input (§11)."""
    index = build_index(world)
    out: dict[str, list[dict]] = {}
    for event in events:
        for i in event.get("affects") or []:
            rec = index.active.get(i)
            if i in out or rec is None or rec.status != "active":
                continue
            try:
                entity = load_entity(Path(world) / rec.path, rec.path)
            except (EntityError, OSError, UnicodeDecodeError):
                continue
            traits = [{"what": t.get("what", ""), "because": t.get("because", "")}
                      for t in entity.traits if isinstance(t, dict)]
            if traits:
                out[i] = traits
    return out


def end_of_step(app: App, step: StepState) -> None:
    world = app.main_world
    state = load_state(world)
    index = build_index(world)
    valid = ({e["id"] for e in step.events} | set(index.active) | set(index.tombstones)
             | canon_ids(world))

    def check(data: dict) -> list[str]:
        return [f"facts_used id {i!r} does not resolve" for i in data["facts_used"] if i not in valid]

    rec = (read_recent(world, step.tick + 1, 1) or [{}])[0] if step.tick is not None else {}
    payload = {"context": chron.context(world), "span": step.span,
               "tick": {"tick": step.tick, "period": rec.get("period"),
                        "digest": state.last_tick_digest},
               "events": step.events, "traits": chronicle_traits(world, step.events),
               "texture_pool": state.texture_pool, "narration": state.narration}
    guideline = tone_guideline(app.env.prompts_dir, payload["context"]["world"].get("tone"))
    data = chron.ask(app.env, "chronicle", payload, _CHRONICLE_SCHEMA, check=check, guideline=guideline)
    front = {"prompts": step.prompts, "tick": step.tick, "title": data["title"],
             "facts_used": data["facts_used"]}
    narrative = data["narrative"].rstrip("\n") + "\n"
    write_text(_entry_path(world, step.prompts[-1], state.date),
               "---\n" + dump_yaml(front) + "---\n" + narrative)


def chronicle_text(world: Path, prompt: int) -> str | None:
    path = _entry_path(Path(world), prompt)
    if path is None:
        return None
    text = read_text(path)
    end = text.find("\n---\n", 3) if text.startswith("---\n") else -1
    return text[end + 5:] if end >= 0 else text


def wire(app: App) -> None:
    app.end_of_tick = partial(end_of_tick, app)
    app.end_of_step = partial(end_of_step, app)
