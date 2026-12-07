import pytest


def test_limits_defaults():
    from chronicler.config import Limits
    l = Limits()
    assert (l.tick_years, l.war_tick_years, l.dossier_own, l.max_turns) == (20, 5, 12, 50)


def test_settings_defaults_and_file(tmp_path, monkeypatch):
    from pathlib import Path
    from chronicler.config import load_settings, world_config
    monkeypatch.setenv("CHRONICLER_CONFIG", str(tmp_path / "none.toml"))
    s = load_settings()
    assert s.worlds_home == Path.home() / "Chronicler" / "worlds" and s.remote == "origin"
    p = tmp_path / "c.toml"
    p.write_text('[app]\nworlds_home="W"\n[limits]\nongoing_shown=5\n', encoding="utf-8")
    s = load_settings(p)
    c = world_config(s, "valdoria")
    assert (c.repo, c.agent, c.world) == (Path("W/valdoria"), Path("W/.agents/valdoria"), "valdoria")
    assert c.limits.ongoing_shown == 5 and c.world_rel == "worlds/valdoria"
    p.write_text('[limits]\nnope=1\n', encoding="utf-8")
    with pytest.raises(ValueError):
        load_settings(p)


def test_settings_env_path_models_and_prompts(tmp_path, monkeypatch):
    from chronicler.config import PROMPTS_DIR, load_settings
    p = tmp_path / "e.toml"
    p.write_text('[app]\nbranch="main"\nprompts_dir="p"\n[models]\neconomy="claude-sonnet-5-5"\n'
                 '[effort]\neconomy="low"\n', encoding="utf-8")
    monkeypatch.setenv("CHRONICLER_CONFIG", str(p))
    s = load_settings()
    assert s.branch == "main" and s.prompts_dir.name == "p" and s.effort == {"economy": "low"}
    assert s.models["economy"] == "claude-sonnet-5-5" and s.models["factions"] == "claude-haiku-5-5"
    assert PROMPTS_DIR.name == "prompts"
    p.write_text('[models]\nbard="x"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="bard"):
        load_settings()


def test_plan4_limits():
    from chronicler.config import Limits
    l = Limits()
    assert (l.genesis_questions, l.genesis_corrections, l.choice_options, l.option_chars,
            l.brief_sentences, l.explore_questions, l.confirm_preflights, l.ongoing_shown,
            l.load_rows) == (3, 1, 3, 200, 3, 1, 1, 7, 5)


def test_roles_tables():
    from chronicler import roles
    assert roles.ROLES[0] == "environment" and roles.ROLES[-1] == "continuity"
    assert roles.FOLDER["conflict"] == "conflicts" and roles.TECH_FILE["environment"] is None
    assert roles.TECH_READ["arcana"] == ("general", "arcana")
    assert roles.owner_of("conflicts/border-feud.md") == "conflict"
    assert roles.owner_of("canon/general.md") is None


def test_textio_yaml_keeps_dates_as_strings():
    from chronicler.textio import dump_yaml, load_yaml
    assert load_yaml("d: 1000-01-01\n") == {"d": "1000-01-01"}
    assert load_yaml(dump_yaml({"b": 1, "a": "é"})) == {"b": 1, "a": "é"}


def test_world_fixture(world):
    assert (world / "factions" / "karth.md").exists()


def test_new_limits():
    from chronicler.config import Limits
    l = Limits()
    assert (l.max_tokens, l.calls_per_tick, l.report_corrections, l.lint_revisions) == (16000, 16, 1, 1)


def test_default_models(tmp_path):
    from chronicler.config import AppConfig
    m = AppConfig(repo=tmp_path, agent=tmp_path, world="t").models
    assert m["economy"] == m["conflict"] == "claude-haiku-5-5"
    assert m["continuity"] == m["chronicler"] == "claude-sonnet-5-5"


def test_plan3_limits():
    from chronicler.config import Limits
    l = Limits()
    assert (l.followups_per_tick, l.audit_revisions, l.inquiries_per_step, l.call_retries) == (3, 3, 2, 1)
