"""Branching models (checklist #29, #38–#41). Mostly best in horizontal layout."""

from manim import DOWN, LEFT, UP

from common import VERTICAL, GitScene
from manim_git import Repo


def wild() -> Repo:
    r = Repo()
    r.chain("A", "B", "C")
    r.checkout_b("add_grandma", "B")
    r.chain("D", "E")
    r.checkout_b("feature", "C")
    r.commit("F")
    r.checkout("add_grandma")
    r.merge("feature", id="G")
    r.checkout("main")
    r.commit("H")
    r.merge("add_grandma", id="I")
    r.checkout("add_grandma")
    r.merge("main", id="J")
    r.commit("K")
    r.checkout("main")
    r.commit("L")
    return r


class BranchingStyles(GitScene):
    """#29 – "the wild" vs. linear history."""

    def construct(self):
        self.title("How will our git history look?")
        g = self.make_graph(
            wild(),
            colors="by_branch",
            edge_style="curved",
            scale=0.75 if VERTICAL else 1.0,
            shift=DOWN * 3 + LEFT * 1.5 if VERTICAL else LEFT * 5 + DOWN * 0.3,
        )
        self.wait(1)
        self.play(self.say("Linear: rebase, then fast-forward"))
        lin = Repo()
        lin.chain("A", "B", "C", "D", "E", "F", "G")
        self.remove(g)
        g2 = self.make_graph(lin, colors="by_branch")
        self.add(g2)
        self.wait(0.5)


class StagingBranches(GitScene):
    """#38 – environments as branches: test ≥ acceptance ≥ prod."""

    def construct(self):
        self.title("Staging using branches")
        r = Repo(default_branch="test")
        r.chain("A", "B", "C", "D", "E", "F")
        r.branch("acceptance", "D")
        r.branch("prod", "B")
        r.tag("v0.1.0", "B")
        g = self.make_graph(r)
        self.play(self.say("tests passed on acceptance: promote to prod"))
        self.play(g.branch("prod", "D", force=True))
        self.play(g.branch("acceptance", "F", force=True))
        self.wait(0.5)


class GitFlow(GitScene):
    """#39 – GitFlow with fixed lanes per branch type."""

    def construct(self):
        self.title("GitFlow")
        lanes = {"main": 0, "hotfix/*": 1, "release/*": 2, "develop": 3, "feature/*": 4}
        g = self.make_graph(
            branch_lanes=lanes,
            lane_titles={0: "main", 1: "hotfix", 2: "release", 3: "develop", 4: "feature"},
            colors="by_branch",
            edge_style="curved",
            row_mode="order",
            row_spacing=0.62 if VERTICAL else 0.8,
            lane_spacing=0.95,
            scale=0.85 if VERTICAL else 0.8,
            shift=DOWN * 2.4 + LEFT * 2.5 if VERTICAL else LEFT * 5.2 + UP * 2.0,
        )
        r = g.repo
        r.commit("A")
        r.tag("v0.1")
        g.snap()
        self.play(g.checkout_b("develop"))
        self.play(g.commit("B"))
        self.play(g.checkout_b("feature/1"))
        self.play(g.chain("C", "D"))
        self.play(g.checkout("develop"))
        self.play(g.merge("feature/1", ff=False, id="E"))
        self.play(g.delete_branch("feature/1"))
        self.play(g.checkout_b("release/v1.0"))
        self.play(g.commit("F"))
        self.play(g.checkout("main"))
        self.play(g.merge("release/v1.0", ff=False, id="G"))
        self.play(g.tag("v1.0"))
        self.play(g.checkout("develop"))
        self.play(g.merge("release/v1.0", ff=False, id="H"))
        self.play(g.delete_branch("release/v1.0"))
        self.play(g.checkout_b("hotfix/fix_bug", "main"))
        self.play(g.commit("I"))
        self.play(g.checkout("main"))
        self.play(g.merge("hotfix/fix_bug", ff=False, id="J"))
        self.play(g.tag("v1.0.1"))
        self.play(g.checkout("develop"))
        self.play(g.merge("hotfix/fix_bug", ff=False, id="K"))
        self.play(g.delete_branch("hotfix/fix_bug"))
        self.wait(0.5)


class TrunkBased(GitScene):
    """#40 – short-lived branches merged into main at least daily."""

    def construct(self):
        self.title("Trunk based development")
        g = self.make_graph(
            colors="by_branch",
            edge_style="curved",
            lane_order="alternate",
            branch_lanes={"main": 0},
            scale=0.8 if VERTICAL else 1.0,
            shift=DOWN * 3 if VERTICAL else LEFT * 5.5,
        )
        g.repo.commit("A")
        g.snap()
        for i, (name, n) in enumerate([("t1", 1), ("t2", 2), ("t3", 1)]):
            self.play(g.checkout_b(name))
            for _ in range(n):
                g.repo.commit()
            self.play(g.transition(run_time=0.6))
            self.play(g.checkout("main"))
            if i == 1:
                self.play(g.commit())  # someone else merged in between
            self.play(g.merge(name, ff=False))
            self.play(g.delete_branch(name))
        self.wait(0.5)


class EasyBranching(GitScene):
    """#41 – teaser: lots of branches, static."""

    def construct(self):
        self.title("Easy branching")
        r = wild()
        g = self.make_graph(
            r,
            colors="by_branch",
            edge_style="curved",
            arrows="none",
            scale=0.75 if VERTICAL else 1.0,
            shift=DOWN * 3 + LEFT * 1.5 if VERTICAL else LEFT * 5 + DOWN * 0.3,
        )
        self.add(g)
        self.wait(1)
