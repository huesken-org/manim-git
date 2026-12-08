"""Remotes: several repositories side by side (checklist #10–#14, #26).

Vertical layout puts the repositories next to each other, horizontal layout
stacks them.
"""

from manim import DOWN, RIGHT, UP

from common import VERTICAL, GitScene
from manim_git import MultiRepo, Repo, clone

ARRANGE = RIGHT if VERTICAL else DOWN


def server_repo(*ids: str) -> Repo:
    r = Repo("origin")
    r.chain(*ids)
    return r


def box_size(n_commits: int = 5) -> dict:
    if VERTICAL:
        return dict(width=4.2, height=0.95 * n_commits + 0.8)
    return dict(width=0.95 * n_commits + 3.2, height=2.3)


BUFF = 1.6 if VERTICAL else 0.8
CENTER = DOWN * 0.35


class LocalVsOrigin(GitScene):
    """#10 – local repository and origin, remote-tracking branches."""

    def construct(self):
        self.title("What are remotes?")
        server = server_repo("A", "B", "C")
        server.checkout_b("feature/x", "B")
        server.commit("D")
        server.checkout("main")
        local = clone(server)
        mr = MultiRepo(self.theme)
        mr.add_repo("local", local, self.theme.strings.local_repo, orientation=self.orientation(), **box_size())
        mr.add_repo("origin", server, self.theme.strings.remote_repo, orientation=self.orientation(), **box_size())
        mr.arrange_repos(ARRANGE, buff=BUFF, center=CENTER)
        mr.connect("local", "origin", "origin")
        self.add(mr)
        self.play(self.say("git commit (local)"))
        self.play(mr["local"].commit("E"))
        self.wait(0.5)

    def orientation(self) -> str:
        return "vertical" if VERTICAL else "horizontal"


class FetchPullPush(GitScene):
    """#12 – fetch, pull and push."""

    def construct(self):
        self.title("fetch, pull, push")
        server = server_repo("A", "B")
        local = clone(server)
        ori = "vertical" if VERTICAL else "horizontal"
        mr = MultiRepo(self.theme)
        mr.add_repo("local", local, "Local PC", orientation=ori, **box_size(5))
        mr.add_repo("origin", server, "Central Server", orientation=ori, **box_size(5))
        mr.arrange_repos(ARRANGE, buff=BUFF, center=CENTER)
        mr.connect("local", "origin", "origin", bidirectional=True)
        self.add(mr)

        self.play(self.say("a colleague pushes C and D"))
        mr["origin"].repo.chain("C", "D")
        self.play(mr["origin"].transition())
        self.play(self.say("git fetch"))
        self.play(mr.fetch("local", "origin"))
        self.play(self.say("git pull (fast-forward)"))
        self.play(mr.pull("local", "origin"))
        self.play(self.say("git commit; git push"))
        self.play(mr["local"].commit("E"))
        self.play(mr.push("local", "origin"))
        self.wait(0.5)


class PushUpstream(GitScene):
    """#13 – push -u creates the remote branch."""

    def construct(self):
        self.title("Create remote branch from local branch")
        server = server_repo("A", "B")
        local = clone(server)
        ori = "vertical" if VERTICAL else "horizontal"
        mr = MultiRepo(self.theme)
        mr.add_repo("local", local, "Local PC", orientation=ori, **box_size())
        mr.add_repo("origin", server, "Central Server", orientation=ori, **box_size())
        mr.arrange_repos(ARRANGE, buff=BUFF, center=CENTER)
        mr.connect("local", "origin", "origin")
        self.add(mr)
        self.play(self.say("git checkout -b branch"))
        self.play(mr["local"].checkout_b("branch"))
        self.play(self.say("git push  →  no upstream branch"))
        self.play(mr.rejected("local", "origin", "no upstream branch"))
        self.play(self.say("git push -u origin branch"))
        self.play(mr.push("local", "origin", set_upstream=True))
        self.play(self.say("git commit; git push"))
        self.play(mr["local"].commit("C"))
        self.play(mr.push("local", "origin"))
        self.wait(0.5)


class RejectedPush(GitScene):
    """#14 – non-fast-forward push is rejected; pull (merge) then push."""

    def construct(self):
        self.title("Problem with pushing")
        server = server_repo("A", "B")
        local = clone(server)
        ori = "vertical" if VERTICAL else "horizontal"
        mr = MultiRepo(self.theme)
        mr.add_repo("local", local, "Local PC", orientation=ori, **box_size(5))
        mr.add_repo("origin", server, "Central Server", orientation=ori, **box_size(5))
        mr.arrange_repos(ARRANGE, buff=BUFF, center=CENTER)
        mr.connect("local", "origin", "origin", bidirectional=True)
        self.add(mr)
        mr["origin"].repo.commit("C")
        self.play(mr["origin"].transition(), mr["local"].commit("D"))
        self.play(self.say("git push  →  rejected (non-fast-forward)"))
        self.play(mr.push("local", "origin"))
        self.play(self.say("git pull  (merge)"))
        self.play(mr.pull("local", "origin", id="M"))
        self.play(self.say("git push"))
        self.play(mr.push("local", "origin"))
        self.wait(0.5)


class ForcePushColleague(GitScene):
    """#26 – amend + force push, and what your colleague gets when pulling."""

    def construct(self):
        if VERTICAL:
            self.title("Force pushing?")
        server = server_repo("A", "B", "C")
        you, colleague = clone(server), clone(server)
        ori = "vertical" if VERTICAL else "horizontal"
        # three repositories: smaller graphs
        size = dict(width=3.7, height=3.9) if VERTICAL else dict(width=6.0, height=1.9)
        kw = dict(orientation=ori, scale=0.75 if VERTICAL else 0.65, show_remote_branches=not VERTICAL, **size)
        mr = MultiRepo(self.theme)
        mr.add_repo("you", you, "you", unreachable="hide", **kw)
        mr.add_repo("origin", server, "origin", **kw)
        mr.add_repo("colleague", colleague, "your colleague", **kw)
        mr.arrange_repos(ARRANGE, buff=1.0 if VERTICAL else 0.5, center=CENTER if VERTICAL else UP * 0.15)
        mr.connect("you", "origin", "force push")
        mr.connect("colleague", "origin", "pull")
        self.add(mr)
        self.play(self.say("you: git commit --amend; git push --force"))
        self.play(mr["you"].amend())
        self.play(mr.push("you", "origin", force=True))
        self.play(self.say("colleague: git pull  →  merge with the old C"))
        self.play(mr.pull("colleague", "origin", id="M"))
        self.play(mr["colleague"].mark(["C", "C'"], "highlight"))
        self.wait(0.5)


class MultipleRemotes(GitScene):
    """#11 – several remotes."""

    def construct(self):
        if VERTICAL:
            self.title("Multiple remotes")
        server = server_repo("A", "B")
        other = Repo("upstream")
        other.chain("F", "G")
        local = clone(server)
        ori = "vertical" if VERTICAL else "horizontal"
        size = dict(width=3.9, height=3.6) if VERTICAL else dict(width=5.2, height=1.9)
        mr = MultiRepo(self.theme)
        kw = dict(orientation=ori, scale=0.8 if VERTICAL else 0.65, **size)
        mr.add_repo("origin", server, "Remote", **kw)
        mr.add_repo("local", local, "Local PC", **kw)
        mr.add_repo("upstream", other, "Remote 2", **kw)
        mr.arrange_repos(ARRANGE, buff=1.0 if VERTICAL else 0.5, center=CENTER if VERTICAL else UP * 0.15)
        mr.connect("local", "origin", "origin")
        mr.connect("local", "upstream", "upstream")
        self.add(mr)
        self.play(self.say("git remote add upstream <url>; git fetch upstream"))
        self.play(mr.fetch("local", "upstream", "upstream"))
        self.wait(0.5)
