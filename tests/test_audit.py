from chronicler.calendar import Span
from chronicler.entity import dump_entity, load_entity
from chronicler.index import archive_sweep, build_index, write_index
from chronicler.inbox import load_inbox
from chronicler.roles import DOMAIN_ROLES
from chronicler.textio import write_text
from chronicler.tick import run_step
from tests.fakes import (FakeClient, brief_of, continuity_with, quiet_all, quiet_with,
                         revision_refuses, role_of, scripted_agent)
from tests.test_tick import _publish, app  # noqa: F401


def archive_entity(app, id_):
    world = app.main_world
    path = next(r.path for r in build_index(world).active.values() if r.id == id_)
    e = load_entity(world / path, path)
    e.status, e.fate, e.ongoing = "ended", "fell", []
    write_text(world / path, dump_entity(e))
    archive_sweep(world, build_index(world))
    write_index(world, build_index(world))
    _publish(app)


def test_audit_last_with_packet(app):
    app.client = FakeClient(scripted_agent(quiet_all()))
    rec = run_step(app, Span(years=10)).ticks[0]
    assert rec.calls[-1].role == "continuity" and rec.verdict["result"] == "pass"
    b = brief_of([c for c in app.client.calls if role_of(c) == "continuity"][0])
    assert b["mode"] == "audit" and [c["role"] for c in b["calls"]] == list(DOMAIN_ROLES)
    assert "findings" in b and "world_notes" in b


def test_violations_revised_and_carried(app):
    v = lambda a, f: {"agent": a, "file": f, "rule": "c-1", "stands": "Grain.", "fix": "Say grain."}
    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity_with(audit={"violations": [
        v("factions", "factions/karth.md"), v("economy", "canon/general.md"),
        v("population", "factions/velm.md"), v("conflict", "conflicts/border-feud.md")]})}))
    rec = run_step(app, Span(years=10)).ticks[0]
    rev = [c for c in rec.calls if c.mode == "revision"]
    assert [c.role for c in rev] == ["factions", "economy", "population"]
    assert rev[0].brief["dossier"]["own"] == [{"path": "factions/karth.md", "reason": "violation"}]
    assert rev[1].brief["dossier"]["own"] == [] and rev[2].brief["dossier"]["own"] == []
    items = [i for i in load_inbox(app.main_world).items if i.kind == "violation"]
    assert [(i.to, i.about) for i in items] == [("conflict", ["border-feud"])]


def test_failed_revision_is_carried(app):
    app.client = FakeClient(scripted_agent({**quiet_all(),
        "continuity": continuity_with(audit={"violations": [{"agent": "economy", "file": "economy/x.md",
                                                             "rule": "r", "stands": "s", "fix": "f"}]}),
        "economy": revision_refuses(quiet_with())}))
    run_step(app, Span(years=10))
    assert [i.to for i in load_inbox(app.main_world).items if i.kind == "violation"] == ["economy"]


def test_revival_restored_next_tick(app):
    archive_entity(app, "velm")
    revive = continuity_with(audit={"revivals": [{"id": "velm", "approved": True, "reason": "returns"}]})
    passes = continuity_with()

    def continuity(files, kwargs):   # velm is a tombstone only in the first step
        return (passes if (app.main_world / "factions/velm.md").exists() else revive)(files, kwargs)

    app.client = FakeClient(scripted_agent({**quiet_all(), "continuity": continuity}))
    r = run_step(app, Span(years=10))
    assert r.ticks[0].revivals == ["velm"] and not (app.main_world / "factions/velm.md").exists()
    run_step(app, Span(years=10))
    assert (app.main_world / "factions/velm.md").exists()
