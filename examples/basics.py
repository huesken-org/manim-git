"""Basics: commits, branches, HEAD, tags (checklist #1–#6)."""

from manim import DOWN, LEFT, RIGHT, Write

from common import VERTICAL, GitScene
from manim_git import Repo


class LinearHistory(GitScene):
    """#1 – committing moves the branch and HEAD."""

    def construct(self):
        self.title("Committing to main")
        g = self.make_graph()
        g.repo.chain("A", "B", "C", "D")
        g.snap()
        self.wait(0.3)
        self.play(self.say("git commit"))
        self.play(g.commit("E"))
        self.wait(0.5)


class RefsOverview(GitScene):
    """#2 – branches, tags and HEAD on a branched history."""

    def construct(self):
        self.title("REFs: branches, tags, HEAD")
        r = Repo()
        r.chain("A", "B")
        r.tag("v0.1")
        r.chain("C", "D", "E")
        r.checkout_b("topic/alt_ending", "C")
        r.chain("F", "G")
        r.checkout_b("topic/grandmas_revenge", "B")
        r.chain("H", "I")
        r.checkout("main")
        r.tag("v0.2", "D")
        g = self.make_graph(r, shift=DOWN * 2.6 + LEFT * 1.5 if VERTICAL else LEFT * 4.5 + DOWN * 0.5)
        self.wait(0.5)
        self.play(g.mark(["v0.1", "v0.2"], "base"))
        self.play(g.unmark())


class CreateBranches(GitScene):
    """#3 – git branch / checkout -b / checkout -b <commit>."""

    def construct(self):
        self.title("Creating and switching branches")
        g = self.make_graph()
        g.repo.chain("A", "B", "C", "D", "E")
        g.snap()
        self.play(self.say("git branch new_branch"))
        self.play(g.branch("new_branch"))
        self.play(self.say("git checkout -b new_branch2"))
        self.play(g.checkout_b("new_branch2"))
        self.play(self.say("git checkout -b new_branch3 C"))
        self.play(g.checkout_b("new_branch3", "C"))
        self.play(self.say("git switch main"))
        self.play(g.switch("main"))
        self.wait(0.5)


class DetachedHead(GitScene):
    """#4 – HEAD pointing directly to a commit."""

    def construct(self):
        self.title("Detached HEAD")
        g = self.make_graph()
        g.repo.chain("A", "B", "C", "D")
        g.snap()
        self.play(self.say("git checkout B"))
        self.play(g.checkout("B"))
        self.play(self.say("git commit"))
        self.play(g.commit("X"))
        self.play(self.say("git switch -c rescue"))
        self.play(g.checkout_b("rescue"))
        self.wait(0.5)


class BranchListDelete(GitScene):
    """#5 – merged / not merged branches, deleting them."""

    def construct(self):
        self.title("Merged and not merged branches")
        r = Repo()
        r.chain("A")
        r.checkout_b("merged")
        r.chain("B", "C")
        r.checkout_b("not_merged", "A")
        r.chain("E", "F")
        r.checkout("main")
        r.merge("merged", ff=False, id="D")
        r.commit("G")
        g = self.make_graph(r)
        self.play(self.say("git branch --merged"))
        self.play(g.mark("merged", "highlight"))
        self.play(self.say("git branch --no-merged"))
        g.marks.clear()  # change marks directly, then animate once
        self.play(g.mark("not_merged", "highlight"))
        self.play(g.unmark())
        self.play(self.say("git branch -d merged"))
        self.play(g.delete_branch("merged"))
        self.play(self.say("git branch -D not_merged"))
        self.play(g.delete_branch("not_merged"))
        self.wait(0.5)


class Tags(GitScene):
    """#6 – tags stay with their commit, branches move."""

    def construct(self):
        self.title("Tags stay, branches move")
        g = self.make_graph()
        g.repo.chain("A", "B", "C")
        g.snap()
        self.play(self.say("git tag -a v0.1 -m 'Our first release'"))
        self.play(g.tag("v0.1", message="Our first release"))
        info = g.callout("v0.1", "Author: Nathan\nOur first release :)", RIGHT if not VERTICAL else LEFT)
        self.play(Write(info))
        self.play(self.say("git commit; git commit"))
        self.play(g.chain("D", "E"))
        self.wait(0.5)
