"""Application configuration. All numeric caps live in Limits."""
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path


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


@dataclass(frozen=True)
class AppConfig:
    repo: Path
    agent: Path
    world: str
    branch: str = "master"
    remote: str = "origin"
    models: dict[str, str] = field(default_factory=dict)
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
    return AppConfig(models=dict(data.get("models", {})), limits=Limits(**lim), **kwargs)
