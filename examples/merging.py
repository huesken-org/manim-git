"""Merging (checklist #17–#20, #42)."""

from manim import DOWN, LEFT, FadeIn, FadeOut

from common import VERTICAL, GitScene
from manim_git import Repo


def diverged() -> Repo:
    r = Repo()
    r.chain("A", "B")
    r.checkout_b("branch2")
    r.chain("E", "F")
    r.checkout_b("branch1", "B")
    r.chain("C", "D")
    return r


class MergeBaseOursTheirs(GitScene):
    """#17 – base / ours / theirs, then the merge commit."""

    def construct(self):
        self.title("What is a merge?")
        g = self.make_graph(diverged())
        self.play(self.say("git checkout branch1; git merge branch2"))
        self.play(g.mark("B", "base"))
        self.play(g.mark("D", "ours"))
        self.play(g.mark("F", "theirs"))
        labels = [g.annotate(c, t) for c, t in (("B", "base"), ("D", "ours"), ("F", "theirs"))]
        self.play(*[FadeIn(lb) for lb in labels])
        self.play(g.merge("branch2", id="G"))
        self.play(g.unmark(), *[FadeOut(lb) for lb in labels])
        self.wait(0.5)


class FastForward(GitScene):
    """#18 – fast-forward merge just moves the branch."""

    def construct(self):
        self.title("Fast-forward merge")
        r = Repo()
        r.chain("A", "B", "C")
        r.checkout_b("feature")
        r.chain("D", "E")
        r.checkout("main")
        g = self.make_graph(r)
        self.play(self.say("git merge feature"))
        self.play(g.merge("feature"))
        self.wait(0.5)


class SemiLinearMerge(GitScene):
    """#19 – rebase, then merge with --no-ff."""

    def construct(self):
        self.title("Semi-linear merge")
        r = Repo()
        r.chain("A", "B", "C")
        r.checkout_b("add_hunter", "B")
        r.chain("D", "E")
        g = self.make_graph(r, unreachable="hide", branch_lanes={"main": 0})
        self.play(self.say("git rebase main"))
        self.play(g.rebase("main"))
        self.play(self.say("git checkout main; git merge --no-ff add_hunter"))
        self.play(g.checkout("main"))
        self.play(g.merge("add_hunter", ff=False, id="F"))
        self.wait(0.5)


class MergeConflict(GitScene):
    """#20 – a conflicting merge is pending until resolved (or aborted)."""

    def construct(self):
        self.title("Merge conflicts")
        r = Repo()
        r.chain("A", "B")
        r.checkout_b("change_title")
        r.commit("C")
        r.checkout("main")
        r.commit("D", parents=["B"])
        g = self.make_graph(r)
        self.play(self.say("git merge change_title  →  CONFLICT"))
        self.play(g.merge("change_title", id="M", conflict=True))
        self.play(self.say("git merge --abort"))
        self.play(g.merge_abort())
        self.play(self.say("git merge change_title  (fix, add, commit)"))
        self.play(g.merge("change_title", id="M", conflict=True))
        self.play(g.merge_continue())
        self.wait(0.5)


class MergeStrategyOurs(GitScene):
    """#42 – replace main by topic without force-push: merge -s ours."""

    def construct(self):
        self.title("When would you use “ours”?")
        r = Repo()
        r.chain("A", "B", "C", "D")
        r.checkout_b("topic", "B")
        r.chain("E", "H")
        g = self.make_graph(r, shift=DOWN * 2.6 + LEFT if VERTICAL else LEFT * 4.5)
        self.play(g.mark(["C", "D"], "dimmed"))
        self.play(self.say("git checkout topic; git merge -s ours main"))
        self.play(g.merge("main", id="F"))
        self.play(self.say("git checkout main; git merge topic"))
        self.play(g.checkout("main"))
        self.play(g.merge("topic"))
        self.wait(0.5)
