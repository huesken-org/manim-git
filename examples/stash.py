"""Stash and working tree state (checklist #15)."""

from common import GitScene
from manim_git import Repo


class StashPop(GitScene):
    """#15 – stash saves staged and unstaged changes; pop brings them back as unstaged."""

    def construct(self):
        self.title("What is a stash?")
        g = self.make_graph()
        g.repo.chain("A", "B", "C")
        g.repo.modify(staged=True, unstaged=True)
        g.snap()
        self.play(self.say("git stash"))
        self.play(g.stash())
        self.play(self.say("git stash pop"))
        self.play(g.stash_pop())
        self.wait(0.5)


class StashSwitchBranch(GitScene):
    """#15 – interrupt work, fix something on another branch, continue."""

    def construct(self):
        self.title("Stash: interrupt work and switch branch")
        r = Repo()
        r.chain("A", "B")
        r.checkout_b("fix_start")
        r.commit("C")
        r.checkout_b("add_grandma", "B")
        r.chain("D", "E")
        r.modify(unstaged="file.txt")
        g = self.make_graph(r)
        self.play(self.say("git stash"))
        self.play(g.stash())
        self.play(self.say("git checkout fix_start; git commit"))
        self.play(g.checkout("fix_start"))
        self.play(g.commit("F"))
        self.play(self.say("git checkout add_grandma; git stash pop"))
        self.play(g.checkout("add_grandma"))
        self.play(g.stash_pop())
        self.wait(0.5)


class StashKeepIndex(GitScene):
    """#15 – test exactly what will be committed."""

    def construct(self):
        self.title("Stash: test before commit")
        g = self.make_graph()
        g.repo.chain("A", "B", "C")
        g.repo.modify(staged=True, unstaged=True)
        g.snap()
        self.play(self.say("git stash --keep-index; <run tests>"))
        self.play(g.stash(keep_index=True))
        self.play(self.say("git commit"))
        self.play(g.commit("D"))
        self.play(self.say("git stash pop"))
        self.play(g.stash_pop())
        self.wait(0.5)
