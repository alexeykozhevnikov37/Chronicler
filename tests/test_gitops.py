import subprocess, pytest
from chronicler.gitops import *
from chronicler.textio import write_text

W = "worlds/testia"

def test_call_cycle(repo):
    base = repo.start_call("T1-1-factions")
    assert base == repo.head()
    write_text(repo.agent / W / "factions" / "new.md", "x")
    (repo.agent / W / "factions" / "velm.md").unlink()
    assert repo.commit_call("factions call")
    assert sorted(repo.changed_files("T1-1-factions")) == [f"{W}/factions/new.md", f"{W}/factions/velm.md"]
    assert not (repo.main / W / "factions" / "new.md").exists()      # master untouched until merge
    sha = repo.merge_call("T1-1-factions", "[testia] T1 | Factions: x")
    repo.finish_call("T1-1-factions")
    assert sha == repo.head() and (repo.main / W / "factions" / "new.md").exists()
    assert not (repo.main / W / "factions" / "velm.md").exists() and repo.call_branches() == []

def test_partial_merge_and_moved_master(repo):
    repo.start_call("T1-2-economy")
    write_text(repo.agent / W / "economy" / "a.md", "a"); write_text(repo.agent / W / "economy" / "b.md", "b")
    repo.commit_call("eco")
    repo.merge_call("T1-2-economy", "s", only=[f"{W}/economy/a.md"])
    assert (repo.main / W / "economy" / "a.md").exists() and not (repo.main / W / "economy" / "b.md").exists()
    repo.finish_call("T1-2-economy")
    repo.start_call("T1-3-culture"); write_text(repo.agent / W / "culture" / "c.md", "c"); repo.commit_call("c")
    write_text(repo.main / W / "state.yaml", "date: 101-01-01\n"); repo.commit_main("moved")
    with pytest.raises(GitError):
        repo.merge_call("T1-3-culture", "s")

def test_start_call_cleans_leftovers(repo):
    repo.start_call("T1-1-factions"); write_text(repo.agent / W / "factions" / "junk.md", "x")
    repo.start_call("T1-1-factions")
    assert not (repo.agent / W / "factions" / "junk.md").exists()

def test_lock(repo):
    with repo.lock():
        with pytest.raises(LockError):
            with repo.lock(): pass
    with repo.lock(): pass

def test_guard_abandons_unfinished_work(repo):
    assert repo.guard() == GuardResult(True, None, None)
    repo.start_call("T2-1-factions")
    write_text(repo.main / W / "state.yaml", "date: 105-01-01\n"); repo.commit_main("tick")
    write_text(repo.main / W / "inbox.yaml", "[]\n# dirty\n")
    g = repo.guard()
    assert g.ok and g.abandoned.startswith("abandoned/") and repo.call_branches() == []
    assert repo.head() == repo.head("P-0001")

def test_guard_blocks_on_foreign_commit(repo):
    write_text(repo.main / "note.txt", "hi")
    subprocess.run(["git", "add", "-A"], cwd=repo.main, check=True)
    subprocess.run(["git", "commit", "-m", "by hand"], cwd=repo.main, check=True)
    g = repo.guard()
    assert not g.ok and g.blocked and (repo.main / "note.txt").exists()

def test_prompts_and_rewind(repo):
    assert repo.live_prompts() == [1] and repo.next_prompt() == 2
    with pytest.raises(GitError):
        repo.rewind()                                   # Genesis cannot be rewound
    write_text(repo.main / W / "state.yaml", "date: 110-01-01\n"); repo.commit_main("tick")
    repo.tag_prompt(2); repo.push_prompt(2)
    r = repo.rewind()
    assert (r.number, r.back_to, r.commits) == (2, "P-0001", 1)
    assert repo.live_prompts() == [1] and repo.next_prompt() == 3 and repo.head() == repo.head("P-0001")
    assert repo.guard().ok                              # remote was force-pushed too
