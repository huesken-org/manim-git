"""Several repositories side by side (local / origin / colleague) and transfers between them."""

from __future__ import annotations

from typing import Any

import numpy as np
from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Animation,
    AnimationGroup,
    FadeIn,
    FadeOut,
    Indicate,
    RoundedRectangle,
    Succession,
    VGroup,
    Wait,
)

from . import model
from .graph import GitGraph
from .mobjects import Connector, make_text
from .model import Repo
from .theme import ORIGINAL_THEME, Theme

__all__ = ["Connection", "MultiRepo", "RepoBox"]


class RepoBox(VGroup):
    """A titled container around a :class:`GitGraph`.

    The graph is moved so that its first commit slot sits at the *start* of the
    box (bottom for vertical graphs, left for horizontal ones), leaving room to
    grow.

    Args:
        graph: The graph to contain.
        title: Title shown above the box (``None`` = no title).
        width, height: Box size; defaults are derived from the graph's current size.
    """

    def __init__(
        self,
        graph: GitGraph,
        title: str | None = None,
        *,
        width: float | None = None,
        height: float | None = None,
        theme: Theme | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.graph = graph
        th = theme or graph.theme
        self.theme = th
        style = th.container
        pad = style.padding
        content = VGroup(graph.edges_layer, graph.nodes_layer, graph.labels_layer)
        has_content = len(graph.nodes_layer) > 0
        cw = content.width if has_content else 1.0
        ch = content.height if has_content else 1.0
        w = width if width is not None else max(cw + 2 * pad, 2.0)
        h = height if height is not None else max(ch + 2 * pad, 2.0)
        box = RoundedRectangle(width=w, height=h, corner_radius=style.corner_radius)
        box.set_fill(style.fill_color, opacity=style.fill_opacity)
        box.set_stroke(style.stroke_color, width=style.stroke_width)
        box.move_to(graph.origin)
        r = th.commit_radius * graph.scale_factor
        # first commit at the start of the time axis; lane 0 off-centre so that
        # labels (right / above) and side lanes (right / below) have room
        if graph.orientation == "vertical":
            x = box.get_left()[0] + pad + r + 0.15 * w
            start = np.array([x, box.get_bottom()[1] + pad + r, 0.0])
        else:
            # leave room for one row of ref labels above lane 0
            y = box.get_top()[1] - pad - r - 0.6 * graph.scale_factor
            start = np.array([box.get_left()[0] + pad + r, y, 0.0])
        graph.move_origin_to(start)
        self.box = box
        self.add(box)
        if title:
            self.title = make_text(title, th.font, style.font_size, style.text_color)
            self.title.next_to(box, UP, buff=0.12, aligned_edge=LEFT)
            self.title.shift(RIGHT * style.corner_radius)
            self.add(self.title)
        else:
            self.title = None
        self.add(graph)


class Connection(VGroup):
    """An arrow between two repository boxes with an optional label."""

    def __init__(
        self, start_box: RepoBox, end_box: RepoBox, label: str | None, theme: Theme, *, bidirectional: bool = False
    ) -> None:
        super().__init__()
        a, b = start_box.box, end_box.box
        direction = b.get_center() - a.get_center()
        n = np.linalg.norm(direction)
        direction = direction / n if n > 1e-9 else RIGHT
        start = _ray_exit(a, direction)
        end = _ray_exit(b, -direction)
        if abs(direction[1]) > abs(direction[0]):
            # stacked boxes: keep the arrow away from the (left aligned) titles
            side = RIGHT * 0.3 * min(a.width, b.width)
            start, end = start + side, end + side
        gap = 0.1
        start, end = start + direction * gap, end - direction * gap
        self.arrow = Connector(start, end, theme.connection_color, width=4, tip_length=0.25)
        self.add(self.arrow)
        if bidirectional:
            self.back_tip = Connector(end, start, theme.connection_color, width=4, tip_length=0.25)
            self.add(self.back_tip)
        if label:
            self.label = make_text(label, theme.mono_font, 20, theme.connection_color)
            perp = np.array([-direction[1], direction[0], 0.0])
            if perp[1] < 0 or (abs(perp[1]) < 1e-9 and perp[0] < 0):
                perp = -perp
            self.label.next_to((start + end) / 2, perp, buff=0.12)
            self.add(self.label)
        else:
            self.label = None


def _ray_exit(rect, direction: np.ndarray) -> np.ndarray:
    """Point where a ray from the centre of an axis-aligned box leaves the box."""
    c = rect.get_center()
    hw, hh = rect.width / 2, rect.height / 2
    tx = hw / abs(direction[0]) if abs(direction[0]) > 1e-9 else np.inf
    ty = hh / abs(direction[1]) if abs(direction[1]) > 1e-9 else np.inf
    return c + direction * min(tx, ty)


class MultiRepo(VGroup):
    """A group of repositories with fetch / pull / push animations between them.

    Example::

        server = Repo("origin"); server.chain("A", "B")
        mr = MultiRepo()
        mr.add_repo("origin", server, title="Central Server")
        mr.add_repo("local", model.clone(server), title="Local PC")
        mr.arrange_repos(RIGHT, buff=1.5)
        mr.connect("local", "origin", "origin")
        self.add(mr)
        self.play(mr["local"].commit("C"))
        self.play(mr.push("local", "origin"))
    """

    def __init__(self, theme: Theme = ORIGINAL_THEME, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.theme = theme
        self.boxes: dict[str, RepoBox] = {}
        self.connections: dict[tuple[str, str], Connection] = {}

    # ------------------------------------------------------------- building
    def add_repo(
        self,
        name: str,
        repo: Repo | GitGraph,
        title: str | None = None,
        *,
        width: float | None = None,
        height: float | None = None,
        **graph_kwargs: Any,
    ) -> RepoBox:
        """Add a repository (a :class:`Repo` gets wrapped into a :class:`GitGraph`)."""
        graph = repo if isinstance(repo, GitGraph) else GitGraph(repo, theme=self.theme, **graph_kwargs)
        box = RepoBox(graph, title, width=width, height=height, theme=self.theme)
        self.boxes[name] = box
        self.add(box)
        return box

    def __getitem__(self, name):
        if isinstance(name, str):
            return self.boxes[name].graph
        return super().__getitem__(name)

    def graph(self, name: str) -> GitGraph:
        return self.boxes[name].graph

    def arrange_repos(
        self,
        direction: np.ndarray = RIGHT,
        buff: float = 1.5,
        order: list[str] | None = None,
        center: np.ndarray | None = None,
    ) -> MultiRepo:
        """Place the repository boxes in a row (``RIGHT``) or column (``DOWN``), measured by the boxes only."""
        names = order or list(self.boxes)
        d = np.array(direction, dtype=float)
        d = d / np.linalg.norm(d)
        cursor = np.zeros(3)
        centers = []
        for i, n in enumerate(names):
            box = self.boxes[n].box
            ext = abs(d[0]) * box.width + abs(d[1]) * box.height
            if i:
                cursor = cursor + d * (ext / 2)
            centers.append(cursor.copy())
            cursor = cursor + d * (ext / 2 + buff)
        mid = (centers[0] + centers[-1]) / 2
        target_center = np.zeros(3) if center is None else np.array(center, dtype=float)
        for n, c in zip(names, centers, strict=True):
            rb = self.boxes[n]
            rb.shift(c - mid + target_center - rb.box.get_center())
        return self

    def connect(self, a: str, b: str, label: str | None = None, *, bidirectional: bool = False) -> Connection:
        """Draw an arrow from repo ``a`` to repo ``b`` (call after arranging)."""
        conn = Connection(self.boxes[a], self.boxes[b], label, self.theme, bidirectional=bidirectional)
        self.connections[(a, b)] = conn
        self.add(conn)
        return conn

    def connection(self, a: str, b: str) -> Connection | None:
        return self.connections.get((a, b)) or self.connections.get((b, a))

    # ---------------------------------------------------------- animations
    def _group(self, *anims: Animation, sequential: bool = True) -> Animation:
        anims = tuple(a for a in anims if a is not None)
        if not anims:
            return Wait(0.1)
        if sequential:
            return Succession(*anims, group=self)
        return AnimationGroup(*anims, group=self)

    def flash(self, a: str, b: str, color: str | None = None) -> Animation:
        conn = self.connection(a, b)
        if conn is None:
            return Wait(0.1)
        return Indicate(conn, color=color or self.theme.connection_color, scale_factor=1.05)

    def _transfer(self, src: str, dst: str, new_commits: list[str], run_time: float | None) -> Animation:
        sg, dg = self.graph(src), self.graph(dst)
        sources = {c: sg.node(c) for c in new_commits if ("c", c) in sg._mobs}
        tr = dg.transition(run_time, sources=sources)
        if self.connection(src, dst) is not None and new_commits:
            return AnimationGroup(self.flash(src, dst), tr, group=self)
        return tr

    def fetch(
        self, local: str, remote: str, remote_name: str = "origin", *, run_time: float | None = None, **kwargs: Any
    ) -> Animation:
        """``git fetch``: missing commits fly from ``remote`` to ``local``, ``origin/*`` refs update."""
        new = model.fetch(self.graph(local).repo, self.graph(remote).repo, remote_name, **kwargs)
        return self._group(self._transfer(remote, local, new, run_time))

    def pull(
        self, local: str, remote: str, remote_name: str = "origin", *, run_time: float | None = None, **kwargs: Any
    ) -> Animation:
        """``git pull``: fetch (animated), then merge/rebase (animated)."""
        lg = self.graph(local)
        rebase = kwargs.pop("rebase", False)
        new = model.fetch(lg.repo, self.graph(remote).repo, remote_name)
        fetch_anim = self._transfer(remote, local, new, run_time)
        branch = lg.repo.head_branch
        upstream = lg.repo.upstream.get(branch, f"{remote_name}/{branch}") if branch else None
        if upstream is None or upstream not in lg.repo.remote_branches:
            raise model.GitError("There is no tracking information for the current branch.")
        if rebase:
            lg.repo.rebase(upstream)
        else:
            lg.repo.merge(upstream, **kwargs)
        return self._group(fetch_anim, lg.transition(run_time))

    def push(
        self,
        local: str,
        remote: str,
        branch: str | None = None,
        remote_name: str = "origin",
        *,
        run_time: float | None = None,
        raise_on_reject: bool = False,
        **kwargs: Any,
    ) -> Animation:
        """``git push``: commits fly from ``local`` to ``remote``; remote branch and ``origin/*`` move.

        A rejected (non-fast-forward) push is shown as a red flash on the
        connection with a "rejected" text (or raises with ``raise_on_reject``).
        """
        lg, rg = self.graph(local), self.graph(remote)
        try:
            new = model.push(lg.repo, rg.repo, branch, remote_name, **kwargs)
        except model.PushRejected:
            if raise_on_reject:
                raise
            return self.rejected(local, remote)
        return self._group(self._transfer(local, remote, new, run_time), lg.transition(run_time))

    def rejected(self, a: str, b: str, text: str | None = None) -> Animation:
        """Red flash + text on the connection between ``a`` and ``b``."""
        th = self.theme
        conn = self.connection(a, b)
        msg = make_text(text or th.strings.rejected, th.mono_font, 22, th.danger_color)
        if conn is not None:
            msg.move_to(conn.get_center() + DOWN * 0.4)
        else:
            msg.move_to(self.boxes[b].box.get_top() + UP * 0.3)
        anims: list[Animation] = []
        if conn is not None:
            anims.append(Indicate(conn, color=th.danger_color, scale_factor=1.1))
        anims.append(FadeIn(msg))
        return Succession(AnimationGroup(*anims, group=self), Wait(0.6), FadeOut(msg), group=self)
