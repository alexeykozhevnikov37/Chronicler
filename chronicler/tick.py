"""One pass of the domain agents (tick) and one step of the world (spec §10.3)."""
import copy
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .brief import build_brief, build_continuity_brief, select_recently_ended
from .call import CallContext, call_with_retry, run_agent_call, run_continuity_call
from .calendar import Calendar, Period, Span, parse_date, parse_span, split_until, within_limits
from .config import AppConfig
from .dossier import Dossier, DossierItem, build_dossier, select_upstream_events
from .gitops import Repo
from .inbox import load_inbox, save_inbox
from .index import Index, archive_sweep, build_index, restore, write_index
from .packet import build_packet, call_summary, changed_domains
from .record import CallRecord, PassRecord, ids_in, last_reads, read_recent, write_record
from .roles import DOMAIN_ROLES, owner_of
from .runner import CallFailed
from .state import load_state, save_state
from .verdict import Verdict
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


@dataclass
class TickState:
    """Everything a tick needs to stop after any stage and continue later (serializable)."""
    tick: int
    pass_id: str
    period: Period
    zero_time: bool
    mandatory: list[dict]
    roles: list[str]
    events: list[dict]
    ran: list[str]
    call_no: int
    start_active: list[str]
    next_role: str | None
    notes: list[str]
    revivals: list[str]
    verdict: dict | None
    done: list[dict]
    calls: list[CallRecord] = field(default_factory=list)

    def to_dict(self) -> dict:
        return copy.deepcopy({
            "tick": self.tick, "pass_id": self.pass_id,
            "period": {"start": str(self.period.start), "end": str(self.period.end)},
            "zero_time": self.zero_time, "mandatory": self.mandatory, "roles": self.roles,
            "events": self.events, "ran": self.ran, "call_no": self.call_no,
            "start_active": self.start_active, "next_role": self.next_role, "notes": self.notes,
            "revivals": self.revivals, "verdict": self.verdict, "done": self.done,
        })

    @classmethod
    def from_dict(cls, d: dict) -> "TickState":
        d = copy.deepcopy(d)
        period = Period(parse_date(str(d["period"]["start"])), parse_date(str(d["period"]["end"])))
        return cls(tick=int(d["tick"]), pass_id=str(d["pass_id"]), period=period,
                   zero_time=bool(d["zero_time"]), mandatory=list(d["mandatory"] or []),
                   roles=list(d["roles"] or []), events=list(d["events"] or []),
                   ran=list(d["ran"] or []), call_no=int(d["call_no"]),
                   start_active=list(d["start_active"] or []), next_role=d.get("next_role"),
                   notes=list(d["notes"] or []), revivals=list(d["revivals"] or []),
                   verdict=d.get("verdict"), done=list(d["done"] or []))


def make_ctx(app: App, cal: Calendar, ts: TickState) -> CallContext:
    world = app.main_world
    return CallContext(cfg=app.cfg, repo=app.repo, client=app.client, cal=cal, tick=ts.tick,
                       period=ts.period, index=build_index(world), inbox=load_inbox(world),
                       state=load_state(world), ran=list(ts.ran), call_no=ts.call_no,
                       pass_id=ts.pass_id)


def _sync(ts: TickState, ctx: CallContext) -> None:
    ts.ran = list(ctx.ran)
    ts.call_no = ctx.call_no


def _finish_call(ts: TickState, ctx: CallContext, rec: CallRecord) -> None:
    ts.calls.append(rec)
    ts.done.append(call_summary(rec))
    ts.events.extend(rec.report.get("events") or [])
    _sync(ts, ctx)


def start_tick(app: App, cal: Calendar, period: Period, mandatory: list[dict]) -> TickState:
    cfg, repo, limits = app.cfg, app.repo, app.cfg.limits
    world = app.main_world
    end = str(period.end)
    state = load_state(world)
    tick = state.take("tick")
    inbox = load_inbox(world)
    index = build_index(world)
    start_notes: list[str] = []
    prev = read_recent(world, tick, 1)
    for rid in (prev[0].get("revivals") or []) if prev else []:
        if rid in index.tombstones:
            restore(world, index, rid)
            start_notes.append(f"revived {rid}")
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
    magic_none = str(_world_yaml(world).get("magic")) == "none"
    roles = [r for r in DOMAIN_ROLES if not (r == "arcana" and magic_none)]
    return TickState(
        tick=tick, pass_id=f"T{tick}", period=period, zero_time=False, mandatory=list(mandatory),
        roles=roles, events=[], ran=[], call_no=0,
        start_active=[i for i, r in index.active.items() if r.status == "active"],
        next_role=None, notes=start_notes, revivals=[], verdict=None, done=[])


def _brief_and_dossier(app: App, cal: Calendar, ts: TickState, ctx: CallContext, recent: list[dict],
                       role: str, pending: list, extra_seeds: list[str],
                       revision: list[str] | None = None, dossier: Dossier | None = None):
    limits = app.cfg.limits
    world = app.main_world
    world_notes = read_text(world / "world_notes.md") if (world / "world_notes.md").exists() else ""
    today = ts.period.end if ts.zero_time else ts.period.start
    seeds = [a for i in pending for a in i.about] + extra_seeds
    upstream_ids = [a for e in ts.events for a in e.get("affects") or []]
    regions: list[str] = []
    for i in upstream_ids:
        r = ctx.index.active.get(i)
        if r is not None and r.region not in regions:
            regions.append(r.region)
    if dossier is None:
        dossier = build_dossier(
            role, ctx.index, cal, today, limits, seeds=seeds, regions=regions,
            recently_changed=list(ids_in(recent, "changed", limits.recent_change_ticks)),
            upstream=upstream_ids, last_reads=last_reads(recent, role))
    upstream = select_upstream_events(ts.events, seeds, [i.id for i in dossier.own], limits)
    recently_ended = select_recently_ended(
        ctx.index, ids_in(recent, "ended", limits.recently_ended_ticks), role,
        set(seeds) | set(upstream_ids))
    brief = build_brief(
        mode="tick", cal=cal, period=None if ts.zero_time else ts.period, mandatory=ts.mandatory,
        inbox=pending, state=ctx.state, world_notes=world_notes, upstream=upstream,
        dossier=dossier, recently_ended=recently_ended, revision=revision,
        date=str(ts.period.end) if ts.zero_time else None)
    return brief, dossier


def _recent(app: App, ts: TickState) -> list[dict]:
    limits = app.cfg.limits
    n_recent = max(limits.recent_change_ticks, limits.recently_ended_ticks)
    return read_recent(app.main_world, ts.tick, n_recent)


def run_agents(app: App, cal: Calendar, ts: TickState, ctx: CallContext) -> list[dict]:
    limits = app.cfg.limits
    recent = _recent(app, ts)
    mandatory_about = [a for m in ts.mandatory for a in m.get("about") or []]
    start = ts.roles.index(ts.next_role) if ts.next_role in ts.roles else 0
    for role in ts.roles[start:]:
        if ctx.call_no >= limits.calls_per_tick - 1:
            ts.notes.append(f"call ceiling of {limits.calls_per_tick} reached; "
                            f"agents from {role} on did not run")
            break
        ts.next_role = role
        pending = ctx.inbox.pending_for(role)
        brief, dossier = _brief_and_dossier(app, cal, ts, ctx, recent, role, pending, mandatory_about)
        own, foreign = [i.path for i in dossier.own], dossier.foreign_paths
        try:
            rec = call_with_retry(ctx, role, lambda: run_agent_call(ctx, role, brief, own, foreign),
                                  ts.notes)
        finally:
            _sync(ts, ctx)
        _finish_call(ts, ctx, rec)
        for q in rec.report.get("inquiries") or []:
            ts.notes.append(f"inquiry from {role}: {q['question']}")
    ts.next_role = None
    return []


def run_followups(app: App, cal: Calendar, ts: TickState, ctx: CallContext) -> None:
    limits = app.cfg.limits
    event_importance = {e["id"]: e["importance"] for e in ts.events}
    importance = {i.id: event_importance.get(i.source, 0) for i in ctx.inbox.items}
    items = ctx.inbox.urgent_for_followup(ctx.ran, importance, limits.followups_per_tick)
    recent = _recent(app, ts)
    for item in items:
        if ctx.call_no + 1 >= limits.calls_per_tick:
            ts.notes.append("call ceiling reached; follow-ups left for the next tick")
            break
        revision = [f"Apply the urgent request {item.id} now: {item.text}"]
        brief, dossier = _brief_and_dossier(app, cal, ts, ctx, recent, item.to, [item],
                                            [], revision)
        own, foreign = [i.path for i in dossier.own], dossier.foreign_paths
        try:
            rec = call_with_retry(
                ctx, item.to,
                lambda: run_agent_call(ctx, item.to, brief, own, foreign, mode="revision", ordinary=True),
                ts.notes)
        finally:
            _sync(ts, ctx)
        _finish_call(ts, ctx, rec)


def run_audit(app: App, cal: Calendar, ts: TickState, ctx: CallContext) -> Verdict:
    world = app.main_world
    period = None if ts.zero_time else {"from": str(cal.add_days(ts.period.start, 1)),
                                        "to": str(ts.period.end)}
    packet = build_packet(repo=app.repo, cfg=app.cfg, world=world, pass_id=ts.pass_id, period=period,
                          calls=ts.done, inbox=ctx.inbox, index=ctx.index, tick=ts.tick,
                          today=ts.period.end)
    world_notes = read_text(world / "world_notes.md") if (world / "world_notes.md").exists() else ""
    brief = build_continuity_brief("audit", world_notes=world_notes, packet=packet)
    domains = changed_domains(ts.done)
    mandatory_ids = {m["id"] for m in ts.mandatory}
    try:
        verdict, rec = call_with_retry(
            ctx, "continuity",
            lambda: run_continuity_call(ctx, brief, "audit", changed_domains=domains,
                                        roles_in_pass=list(ctx.ran), mandatory_ids=mandatory_ids),
            ts.notes)
    finally:
        _sync(ts, ctx)
    _finish_call(ts, ctx, rec)
    ts.verdict = asdict(verdict)
    return verdict


def apply_verdict(app: App, cal: Calendar, ts: TickState, ctx: CallContext, verdict: Verdict) -> None:
    limits = app.cfg.limits
    world = app.main_world
    recent = _recent(app, ts)
    by_path = {r.path: r.id for r in ctx.index.active.values()}
    for n, v in enumerate(verdict.violations):
        text = f"{v['rule']}. The version that stands: {v['stands']}. Fix: {v['fix']}"
        file_id = by_path.get(v["file"])
        served = False
        if n < limits.audit_revisions and ctx.call_no < limits.calls_per_tick:
            exists = (world / v["file"]).is_file()
            mine = exists and owner_of(v["file"]) == v["agent"]
            dossier = Dossier([DossierItem(file_id or Path(v["file"]).stem, v["file"], "violation")],
                              [], []) if mine else Dossier()
            revision = [f"{v['file']}: {v['rule']}. The version that stands: {v['stands']}. "
                        f"Fix: {v['fix']}"]
            brief, dossier = _brief_and_dossier(app, cal, ts, ctx, recent, v["agent"], [], [],
                                                revision, dossier)
            try:
                rec = run_agent_call(ctx, v["agent"], brief, [i.path for i in dossier.own], [],
                                     mode="revision")
                served = True
            except CallFailed as e:
                ts.notes.append(f"revision for {v['agent']} failed ({e.reason}); violation carried")
            finally:
                _sync(ts, ctx)
            if served:
                _finish_call(ts, ctx, rec)
        if not served:
            ctx.inbox.add(ts.tick, "continuity", v["agent"], "violation",
                          [file_id] if file_id else [], str(ts.period.end),
                          f"audit-{ts.pass_id}", False, text)
    save_inbox(world, ctx.inbox)
    ts.revivals = [r["id"] for r in verdict.revivals if r["approved"]]
    for q in verdict.inquiries:
        ts.notes.append(f"late inquiry: {q['event']} {q['boundary']}")


def end_tick(app: App, cal: Calendar, ts: TickState, ctx: CallContext) -> PassRecord:
    cfg, repo, limits = app.cfg, app.repo, app.cfg.limits
    world = app.main_world
    end = str(ts.period.end)
    by_path = {r.path: r.id for r in ctx.index.active.values()}
    changed: list[str] = []
    for s in ts.done:
        for p in s["merged"]:
            i = by_path.get(p)
            if i is not None and i not in changed:
                changed.append(i)
    ended = sorted(
        i for i in ts.start_active
        if i in ctx.index.tombstones or (i in ctx.index.active and ctx.index.active[i].status == "ended"))
    ctx.state.date = end
    ctx.state.age_texture(ts.tick, limits)
    save_state(world, ctx.state)
    record = PassRecord(tick=ts.tick, period=ts.period, open_threads=ctx.state.open_threads,
                        digest=ctx.state.last_tick_digest, calls=ts.calls, changed=changed,
                        ended=ended, notes=ts.notes, verdict=ts.verdict, revivals=ts.revivals)
    write_record(world, record)
    write_index(world, ctx.index)
    repo.commit_main(f"[{cfg.world}] T{ts.tick} {end} | end of tick")
    return record


def run_tick(app: App, cal: Calendar, period: Period, mandatory=()) -> PassRecord:
    ts = start_tick(app, cal, period, list(mandatory))
    ctx = make_ctx(app, cal, ts)
    run_agents(app, cal, ts, ctx)
    run_followups(app, cal, ts, ctx)
    apply_verdict(app, cal, ts, ctx, run_audit(app, cal, ts, ctx))
    return end_tick(app, cal, ts, ctx)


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
