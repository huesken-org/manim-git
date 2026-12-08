"""Destructive operations and rewriting history (checklist #25, #27, #28, #30–#37)."""

from manim import DOWN, LEFT, RIGHT, UP, FadeIn, FadeOut

from common import VERTICAL, GitScene
from manim_git import Repo


class ResetUnreachable(GitScene):
    """#25 – reset makes commits unreachable."""

    def construct(self):
        self.title("Destructive operations")
        g = self.make_graph()
        g.repo.chain("A", "B", "C", "D", "E", "F")
        g.snap()
        self.play(self.say("git reset --hard C"))
        self.play(g.reset("C", "hard"))
        note = g.brace(["D", "E", "F"], "not reachable\n(garbage collected)")
        self.play(FadeIn(note))
        self.play(self.say("git commit"))
        self.play(g.commit("G"))
        self.play(FadeOut(note), g.gc())
        self.wait(0.5)


class Amend(GitScene):
    """#25 – commit --amend replaces the last commit."""

    def construct(self):
        self.title("git commit --amend")
        g = self.make_graph()
        g.repo.chain("A", "B")
        g.repo.commit("C", message="add ending")
        g.snap()
        self.play(self.say("git commit --amend -m 'add alternative ending'"))
        self.play(g.amend(message="add alternative ending"))
        self.wait(0.5)


class ResetHardSoft(GitScene):
    """#27 – reset --hard vs. --soft (changes kept as staged)."""

    def construct(self):
        self.title("Moving a branch back")
        g = self.make_graph()
        g.repo.checkout_b("add_ending")
        g.repo.chain("A", "B", "C", "D", "E")
        g.snap()
        self.play(self.say("git reset --hard HEAD~2"))
        self.play(g.reset("HEAD~2", "hard"))
        self.play(self.say("git reset --hard add_ending@{1}  (undo)"))
        self.play(g.reset("add_ending@{1}", "hard"))
        self.play(self.say("git reset --soft C"))
        self.play(g.reset("C", "soft"))
        self.wait(0.5)


class Revert(GitScene):
    """#28 – revert adds an inverse commit; merges need -m."""

    def construct(self):
        self.title("Reverting commits")
        g = self.make_graph()
        g.repo.chain("A", "B", "C", "D", "E")
        g.snap()
        self.play(self.say("git revert C"))
        self.play(g.mark("C", "highlight"))
        self.play(g.revert("C"))
        self.play(g.unmark())
        self.wait(0.5)


class RevertMergeProblem(GitScene):
    """#28 – revert a merge, merge again: only new commits come in."""

    def construct(self):
        self.title("What could go wrong?")
        r = Repo()
        r.chain("A", "B")
        r.checkout_b("new_ending")
        r.chain("C", "D")
        r.checkout("main")
        g = self.make_graph(r, scale=0.8 if VERTICAL else 1.0)
        self.play(self.say("git merge --no-ff new_ending"))
        self.play(g.merge("new_ending", ff=False, id="E"))
        self.play(self.say("git revert -m 1 E"))
        self.play(g.revert("E", mainline=1))
        self.play(self.say("more work on new_ending, merge again"))
        self.play(g.checkout("new_ending"))
        self.play(g.commit("F"))
        self.play(g.checkout("main"))
        self.play(g.merge("new_ending", id="G"))
        self.play(g.mark("F", "new"))
        self.play(self.say("Only F is merged – C and D are still reverted!"))
        self.play(g.mark(["C", "D"], "dimmed"))
        self.wait(0.5)


def rebase_repo() -> Repo:
    r = Repo()
    r.chain("A", "B", "C", "D")
    r.checkout_b("add_grandma", "B")
    r.chain("E", "F")
    return r


class Rebase(GitScene):
    """#30 – rebase copies the commits onto the new base."""

    def construct(self):
        self.title("git rebase main add_grandma")
        g = self.make_graph(rebase_repo())
        self.play(self.say("common ancestor and commits to move"))
        self.play(g.mark("B", "base"))
        self.play(g.mark("main..add_grandma", "highlight"))
        self.play(g.unmark())
        self.play(self.say("git rebase main"))
        for step in g.rebase_steps("main"):
            self.play(step)
        self.play(g.mark(["E'", "F'"], "moved"))
        self.wait(0.5)


class RebaseSkipsApplied(GitScene):
    """#30 – already applied commits are skipped."""

    def construct(self):
        self.title("Already applied commits are skipped")
        r = rebase_repo()
        r.checkout("main")
        r.cherry_pick("E")
        r.checkout("add_grandma")
        g = self.make_graph(r)
        self.play(self.say("git rebase main"))
        for step in g.rebase_steps("main"):
            self.play(step)
            if step.git_step.action == "skip":
                note = g.annotate(step.git_step.old, "skipped", RIGHT if VERTICAL else DOWN)
                self.play(FadeIn(note))
        self.wait(0.5)


class RebaseOnto(GitScene):
    """#31 – rebase --onto new_base remove_branch move_branch."""

    def construct(self):
        self.title("git rebase --onto main add_ending add_hunter")
        r = Repo()
        r.chain("A", "B", "C", "D")
        r.checkout_b("add_ending", "B")
        r.chain("E", "F", "G")
        r.checkout_b("add_hunter")
        r.chain("H", "I")
        g = self.make_graph(r, shift=DOWN * 3.2 + LEFT if VERTICAL else LEFT * 5)
        self.play(g.mark("D", "base"), g.mark("add_ending..add_hunter", "highlight"))
        self.play(g.rebase("add_ending", "add_hunter", onto="main"))
        self.play(g.unmark(), run_time=0.5)
        self.wait(0.5)


class UpstreamRebase(GitScene):
    """#32 – recovering from an upstream rebase (hard case)."""

    def construct(self):
        self.title("Recovering from upstream rebase")
        r = Repo()
        r.chain("A", "B", "C", "D")
        r.checkout_b("add_ending", "B")
        r.chain("E", "F")
        r.checkout_b("add_hunter")
        r.chain("G", "H")
        g = self.make_graph(r, shift=DOWN * 3 + LEFT if VERTICAL else LEFT * 5, scale=0.75 if VERTICAL else 1.0)
        self.play(self.say("someone rebases add_ending onto main"))
        g.repo.checkout("add_ending")
        g.repo.rebase("main")
        g.repo.marker("add_ending@{1}", "F")
        self.play(g.transition())
        self.play(self.say("git rebase --onto add_ending add_ending@{1} add_hunter"))
        self.play(g.rebase("add_ending@{1}", "add_hunter", onto="add_ending"))
        self.play(g.remove_marker("add_ending@{1}"))
        self.wait(0.5)


class SquashAndCherryPick(GitScene):
    """#33 – squash and cherry-pick."""

    def construct(self):
        self.title("Squash and cherry-pick")
        r = Repo()
        r.chain("A", "B", "C", "D", "E", "F")
        g = self.make_graph(r, unreachable="hide")
        self.play(self.say("squash the last 3 commits"))
        self.play(g.mark(["D", "E", "F"], "highlight"))
        self.play(g.squash(3, id="G"))
        self.play(self.say("git checkout -b topic/x B; git cherry-pick C"))
        self.play(g.checkout_b("topic/x", "B"))
        self.play(g.cherry_pick("C"))
        self.wait(0.5)


class InteractiveRebase(GitScene):
    """#34 – interactive rebase: squash and edit (one step per todo line)."""

    def construct(self):
        self.title("git rebase -i C")
        g = self.make_graph(unreachable="hide")
        g.repo.chain("B", "C", "D", "E", "F")
        g.snap()
        todo = [("pick", "D"), ("edit", "E"), ("pick", "F")]
        for step in g.rebase_interactive_steps("C", todo):
            self.play(step)
            if step.git_step.action == "edit":
                self.play(self.say("stopped at E: edit + amend"))
                self.play(g.amend())
                self.play(self.say("git rebase --continue"))
        self.wait(0.3)
        self.play(self.say("git rebase -i B  (squash D' into C)"))
        self.play(
            g.rebase_interactive("B", [("pick", "C"), ("squash", "D"), ("pick", "E'"), ("pick", "F'")], ids={"D": "G"})
        )
        self.wait(0.5)


class RebaseMerges(GitScene):
    """#35 – rebase --rebase-merges: labels, reset and merge in the todo list."""

    def construct(self):
        self.title("git rebase --rebase-merges origin/main")
        r = Repo()
        r.commit("A")
        r.checkout_b("new-character")
        r.chain("B", "C")
        r.checkout("main")
        r.merge("new-character", ff=False, id="D")
        r.checkout_b("change-ending")
        r.commit("E")
        r.checkout("main")
        r.merge("change-ending", ff=False, id="F")
        r.delete_branch("new-character")
        r.delete_branch("change-ending")
        r.checkout_b("upstream", "A")
        r.chain("G", "H")
        r.checkout("main")
        g = self.make_graph(
            r,
            shift=DOWN * 3 + LEFT * 2 if VERTICAL else LEFT * 5 + UP,
            unreachable="hide",
            scale=0.8 if VERTICAL else 1.0,
        )
        # the todo list git generates for this history
        todo = [
            ("label", "onto"),
            ("reset", "onto"),
            ("pick", "B"),
            ("pick", "C"),
            ("label", "new-character"),
            ("reset", "onto"),
            ("merge", "D", "new-character"),
            ("label", "branch-point"),
            ("pick", "E"),
            ("label", "change-ending"),
            ("reset", "branch-point"),
            ("merge", "F", "change-ending"),
        ]
        for step in g.rebase_interactive_steps("upstream", todo, run_time=0.8):
            self.play(step)
        self.play(g.relayout())
        self.wait(0.5)


class MessyToClean(GitScene):
    """#36 – messy topic branch rewritten into clean commits."""

    def construct(self):
        self.title("First commit messy, then clean up")
        r = Repo()
        r.chain("A", "B")
        r.checkout_b("add_ending")
        r.chain("C", "D", "E", "F", "G")
        g = self.make_graph(r, unreachable="hide")
        self.play(self.say("git rebase -i B"))
        todo = [("pick", "C"), ("fixup", "G"), ("pick", "D"), ("pick", "E"), ("fixup", "F")]
        self.play(g.rebase_interactive("B", todo, ids={"G": "C'", "F": "F'"}))
        self.wait(0.5)


class ReflogUndo(GitScene):
    """#37 – undo an amend with the reflog."""

    def construct(self):
        self.title("Undo with reflog")
        g = self.make_graph()
        g.repo.checkout_b("topic/start_story")
        g.repo.chain("A", "B", "C")
        g.snap()
        self.play(self.say("git commit --amend"))
        self.play(g.amend())
        self.play(self.say("git reset --hard topic/start_story@{1}"))
        self.play(g.reset("topic/start_story@{1}", "hard"))
        self.wait(0.5)
