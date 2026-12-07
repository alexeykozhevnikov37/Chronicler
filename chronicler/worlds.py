"""Worlds home: one git repository per world (spec §6, §14)."""
from __future__ import annotations

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from chronicler.config import Settings
from chronicler.gitops import GitError, Repo
from chronicler.textio import load_yaml

GENESIS_MARKER = "genesis-in-progress"
AGENTS_DIR = ".agents"


def world_id(name: str) -> str:
    out, dash = [], False
    for ch in name.lower():
        if ch.isalnum():
            out.append(ch)
            dash = False
        elif not dash:
            out.append("-")
            dash = True
    wid = "".join(out).strip("-")
    if not wid:
        raise ValueError("the world name needs a letter or digit")
    return wid


@dataclass
class WorldEntry:
    id: str
    name: str
    date: str
    changed: str


def _folders(s: Settings) -> list[Path]:
    home = Path(s.worlds_home)
    if not home.is_dir():
        return []
    return sorted(p for p in home.iterdir() if p.is_dir() and p.name != AGENTS_DIR)


def list_worlds(s: Settings) -> list[WorldEntry]:
    entries = []
    for folder in _folders(s):
        if not (folder / ".git").exists():
            continue
        repo = Repo(folder, Path(s.worlds_home) / AGENTS_DIR / folder.name, s.branch, s.remote)
        try:
            live = repo.live_prompts()
            if not live or live[0] != 1:
                continue
            tag = f"P-{live[-1]:04d}"
            rel = f"worlds/{folder.name}"
            world = load_yaml(repo.show(tag, f"{rel}/world.yaml") or "") or {}
            state = load_yaml(repo.show(tag, f"{rel}/state.yaml") or "") or {}
            entries.append(WorldEntry(folder.name, str(world.get("name", folder.name)),
                                      str(state.get("date", "")), repo.tag_date(tag)))
        except GitError:
            continue
    entries.sort(key=lambda w: w.changed, reverse=True)
    return entries


def _writable_rmtree(path: Path) -> None:
    def onerror(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    shutil.rmtree(path, onerror=onerror)


def clean_unfinished(s: Settings) -> list[str]:
    done = []
    for folder in _folders(s):
        if (folder / ".git" / "chronicler" / GENESIS_MARKER).exists():
            _writable_rmtree(folder)
            agent = Path(s.worlds_home) / AGENTS_DIR / folder.name
            if agent.exists():
                _writable_rmtree(agent)
            done.append(folder.name)
    return done
