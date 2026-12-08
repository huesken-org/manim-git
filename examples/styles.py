"""Styling options: arrows, edges, colouring, marks, themes, strings."""

from manim import DOWN, LEFT, RIGHT, Text, VGroup

from common import VERTICAL, GitScene
from manim_git import DARK_THEME, ORIGINAL_THEME, CommitStyle, GitGraph, Repo


def sample() -> Repo:
    r = Repo()
    r.chain("A", "B", "C")
    r.checkout_b("topic", "B")
    r.chain("D", "E")
    r.checkout("main")
    r.merge("topic", id="M")
    return r


class EdgeStyles(GitScene):
    """Arrow direction (child→parent, parent→child, none) and straight vs. curved edges."""

    def construct(self):
        self.title("Edge styles")
        variants = [
            ("child_to_parent", "straight"),
            ("parent_to_child", "straight"),
            ("none", "curved"),
            ("child_to_parent", "curved"),
        ]
        graphs = VGroup()
        for arrows, edge in variants:
            g = GitGraph(
                sample(),
                orientation="vertical" if VERTICAL else "horizontal",
                arrows=arrows,
                edge_style=edge,
                scale=0.7,
                show_worktree=False,
            )
            cap = Text(f"{arrows}\n{edge}", font_size=18, color=self.theme.text_color)
            cap.next_to(g, DOWN, buff=0.3)
            graphs.add(VGroup(g, cap))
        if VERTICAL:
            graphs.arrange(RIGHT, buff=0.5)
        else:
            graphs.arrange_in_grid(2, 2, buff=(0.6, 0.4))
        graphs.scale_to_fit_width(min(graphs.width, 13)).move_to(DOWN * 0.3)
        self.add(graphs)
        self.wait(0.5)


class ColoringAndMarks(GitScene):
    """Colour by branch, plus marks on top of the colouring."""

    def construct(self):
        self.title("Colour by branch + marks")
        r = Repo()
        r.chain("A", "B", "C")
        r.checkout_b("topic", "B")
        r.chain("D", "E")
        g = self.make_graph(r, colors="by_branch", edge_style="curved")
        self.wait(0.3)
        self.play(g.mark(["D", "E"], "highlight"))
        self.play(g.mark("B", "base"))
        self.play(g.unmark())
        self.play(g.rebase("main"))
        self.play(g.mark(["D'", "E'"], "moved"))
        self.wait(0.5)


class CustomColors(GitScene):
    """A custom colour function and a custom mark."""

    def construct(self):
        self.title("Custom colour function and marks")
        theme = ORIGINAL_THEME.replace(
            marks={"wip": CommitStyle(fill_color="#BDD7EE", stroke_color="#2E75B6", stroke_width=4)}
        )

        def by_author(commit, graph):
            return {"wayne": "#6DAA2D", "nathan": "#EC5F64"}.get(commit.meta.get("who"))

        g = GitGraph(
            orientation="vertical" if VERTICAL else "horizontal",
            theme=theme,
            colors=by_author,
            origin=DOWN * 2.5 if VERTICAL else LEFT * 4,
        )
        for cid, who in zip("ABCDE", ["wayne", "nathan", "nathan", "wayne", "nathan"], strict=True):
            g.repo.commit(cid, who=who)
        g.snap()
        self.add(g)
        self.play(g.mark("E", "wip"))
        self.wait(0.5)


class DarkThemeGerman(GitScene):
    """Dark theme with translated strings and typographic primes."""

    theme = DARK_THEME.replace(
        prime="′",
        strings={"detached": "HEAD (losgelöst)", "staged": "vorgemerkte Änderungen", "unstaged": "Änderungen"},
    )

    def construct(self):
        self.title("Dunkles Theme, eigene Texte")
        g = self.make_graph(sample(), colors="by_branch")
        self.play(g.checkout("B"))
        self.play(g.modify(staged=True, unstaged=True))
        self.play(g.checkout("topic"))
        self.play(g.amend())
        self.wait(0.5)
