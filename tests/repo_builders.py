"""Builds the genesis repository on either backend, so tests and contract checks share one setup."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from chronicler.gitops import Repo


def build_genesis_repo(repo_cls: type[Repo], world: Path, tmp_path: Path, with_remote: bool = True,
                       main: Path | None = None, agent: Path | None = None) -> Repo:
    """A repo with the world committed as `genesis`, tagged P-0001, pushed, and the agent folder set up."""
    main = main or tmp_path / "main"
    agent = agent or tmp_path / "agent"
    if repo_cls is Repo:
        if with_remote:
            remote = tmp_path / "remote.git"
            subprocess.run(["git", "init", "-q", "--bare", "-b", "master", str(remote)], check=True)
            subprocess.run(["git", "clone", "-q", str(remote), str(main)], check=True)
            subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=main, check=True)
            r = Repo(main, agent)
        else:
            r = Repo.init(main, agent)
    else:
        from tests.fake_repo import FakeRepo
        assert repo_cls is FakeRepo, repo_cls
        r = FakeRepo.init(main, agent, with_remote=with_remote)
    shutil.copytree(world, main, dirs_exist_ok=True)
    r.commit_main("genesis")
    r.tag_prompt(1)
    r.push_prompt(1)
    r.setup_agent_folder()
    return r
