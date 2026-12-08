import pytest

from manim_git.model import GitError, PushRejected, Repo, clone, fetch, pull, push


def linear(*ids):
    r = Repo()
    r.chain(*ids)
    return r


def test_commit_moves_branch_and_head():
    r = linear("A", "B")
    assert r.branches == {"main": "B"}
    assert r.head == "B"
    assert r.commits["B"].parents == ("A",)
    r.commit()
    assert r.head == "C"  # automatic ids


def test_auto_ids_skip_used_ids():
    r = Repo()
    r.commit("A")
    r.commit("C")
    assert r.next_id() == "B"
    r.commit()
    assert r.next_id() == "D"


def test_detached_commit_only_moves_head():
    r = linear("A", "B")
    r.checkout("A")
    assert r.detached
    r.commit("X")
    assert r.branches["main"] == "B"
    assert r.head == "X"


def test_resolve_relative_refs():
    r = linear("A", "B", "C", "D")
    r.checkout_b("topic", "B")
    r.commit("E")
    r.checkout("main")
    r.merge("topic", id="M")
    assert r.resolve("HEAD") == "M"
    assert r.resolve("HEAD~1") == "D"
    assert r.resolve("HEAD~3") == "B"
    assert r.resolve("main^2") == "E"
    assert r.resolve("HEAD^2~1") == "B"
    assert r.resolve("main@{1}") == "D"
    with pytest.raises(GitError):
        r.resolve("nope")


def test_fast_forward_and_no_ff_merge():
    r = linear("A", "B")
    r.checkout_b("topic")
    r.commit("C")
    r.checkout("main")
    assert r.merge("topic") is None
    assert r.branches["main"] == "C"

    r2 = linear("A", "B")
    r2.checkout_b("topic")
    r2.commit("C")
    r2.checkout("main")
    m = r2.merge("topic", ff=False, id="M")
    assert m.parents == ("B", "C")
    with pytest.raises(GitError):
        r2.checkout_b("t2", "A")
        r2.commit("X")
        r2.checkout("main")
        r2.merge("t2", ff="only")


def test_three_way_merge_and_merge_base():
    r = linear("A", "B", "C")
    r.checkout_b("topic", "B")
    r.commit("D")
    r.checkout("main")
    assert r.merge_base("main", "topic") == "B"
    m = r.merge("topic", id="M")
    assert m.parents == ("C", "D")
    assert r.head == "M"


def test_merge_conflict_pending_continue_and_abort():
    r = linear("A", "B")
    r.checkout_b("topic", "A")
    r.commit("C")
    r.checkout("main")
    r.merge("topic", id="M", conflict=True)
    assert r.pending_merge == "M"
    assert r.head == "B"
    assert "M" in r.reachable()
    r.merge_abort()
    assert "M" not in r.commits
    r.merge("topic", id="M2", conflict=True)
    r.merge_continue()
    assert r.head == "M2"


def test_reset_modes_and_unreachable():
    r = linear("A", "B", "C")
    r.reset("A", "hard")
    assert r.head == "A"
    assert r.unreachable() == {"B", "C"}
    assert r.worktree.clean
    r2 = linear("A", "B")
    r2.reset("HEAD~1", "soft")
    assert r2.worktree.staged
    r3 = linear("A", "B")
    r3.reset("HEAD~1")
    assert r3.worktree.unstaged and not r3.worktree.staged


def test_gc_removes_unreachable():
    r = linear("A", "B", "C")
    r.reset("A", "hard")
    assert r.gc() == ["B", "C"]
    assert list(r.commits) == ["A"]


def test_amend():
    r = linear("A", "B", "C")
    new = r.amend()
    assert new.id == "C'"
    assert new.parents == ("B",)
    assert r.head == "C'"
    assert "C" in r.unreachable()


def test_revert_and_merge_revert_needs_mainline():
    r = linear("A", "B", "C")
    rev = r.revert("B")
    assert rev.id == "-B" and rev.parents == ("C",)
    r.checkout_b("t", "A")
    r.commit("D")
    r.checkout("main")
    r.merge("t", id="M")
    with pytest.raises(GitError, match="is a merge"):
        r.revert("M")
    assert r.revert("M", mainline=1).id == "-M"


def test_cherry_pick_keeps_change_id():
    r = linear("A", "B")
    r.checkout_b("topic", "A")
    r.commit("E")
    r.checkout("main")
    c = r.cherry_pick("E")
    assert c.id == "E'"
    assert c.change_id == "E"
    assert c.parents == ("B",)


def test_squash():
    r = linear("B", "C", "D", "E", "F")
    g = r.squash(3, id="G")
    assert g.parents == ("C",)
    assert r.head == "G"
    assert g.meta["squashed"] == ["D", "E", "F"]


def rebase_setup():
    r = linear("A", "B", "C", "D")
    r.checkout_b("add_grandma", "B")
    r.chain("E", "F")
    return r


def test_rebase_copies_commits():
    r = rebase_setup()
    mapping = r.rebase("main")
    assert mapping == {"E": "E'", "F": "F'"}
    assert r.commits["E'"].parents == ("D",)
    assert r.commits["F'"].parents == ("E'",)
    assert r.branches["add_grandma"] == "F'"
    assert r.head_branch == "add_grandma"
    assert r.unreachable() == {"E", "F"}


def test_rebase_with_branch_argument_and_steps():
    r = rebase_setup()
    r.checkout("main")
    steps = list(r.rebase_steps("main", "add_grandma"))
    assert [s.action for s in steps] == ["start", "pick", "pick", "finish"]
    assert r.head_branch == "add_grandma"


def test_rebase_skips_already_applied():
    r = rebase_setup()
    r.checkout("main")
    r.cherry_pick("E")  # E' on main
    mapping = r.rebase("main", "add_grandma")
    assert mapping["E"] is None
    assert r.commits[r.branches["add_grandma"]].parents == ("E'",)


def test_rebase_onto():
    r = linear("A", "B", "C", "D")
    r.checkout_b("add_ending", "B")
    r.chain("E", "F", "G")
    r.checkout_b("add_hunter")
    r.chain("H", "I")
    mapping = r.rebase("add_ending", "add_hunter", onto="main")
    assert mapping == {"H": "H'", "I": "I'"}
    assert r.commits["H'"].parents == ("D",)


def test_rebase_already_up_to_date_reuses_commits():
    r = linear("A", "B")
    r.checkout_b("t")
    r.commit("C")
    mapping = r.rebase("main")
    assert mapping == {"C": "C"}
    assert r.branches["t"] == "C"


def test_interactive_squash_and_edit():
    r = linear("B", "C", "D", "E", "F")
    todo = [("pick", "C"), ("squash", "D"), ("pick", "E"), ("pick", "F")]
    r.rebase_interactive("B", todo, ids={"D": "G"})
    assert r.commits["G"].parents == ("B",)
    assert r.first_parent_chain() == ["F'", "E'", "G", "B"]

    r2 = linear("B", "C", "D", "E", "F")
    steps = r2.rebase_interactive_steps("C", [("pick", "D"), ("edit", "E"), ("pick", "F")])
    actions = []
    for step in steps:
        actions.append(step.action)
        if step.action == "edit":
            assert r2.detached and r2.head == "E"
            r2.amend()  # E'
    assert actions == ["start", "reuse", "edit", "pick", "finish"]
    assert r2.first_parent_chain()[:3] == ["F'", "E'", "D"]


def test_interactive_drop_and_reword():
    r = linear("A", "B", "C", "D")
    r.rebase_interactive("A", [("pick", "B"), ("drop", "C"), ("reword", "D", "new msg")])
    head = r.commits[r.head]
    assert head.parents == ("B",)
    assert head.message == "new msg"


def test_rebase_merges_todo():
    r = linear("A")
    r.checkout_b("new-character")
    r.chain("B", "C")
    r.checkout("main")
    r.merge("new-character", ff=False, id="D")
    r.commit("G", parents=["A"])  # upstream work elsewhere
    r.branch("upstream", "G")
    todo = [
        ("label", "onto"),
        ("reset", "onto"),
        ("pick", "B"),
        ("pick", "C"),
        ("label", "nc"),
        ("reset", "onto"),
        ("merge", "D", "nc"),
    ]
    r.checkout("main")
    r.reset("D", "hard")
    r.rebase_interactive("upstream", todo)
    tip = r.commits[r.head]
    assert tip.id == "D'"
    assert tip.parents[0] == "G"
    assert r.commits[tip.parents[1]].parents == ("B'",)
    assert "onto" not in r.markers


def test_stash_roundtrip():
    r = linear("A")
    r.modify(staged=True, unstaged=True)
    r.stash()
    assert r.worktree.clean
    assert len(r.stashes) == 1
    r.stash_pop()
    assert r.worktree.unstaged and not r.worktree.staged
    assert r.stashes == []
    r.modify(staged=True, unstaged=True)
    r.stash(keep_index=True)
    assert r.worktree.staged and not r.worktree.unstaged


def test_branch_delete_safety():
    r = linear("A")
    r.checkout_b("t")
    r.commit("B")
    r.checkout("main")
    with pytest.raises(GitError):
        r.delete_branch("t", force=False)
    r.delete_branch("t")
    assert "t" not in r.branches


def test_tags_stay():
    r = linear("A", "B")
    r.tag("v0.1", message="first")
    r.commit("C")
    assert r.tags["v0.1"].target == "B"
    assert r.tags["v0.1"].annotated
    assert r.resolve("v0.1") == "B"


def test_range():
    r = linear("A", "B", "C", "D", "E")
    assert r.range("HEAD~3", "HEAD") == ["C", "D", "E"]


# ------------------------------------------------------------------ remotes
def test_clone_fetch_push_pull():
    server = linear("A", "B")
    local = clone(server)
    assert local.branches == {"main": "B"}
    assert local.remote_branches == {"origin/main": "B"}
    assert local.upstream == {"main": "origin/main"}

    local.commit("C")
    new = push(local, server)
    assert new == ["C"]
    assert server.branches["main"] == "C"
    assert local.remote_branches["origin/main"] == "C"

    other = clone(server)
    other.commit("D")
    push(other, server)
    assert fetch(local, server) == ["D"]
    assert local.remote_branches["origin/main"] == "D"
    pull(local, server)
    assert local.branches["main"] == "D"  # fast-forward


def test_push_rejected_and_force():
    server = linear("A", "B")
    local = clone(server)
    other = clone(server)
    other.commit("C")
    push(other, server)
    local.commit("D")
    with pytest.raises(PushRejected):
        push(local, server)
    push(local, server, force=True)
    assert server.branches["main"] == "D"
    assert "C" in server.unreachable()


def test_pull_creates_merge_commit():
    server = linear("A", "B")
    local = clone(server)
    other = clone(server)
    other.commit("C")
    push(other, server)
    local.commit("D")
    m = pull(local, server, id="M")
    assert m.parents == ("D", "C")


def test_push_needs_upstream():
    server = linear("A")
    local = clone(server)
    local.checkout_b("branch")
    local.commit("B")
    with pytest.raises(GitError, match="no upstream"):
        push(local, server)
    push(local, server, set_upstream=True)
    assert server.branches["branch"] == "B"
    assert local.upstream["branch"] == "origin/branch"


def test_checkout_creates_tracking_branch():
    server = linear("A")
    server.checkout_b("branch")
    server.commit("B")
    local = clone(server)
    local.checkout("branch")
    assert local.branches["branch"] == "B"
    assert local.upstream["branch"] == "origin/branch"


def test_checkout_b_on_unborn_head():
    r = Repo()
    r.checkout_b("topic")
    r.chain("A", "B")
    assert r.head_branch == "topic"
    assert r.branches == {"topic": "B"}
