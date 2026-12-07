"""Application configuration. All numeric caps live in Limits."""
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

from chronicler.roles import DOMAIN_ROLES, ROLES


@dataclass(frozen=True)
class Limits:
    tick_years: int = 20
    war_tick_years: int = 5
    dossier_candidates: int = 30
    dossier_own: int = 12
    dossier_reserved_oldest: int = 2
    dossier_foreign_paths: int = 4
    upstream_events: int = 12
    summary_chars: int = 200
    body_words: int = 450
    canon_world: int = 40
    canon_boundaries: int = 15
    canon_decrees: int = 20
    canon_domain: int = 40
    canon_line_chars: int = 200
    tech_entries: int = 20
    notes_max: int = 30
    note_chars: int = 200
    texture_pool: int = 10
    texture_ticks: int = 10
    request_ticks: int = 3
    recently_ended_ticks: int = 5
    revision_files: int = 3
    explore_files: int = 5
    max_turns: int = 50
    recent_change_ticks: int = 3
    max_tokens: int = 16000
    calls_per_tick: int = 16
    report_corrections: int = 1
    lint_revisions: int = 1
    followups_per_tick: int = 3
    audit_revisions: int = 3
    inquiries_per_step: int = 2
    call_retries: int = 1


DEFAULT_MODELS: dict[str, str] = {
    **{r: "claude-haiku-5-5" for r in DOMAIN_ROLES},
    "continuity": "claude-sonnet-5-5",
    "chronicler": "claude-sonnet-5-5",
}

_MODEL_KEYS = frozenset(ROLES) | {"chronicler"}


@dataclass(frozen=True)
class AppConfig:
    repo: Path
    agent: Path
    world: str
    branch: str = "master"
    remote: str = "origin"
    models: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_MODELS))
    effort: dict[str, str] = field(default_factory=dict)
    prompts_dir: Path = Path("prompts")
    limits: Limits = field(default_factory=Limits)

    @property
    def world_rel(self) -> str:
        return f"worlds/{self.world}"


def load_config(path: Path) -> AppConfig:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    app = data.get("app", {})
    lim = data.get("limits", {})
    known = {f.name for f in fields(Limits)}
    for key in lim:
        if key not in known:
            raise ValueError(f"unknown limit: {key}")
    kwargs = {"repo": Path(app["repo"]), "agent": Path(app["agent"]), "world": app["world"]}
    for k in ("branch", "remote"):
        if k in app:
            kwargs[k] = app[k]
    if "prompts_dir" in app:
        kwargs["prompts_dir"] = Path(app["prompts_dir"])
    models = dict(data.get("models", {}))
    effort = dict(data.get("effort", {}))
    for table in (models, effort):
        for key in table:
            if key not in _MODEL_KEYS:
                raise ValueError(f"unknown role: {key}")
    return AppConfig(models={**DEFAULT_MODELS, **models}, effort=effort,
                     limits=Limits(**lim), **kwargs)
