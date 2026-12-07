"""Pins on the shipped prompts in prompts/: stand-alone text, schema-true examples, caps equal to Limits."""
import json
import re
from pathlib import Path

import jsonschema
import pytest

from chronicler.config import Limits
from chronicler.report import REPORT_SCHEMA
from chronicler.roles import DOMAIN_ROLES
from chronicler.verdict import VERDICT_SCHEMA

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
MODE_PROMPTS = ["Domain-explore-prompt.md", "Continuity-preflight-prompt.md"]
CODES = {"environment": "env", "arcana": "arc", "population": "pop", "economy": "eco",
         "culture": "cul", "factions": "fac", "conflict": "con"}
DOMAIN_FILES = {r: f"{r.capitalize()}-system-prompt.md" for r in CODES}
DOMAIN_PARAMS = [pytest.param(r, id=r) for r in CODES]


def read(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def report_example(text: str) -> dict:
    """Parse the first fenced json block of a prompt."""
    m = re.search(r"```json\n(.*?)\n```", text, re.S)
    assert m, "no json block"
    return json.loads(m.group(1))


# --- mode prompts -------------------------------------------------------------

@pytest.mark.parametrize("name", MODE_PROMPTS)
def test_mode_prompt_exists_and_stands_alone(name):
    text = read(name)
    assert text.startswith("# ")
    assert "## Role" in text and "## Report format" in text
    assert "{world_stub}" not in text
    assert not re.search(r"\bskills?\b", text, re.I)


def test_explore_prompt_example_matches_schema():
    jsonschema.validate(report_example(read("Domain-explore-prompt.md")), REPORT_SCHEMA)


def test_preflight_prompt_example_matches_schema():
    jsonschema.validate(report_example(read("Continuity-preflight-prompt.md")), VERDICT_SCHEMA)


def test_explore_prompt_cap_matches_limits():
    caps = re.findall(r"at most (\d+) files", read("Domain-explore-prompt.md"))
    assert caps and {int(c) for c in caps} == {Limits().explore_files}


def test_preflight_prompt_lists_all_four_statuses():
    text = read("Continuity-preflight-prompt.md")
    for status in ("accepted", "declined", "unclear", "needs_confirmation"):
        assert f"`{status}`" in text


# --- domain prompts -----------------------------------------------------------

@pytest.mark.parametrize("role", DOMAIN_PARAMS)
def test_domain_prompt_has_no_stale_text(role):
    text = read(DOMAIN_FILES[role])
    assert "{world_stub}" not in text
    assert "chronicle-domain" not in text
    assert "`needs`" not in text
    assert not re.search(r"\b(git|commit|commits|committed)\b", text, re.I)


@pytest.mark.parametrize("role", DOMAIN_PARAMS)
def test_domain_report_example_matches_schema(role):
    jsonschema.validate(report_example(read(DOMAIN_FILES[role])), REPORT_SCHEMA)


@pytest.mark.parametrize("role", DOMAIN_PARAMS)
def test_domain_report_example_uses_the_role_code(role):
    ex = report_example(read(DOMAIN_FILES[role]))
    assert ex["events"], "the example shows one event"
    for ev in ex["events"]:
        assert f"-{CODES[role]}-" in ev["id"]
    for out in ex["inbox_out"]:
        assert out["to"] in DOMAIN_ROLES


@pytest.mark.parametrize("role", DOMAIN_PARAMS)
def test_domain_prompt_caps_match_limits(role):
    text, lim = read(DOMAIN_FILES[role]), Limits()
    for pat, want in ((r"(\d+) words", lim.body_words), (r"(\d+) characters", lim.summary_chars),
                      (r"about (\d+) entries", lim.tech_entries)):
        for n in re.findall(pat, text):
            assert int(n) == want, (pat, n)
    for n in re.findall(r"at most (\d+) files", text):
        assert int(n) in (lim.revision_files, lim.explore_files)
    assert re.search(r"(\d+) words", text), "the body cap is stated"


@pytest.mark.parametrize("role", DOMAIN_PARAMS)
def test_domain_prompt_dates_are_full(role):
    text = read(DOMAIN_FILES[role])
    assert not re.search(r"(?<![\d-])\d{1,2}-\d\d(?![\d-])", text)
    for d in re.findall(r"(?<![\d-])\d+-\d\d-\d\d(?![\d-])", text):
        y, m, day = d.split("-")
        assert len(m) == 2 and len(day) == 2 and 1 <= int(m) <= 99 and 1 <= int(day) <= 99


@pytest.mark.parametrize("role", DOMAIN_PARAMS)
def test_domain_prompt_names_every_tool(role):
    text = read(DOMAIN_FILES[role])
    for tool in ("read_necessary_files", "read_file", "write_file"):
        assert f"`{tool}`" in text
    para = next(p for p in text.split("\n\n") if "`read_necessary_files`" in p)
    assert "`read_file`" in para and "`write_file`" in para
    assert re.search(r"(app|Chronicler) calls `read_necessary_files` for you at the start", para)


@pytest.mark.parametrize("role", DOMAIN_PARAMS)
def test_domain_prompt_has_no_skill_or_mode_branch(role):
    text = read(DOMAIN_FILES[role])
    assert not re.search(r"\bskills?\b", text, re.I)
    assert not re.search(r"`mode`|explore", text, re.I)


# --- Continuity prompt --------------------------------------------------------

CONTINUITY = "Continuity-system-prompt.md"


def test_continuity_prompt_has_no_stale_text():
    text = read(CONTINUITY)
    assert "{world_stub}" not in text
    assert "chronicle-domain" not in text
    assert "`needs`" not in text
    assert not re.search(r"\b(git|commit|commits|committed)\b", text, re.I)
    assert "two tools" not in text


def test_continuity_example_matches_verdict_schema():
    jsonschema.validate(report_example(read(CONTINUITY)), VERDICT_SCHEMA)


def test_continuity_prompt_has_no_preflight_branch_or_skill():
    text = read(CONTINUITY)
    assert not re.search(r"\bskills?\b", text, re.I)
    assert report_example(text)["preflight"]["status"] == "none"
    assert "needs_confirmation" not in text and "`unclear`" not in text


def test_continuity_prompt_covers_genesis_audit():
    text = read(CONTINUITY)
    assert "genesis" in text.lower()
    assert "`genesis: true`" in text


def test_continuity_caps_match_limits():
    text, lim = read(CONTINUITY), Limits()
    assert f"{lim.canon_world} world-level lines" in text
    assert f"{lim.canon_domain} lines" in text
    assert f"{lim.canon_boundaries} open boundaries" in text
    assert f"{lim.canon_decrees} standing decrees" in text
    assert f"{lim.canon_line_chars} characters" in text
    assert f"about {lim.tech_entries} entries" in text
    for pat, want in ((r"(\d+) world-level lines", lim.canon_world), (r"(\d+) open boundaries", lim.canon_boundaries),
                      (r"(\d+) standing decrees", lim.canon_decrees), (r"(\d+) lines", lim.canon_domain),
                      (r"(\d+) characters", lim.canon_line_chars), (r"about (\d+) entries", lim.tech_entries)):
        for n in re.findall(pat, text):
            assert int(n) == want, (pat, n)
