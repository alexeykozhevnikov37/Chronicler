"""One pass of the domain agents (tick) and one step of the world (spec §10.3)."""
from dataclasses import dataclass
from pathlib import Path

from .brief import build_brief, select_recently_ended
from .call import CallContext, run_agent_call
from .calendar import Calendar, Period, Span, parse_date, parse_span, split_until, within_limits
from .config import AppConfig
from .dossier import build_dossier, select_upstream_events
from .gitops import Repo
from .inbox import load_inbox, save_inbox
from .index import Index, archive_sweep, build_index, write_index
from .record import PassRecord, ids_in, last_reads, read_recent, write_record
from .roles import DOMAIN_ROLES
from .state import load_state, save_state
from .textio import load_yaml, read_text


class StepError(Exception):
    pass


@dataclass
class App:
    cfg: AppConfig
    repo: Repo
    client: object

    @property
    def main_world(self) -> Path:
        return self.cfg.repo / self.cfg.world_rel

    @property
    def agent_world(self) -> Path:
        return self.cfg.agent / self.cfg.world_rel


@dataclass
class StepResult:
    prompt: int
    ticks: list[PassRecord]
    date: str


def war_active(index: Index) -> bool:
    return any(r.owner == "conflict" and r.type == "war" and r.status == "active"
               for r in index.active.values())


def _world_yaml(world: Path) -> dict:
    return load_yaml(read_text(world / "world.yaml")) or {}


def run_tick(app: App, cal: Calendar, period: Period) -> PassRecord:
    cfg, repo, limits = app.cfg, app.repo, app.cfg.limits
    world = app.main_world
    end = str(period.end)

    # Start.
    state = load_state(world)
    tick = state.take("tick")
    inbox = load_inbox(world)
    index = build_index(world)
    _moved, unlinks = archive_sweep(world, index)
    for owner, linker, ended in unlinks:
        about = [linker, ended]
        if any(i.status == "pending" and i.kind == "unlink" and i.to == owner and i.about == about
               for i in inbox.items):
            continue
        inbox.add(tick, "archive", owner, "unlink", about, end, "archive", False,
                  f"{ended} has ended; move your link from {linker} to refs.")
    for entry in state.pop_due(period):
        inbox.add(tick, "schedule", entry["by"], "due", list(entry.get("about") or []),
                  entry["date"], "schedule", False, entry["what"])
    save_inbox(world, inbox)
    save_state(world, state)
    index = build_index(world)
    write_index(world, index)
    repo.commit_main(f"[{cfg.world}] T{tick} {end} | start")
    start_index = index
    n_recent = max(limits.recent_change_ticks, limits.recently_ended_ticks)
    recent = read_recent(world, tick, n_recent)

    # Agents 1-7.
    magic_none = str(_world_yaml(world).get("magic")) == "none"
    world_notes = read_text(world / "world_notes.md") if (world / "world_notes.md").exists() else ""
    ctx = CallContext(cfg=cfg, repo=repo, client=app.client, cal=cal, tick=tick, period=period,
                      index=index, inbox=inbox, state=state)
    events: list[dict] = []
    calls = []
    notes: list[str] = []
    for role in DOMAIN_ROLES:
        if role == "arcana" and magic_none:
            continue
        if ctx.call_no >= limits.calls_per_tick:
            notes.append(f"call ceiling of {limits.calls_per_tick} reached; "
                         f"agents from {role} on did not run")
            break
        pending = inbox.pending_for(role)
        seeds = [a for i in pending for a in i.about]
        upstream_ids = [a for e in events for a in e.get("affects") or []]
        regions = []
        for i in upstream_ids:
            r = ctx.index.active.get(i)
            if r is not None and r.region not in regions:
                regions.append(r.region)
        dossier = build_dossier(
            role, ctx.index, cal, period.start, limits, seeds=seeds, regions=regions,
            recently_changed=list(ids_in(recent, "changed", limits.recent_change_ticks)),
            upstream=upstream_ids, last_reads=last_reads(recent, role))
        upstream = select_upstream_events(events, seeds, [i.id for i in dossier.own], limits)
        recently_ended = select_recently_ended(
            ctx.index, ids_in(recent, "ended", limits.recently_ended_ticks), role,
            set(seeds) | set(upstream_ids))
        brief = build_brief(mode="tick", cal=cal, period=period, mandatory=[], inbox=pending,
                            state=state, world_notes=world_notes, upstream=upstream,
                            dossier=dossier, recently_ended=recently_ended)
        rec = run_agent_call(ctx, role, brief, [i.path for i in dossier.own],
                             dossier.foreign_paths)
        calls.append(rec)
        events.extend(rec.report["events"])

    # End.
    by_path = {r.path: r.id for r in ctx.index.active.values()}
    changed: list[str] = []
    for c in calls:
        for p in c.merged:
            i = by_path.get(p)
            if i is not None and i not in changed:
                changed.append(i)
    ended = sorted(
        i for i, r in start_index.active.items()
        if r.status == "active" and (i in ctx.index.tombstones
                                     or (i in ctx.index.active and ctx.index.active[i].status == "ended")))
    state.date = end
    state.age_texture(tick, limits)
    save_state(world, state)
    record = PassRecord(tick=tick, period=period, open_threads=state.open_threads,
                        digest=state.last_tick_digest, calls=calls, changed=changed,
                        ended=ended, notes=notes)
    write_record(world, record)
    write_index(world, ctx.index)
    repo.commit_main(f"[{cfg.world}] T{tick} {end} | end of tick")
    return record


def run_step(app: App, span: Span) -> StepResult:
    repo, world = app.repo, app.main_world
    with repo.lock():
        g = repo.guard()
        if not g.ok:
            raise StepError(g.reason)
        state = load_state(world)
        if state.paused:
            raise StepError("a step is paused waiting on an Inquiry")
        wy = _world_yaml(world)
        cal = Calendar.from_world(wy)
        start = parse_date(state.date)
        end = cal.add(start, span)
        tsl = wy.get("time_scale_limits") or {}
        missing = [k for k in ("min", "max") if k not in tsl]
        if missing:
            raise StepError("world.yaml has no time_scale_limits." + " or time_scale_limits.".join(missing))
        lo, hi = (parse_span(str(tsl[k]))[0] for k in ("min", "max"))
        if span.is_zero or not within_limits(cal, start, span, lo, hi):
            raise StepError(f"the span is zero or outside the time scale limits "
                            f"({tsl.get('min')} to {tsl.get('max')})")
        prompt = repo.next_prompt()
        limits = app.cfg.limits
        ticks: list[PassRecord] = []
        cur = start
        while cur < end:
            years = (limits.war_tick_years if war_active(build_index(world))
                     else limits.tick_years)
            period = split_until(cal, cur, end, years)[0]
            ticks.append(run_tick(app, cal, period))
            cur = period.end
        repo.tag_prompt(prompt)
        repo.push_prompt(prompt)
        return StepResult(prompt, ticks, str(end))
