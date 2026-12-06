import pytest
from chronicler.calendar import Calendar, Period, WorldDate
from chronicler.report import ReportError, normalize_role, parse_report, validate_report

CAL = Calendar([(f"M{i:02d}", 30) for i in range(1, 13)], [])
P = Period(WorldDate(100, 1, 1), WorldDate(110, 1, 1))


def ok():
    return {"events": [{"id": "evt-T3-fac-1", "date": "105-03-10", "summary": "The council met.",
                        "caused_by": [], "affects": ["karth-city"], "importance": 3}],
            "log": "nothing odd"}


def validate(d, mode="tick", period=P):
    return validate_report(d, role="factions", tick=3, mode=mode, period=period, cal=CAL,
                           ran_before=["environment", "population", "economy", "culture"],
                           pending_ids={"req-T1-1"})


def test_parse_fenced_and_prose():
    assert parse_report("Done.\n```yaml\nlog: a\n```\n")["log"] == "a"
    assert parse_report("```\nlog: a\n```\ntext\n```yaml\nlog: b\n```")["log"] == "b"
    assert parse_report("log: plain\n")["log"] == "plain"
    with pytest.raises(ReportError):
        parse_report("- a list\n")
    with pytest.raises(ReportError):
        parse_report("events: [\n")


def test_normalize_role():
    assert normalize_role(" Culture & Religion ") == "culture"
    assert normalize_role("culture and religion") == "culture"
    assert normalize_role("Conflicts") == "conflict"
    assert normalize_role("ECONOMY") == "economy"
    assert normalize_role("arcana") == "arcana"
    assert normalize_role("continuity") is None
    assert normalize_role("bogus") is None


def test_valid_report_normalizes():
    d = ok()
    d["inbox_out"] = [{"to": "Population", "kind": "effect", "about": ["karth-city"],
                       "when": "105-04-01", "urgent": False, "text": "Levy raised.",
                       "source": "evt-T3-fac-1"}]
    r, errs = validate(d)
    assert errs == [] and r.inbox_out[0]["to"] == "population" and r.schedule == []
    assert r.log == "nothing odd"


def test_events_default_lists_and_unhashable_values():
    d = ok()
    del d["events"][0]["affects"]
    r, errs = validate(d)
    assert errs == [] and r.events[0]["affects"] == [] and r.events[0]["caused_by"] == []
    d = ok()
    d["inbox_done"] = [{"id": ["req-T1-1"], "result": "done", "note": ""}]
    d["inbox_out"] = [{"to": "economy", "kind": "effect", "about": [], "when": "105-01-01",
                       "urgent": False, "text": "x", "source": {"a": "b"}}]
    r, errs = validate(d)
    assert r is None
    assert any(e.startswith("inbox_done[0].id") for e in errs)
    assert any(e.startswith("inbox_out[0].source") for e in errs)


def test_log_list_joined():
    d = ok()
    d["log"] = ["a", "b"]
    r, errs = validate(d)
    assert errs == [] and r.log == "a\nb"


@pytest.mark.parametrize("mutate,field", [
    (lambda d: d["events"][0].update(id="evt-T2-fac-1"), "events[0].id"),
    (lambda d: d["events"][0].update(date="111-01-01"), "events[0].date"),
    (lambda d: d["events"][0].update(date="105-13-01"), "events[0].date"),
    (lambda d: d["events"][0].update(importance=True), "events[0].importance"),
    (lambda d: d["events"][0].update(importance=6), "events[0].importance"),
    (lambda d: d["events"][0].update(summary=" "), "events[0].summary"),
    (lambda d: d["events"].append(dict(d["events"][0])), "events[1].id"),
    (lambda d: d.update(inbox_done=[{"id": "req-T1-9", "result": "done", "note": ""}]), "inbox_done[0].id"),
    (lambda d: d.update(inbox_done=[{"id": "req-T1-1", "result": "rejected", "note": ""}]), "inbox_done[0].note"),
    (lambda d: d.update(inbox_done=[{"id": "req-T1-1", "result": "maybe", "note": "x"}]), "inbox_done[0].result"),
    (lambda d: d.update(inbox_out=[{"to": "conflict", "kind": "effect", "about": [], "when": "105-01-01", "urgent": False, "text": "x"}]), "inbox_out[0].to"),
    (lambda d: d.update(inbox_out=[{"to": "arcana", "kind": "effect", "about": [], "when": "105-01-01", "urgent": False, "text": "x"}]), "inbox_out[0].to"),
    (lambda d: d.update(inbox_out=[{"to": "economy", "kind": "effect", "about": [], "when": "105-01-01", "urgent": False, "text": "x", "source": "evt-T3-fac-9"}]), "inbox_out[0].source"),
    (lambda d: d.update(schedule=[{"date": "109-01-01", "about": [], "what": "x"}]), "schedule[0].date"),
    (lambda d: d.update(shared_proposals=[{"target": "law", "text": "x", "reason": "y"}]), "shared_proposals[0].target"),
    (lambda d: d.update(inquiries=[{"question": "", "boundary": "b"}]), "inquiries[0].question"),
    (lambda d: d.update(bogus=1), "bogus"),
])
def test_invalid_fields_named(mutate, field):
    d = ok()
    mutate(d)
    r, errs = validate(d)
    assert r is None and any(e.startswith(field) for e in errs)


def test_later_schedule_and_proposals_pass():
    d = ok()
    d["schedule"] = [{"date": "112-01-01", "about": ["x"], "what": "Harvest"}]
    d["shared_proposals"] = [{"target": "canon", "text": "t", "reason": "r"}]
    d["inquiries"] = [{"question": "q?", "boundary": "b"}]
    r, errs = validate(d)
    assert errs == [] and len(r.schedule) == 1 and len(r.inquiries) == 1


def test_explore_forbids_events():
    r, errs = validate(ok(), mode="explore", period=None)
    assert r is None and errs[0].startswith("events")
