"""Referencing commits (checklist #16, #24)."""

from manim import DOWN, LEFT, UP, FadeIn, FadeOut, LaggedStart

from common import VERTICAL, GitScene
from manim_git import Repo


def history() -> Repo:
    r = Repo()
    r.chain("A", "B", "C")
    r.checkout_b("topic/add_wolf", "B")
    r.chain("D", "E")
    r.checkout("main")
    r.merge("topic/add_wolf", id="F")
    r.commit("G")
    return r


class RelativeRefs(GitScene):
    """#24 – HEAD~n and ^n."""

    def construct(self):
        self.title("Referencing commits in the history")
        g = self.make_graph(history(), shift=DOWN * 2.6 + LEFT * 0.5 if VERTICAL else LEFT * 4.5)
        names = ["HEAD", "HEAD~1", "HEAD~2", "HEAD~3", "HEAD~4"]
        notes = [g.annotate(n, n) for n in names]
        self.play(self.say("git show HEAD~2"))
        self.play(LaggedStart(*[FadeIn(n) for n in notes], lag_ratio=0.4))
        self.play(g.mark("HEAD~2", "selected"))
        self.play(g.unmark(), *[FadeOut(n) for n in notes])
        self.play(self.say("git show HEAD~1^2"))
        parents = [g.annotate("HEAD~1^1", "HEAD~1^1"), g.annotate("HEAD~1^2", "HEAD~1^2")]
        self.play(*[FadeIn(p) for p in parents])
        self.play(g.mark("HEAD~1^2", "selected"))
        self.play(self.say("git show HEAD~1^2~1"))
        self.play(g.unmark(), *[FadeOut(p) for p in parents])
        self.play(g.mark("HEAD~1^2~1", "selected"))
        self.wait(0.5)


class Ranges(GitScene):
    """#24 – r1..r2 and topic ranges."""

    def construct(self):
        self.title("Referencing ranges")
        g = self.make_graph(history(), shift=DOWN * 2.6 + LEFT * 0.5 if VERTICAL else LEFT * 4.5)
        self.play(self.say("git log HEAD~4..HEAD"))
        hull = g.hull(g.resolve_commits("HEAD~4..HEAD"))
        self.play(g.mark("HEAD~4..HEAD", "highlight"), FadeIn(hull))
        self.play(g.unmark(), FadeOut(hull))
        self.play(self.say("git log main..topic/add_wolf  (nothing!)"))
        self.play(self.say("git log C..topic/add_wolf"))
        self.play(g.mark("C..topic/add_wolf", "highlight"))
        self.wait(0.5)


class BlameAnchors(GitScene):
    """#16 – the graph part of blame: commits highlighted with their messages.

    The file text itself is the integration's job; :meth:`GitGraph.callout`
    and :meth:`GitGraph.point` give the anchors.
    """

    def construct(self):
        self.title("git blame chapters/chapter1.adoc")
        g = self.make_graph()
        g.repo.commit("A", message="[story] add chapter1")
        g.repo.commit("B")
        g.repo.commit("C", message="[fix] correct typo")
        g.repo.commit("D")
        g.repo.commit("E", message="[story] mention grandma in ch1")
        g.snap()
        for k, cid in enumerate(("A", "C", "E")):
            # horizontal: alternate below/above so the boxes do not overlap
            direction = None if VERTICAL or k % 2 == 0 else UP
            info = g.callout(cid, g.repo[cid].message, direction, distance=0.6 if VERTICAL else 0.4)
            self.play(g.mark(cid, "selected"), FadeIn(info))
        self.wait(0.5)
