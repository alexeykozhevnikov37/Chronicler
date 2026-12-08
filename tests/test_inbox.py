import pytest
from chronicler.inbox import *
from chronicler.config import Limits

def add(ib, tick, frm, to, urgent=False):
    return ib.add(tick, frm, to, "effect", ["karth"], "101-01-01", "evt-T1-con-1", urgent, "do it")

def test_ids_routing_answers(world):
    ib = load_inbox(world)
    a = add(ib, 1, "conflict", "factions"); b = add(ib, 1, "conflict", "population")
    assert (a.id, b.id) == ("req-T1-1", "req-T1-2")
    with pytest.raises(ValueError):
        add(ib, 1, "population", "factions")       # later agent
    with pytest.raises(ValueError):
        add(ib, 1, "conflict", "continuity")
    ib.add(1, "schedule", "environment", "due", [], "101-01-01", "sched", False, "comet")
    assert [i.id for i in ib.pending_for("factions")] == ["req-T1-1"]
    ib.answer("req-T1-1", "done", "applied"); save_inbox(world, ib)
    assert [i.id for i in load_inbox(world).items] == ["req-T1-2", "req-T1-3"]

def test_followup_and_overdue(world):
    ib = load_inbox(world)
    u1 = add(ib, 4, "conflict", "factions", True); u2 = add(ib, 4, "conflict", "factions", True)
    u3 = add(ib, 4, "conflict", "economy", True); add(ib, 4, "conflict", "population", False)
    picked = ib.urgent_for_followup(["factions", "economy", "population"], {u1.id: 2, u2.id: 5, u3.id: 3})
    assert [p.id for p in picked] == [u2.id, u3.id]
    assert ib.overdue(tick=6, limits=Limits()) == [] and len(ib.overdue(tick=7, limits=Limits())) == 4

def test_extras(world):
    ib = load_inbox(world)
    add(ib, 2, "conflict", "factions"); x = add(ib, 2, "conflict", "factions")
    ib.answer(x.id, "rejected", "no"); save_inbox(world, ib)
    ib = load_inbox(world)
    assert add(ib, 2, "conflict", "economy").id == "req-T2-2"   # never collides
    assert ib.items[0].from_ == "conflict" and ib.items[0].created_tick == 2
    with pytest.raises(ValueError):
        ib.add(1, "conflict", "factions", "bogus", [], "1-01-01", "s", False, "t")
    with pytest.raises(ValueError):
        ib.answer("req-T2-1", "maybe", "")
    with pytest.raises(KeyError):
        ib.answer("nope", "done", "")


def test_role_of_event():
    from chronicler.roles import role_of_event
    assert role_of_event("evt-T37-eco-2") == "economy" and role_of_event("evt-P4-con-1") == "conflict"
    assert role_of_event("x-1") is None and role_of_event("evt-T1-zzz-1") is None


def test_violation_kind():
    ib = Inbox()
    it = ib.add(2, "continuity", "economy", "violation", ["karth"], "110-01-01", "audit-T2", False, "Fix it.")
    assert it.kind == "violation" and ib.pending_for("economy") == [it]
    with pytest.raises(ValueError):
        ib.add(2, "factions", "economy", "violation", [], "110-01-01", "x", False, "t")
    with pytest.raises(ValueError):
        ib.add(2, "continuity", "continuity", "violation", [], "110-01-01", "x", False, "t")


def test_load_inbox_missing_file_is_empty(tmp_path):
    assert load_inbox(tmp_path).items == []
