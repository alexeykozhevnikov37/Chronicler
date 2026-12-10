from chronicler.brief import build_brief, render_brief, select_recently_ended
from chronicler.calendar import Calendar, Period, WorldDate
from chronicler.dossier import Dossier, DossierItem
from chronicler.index import build_index
from chronicler.state import State

CAL = Calendar([(f"M{i:02d}", 30) for i in range(1, 13)], [])


def _brief(**kw):
    args = dict(role="factions", mode="tick", cal=CAL, period=Period(WorldDate(100, 1, 1), WorldDate(110, 1, 1)),
                mandatory=[], inbox=[], state=State(date="100-01-01"), world_notes="",
                upstream=[{"id": "evt-T1-env-1", "date": "101-02-03", "importance": 4,
                           "summary": "Floods."}],
                dossier=Dossier([DossierItem("karth", "factions/karth.md", "ongoing")], [], []),
                recently_ended=[])
    args.update(kw)
    return build_brief(**args)


def test_brief_keys_and_period(world):
    b = _brief()
    assert list(b) == ["role", "mode", "period", "mandatory", "inbox", "open_threads", "last_tick_digest",
                       "world_notes", "upstream_events", "dossier", "recently_ended"]
    assert b["period"] == {"from": "100-01-02", "to": "110-01-01"}
    assert b["upstream_events"] == ["evt-T1-env-1 (101-02-03, importance 4) Floods."]
    assert b["dossier"]["own"] == [{"path": "factions/karth.md", "reason": "ongoing"}]


def test_brief_names_the_role(world):
    assert _brief(role="economy")["role"] == "economy"


def test_revision_key_only_when_given(world):
    b = _brief(revision=["factions/karth.md: summary too long"])
    assert b["revision"] == ["factions/karth.md: summary too long"] and "question" not in b
    assert list(_brief(period=None, question="Why?", date="100-01-01"))[-2:] == ["question", "date"]


def test_render_is_stable():
    b = {"mode": "tick", "inbox": []}
    assert render_brief(b) == render_brief(dict(b))
    assert render_brief(b).startswith("Your brief:\n\n```yaml\n")


def test_select_recently_ended(world):
    ix = build_index(world)
    ix.active["velm"].status = "ended"
    got = select_recently_ended(ix, {"velm"}, "factions", set())
    assert [g["id"] for g in got] == ["velm"]
    assert select_recently_ended(ix, {"velm"}, "economy", set()) == []
    assert [g["id"] for g in select_recently_ended(ix, {"velm"}, "economy", {"velm"})] == ["velm"]
