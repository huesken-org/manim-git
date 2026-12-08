"""The :class:`GitGraph` mobject: renders a :class:`~manim_git.model.Repo` and
turns model changes into animations."""

from __future__ import annotations

import fnmatch
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
from manim import (
    ORIGIN,
    PI,
    RIGHT,
    Animation,
    AnimationGroup,
    Brace,
    Create,
    FadeIn,
    FadeOut,
    GrowFromCenter,
    Line,
    Mobject,
    RoundedRectangle,
    Transform,
    VectorizedPoint,
    VGroup,
    Wait,
    linear,
)

from .layout import Layout, LayoutConfig, compute_layout, lane_axis, slot_to_xy, time_axis
from .mobjects import CommitNode, Connector, Edge, LabelBox, TagLabel, extent_along, make_text
from .model import Commit, Repo
from .theme import ORIGINAL_THEME, BoxStyle, CommitStyle, Theme, readable_text_color

__all__ = ["GitGraph", "GraphTransition"]

_UNIT_LEN = 0.01

Key = tuple


class GraphTransition(Animation):
    """Animation wrapper used for all graph changes.

    The scene only sees the graph itself (``mobject``); the inner animations
    (``phases``, played one after another) act on its submobjects and never
    touch the scene. New mobjects are added to the graph when the animation
    begins, removed mobjects are taken out when it finishes. This keeps the
    graph a single, intact mobject in the scene.
    """

    def __init__(
        self,
        graph: Mobject,
        phases: list[Animation],
        on_begin: Callable[[], None] | None = None,
        on_finish: Callable[[], None] | None = None,
        **kwargs: Any,
    ) -> None:
        self.phases = phases
        self._begin_cb = on_begin
        self._finish_cb = on_finish
        total = sum(p.run_time for p in phases)
        self._windows = []
        t = 0.0
        for p in phases:
            self._windows.append((t / total, (t + p.run_time) / total))
            t += p.run_time
        super().__init__(graph, run_time=total, rate_func=linear, suspend_mobject_updating=False, **kwargs)

    def begin(self) -> None:
        if self._begin_cb:
            self._begin_cb()
        for p in self.phases:
            p.begin()

    def interpolate(self, alpha: float) -> None:
        for p, (a, b) in zip(self.phases, self._windows, strict=True):
            local = 1.0 if b <= a else min(max((alpha - a) / (b - a), 0.0), 1.0)
            p.interpolate(local)

    def update_mobjects(self, dt: float) -> None:
        for p in self.phases:
            p.update_mobjects(dt)

    def finish(self) -> None:
        for p in self.phases:
            p.finish()
        if self._finish_cb:
            self._finish_cb()

    def clean_up_from_scene(self, scene) -> None:
        # Inner removers must not call scene.remove on graph parts.
        pass

    def _setup_scene(self, scene) -> None:
        pass

    def get_all_mobjects(self):
        return [self.mobject]


@dataclass
class _Target:
    key: Key
    layer: str  # "edges" | "nodes" | "labels"
    kind: str  # "node" | "edge" | "label"
    geom: tuple
    style: tuple
    build: Callable[[], Mobject]


def _r(p: np.ndarray) -> tuple:
    return tuple(np.round(np.asarray(p, dtype=float), 4))


class GitGraph(VGroup):
    """A commit graph that animates changes of its repository model.

    Every git operation method (``commit``, ``merge``, ``rebase``, …) changes
    :attr:`repo` and returns an animation from the old to the new picture::

        graph = GitGraph()
        graph.repo.chain("A", "B")
        graph.snap()                      # draw without animation
        self.add(graph)
        self.play(graph.commit("C"))
        self.play(graph.checkout_b("topic", "B"))

    You may also change :attr:`repo` directly (any number of changes) and then
    call :meth:`transition` to animate everything at once.

    Args:
        repo: The model (a new empty :class:`Repo` by default).
        orientation: ``"vertical"`` (time bottom → top) or ``"horizontal"`` (left → right).
        theme: A :class:`Theme`.
        colors: Commit colouring: ``"uniform"``, ``"by_branch"`` or a callable
            ``(commit, graph) -> colour | CommitStyle | dict | None``.
        branch_colors: Fixed colours per branch name pattern for ``by_branch``.
        arrows: Override theme: ``"child_to_parent"``, ``"parent_to_child"`` or ``"none"``.
        edge_style: Override theme: ``"straight"`` or ``"curved"``.
        unreachable: ``"dim"`` (default), ``"show"`` or ``"hide"`` unreachable commits.
        lane_order, row_mode, branch_lanes: See :class:`~manim_git.layout.LayoutConfig`.
        trunk: Branch kept in one straight lane (``"auto"``: the default
            branch, ``None``: off); see :class:`LayoutConfig`.
        lane_titles: ``{lane: title}`` drawn before the first row (e.g. GitFlow lanes).
        show_worktree, show_stash, show_remote_branches, show_tags: Toggle parts.
        phase_time: Duration of one animation phase (removals/moves, new commits,
            refs, restyling); a transition plays only the phases that change.
        origin: Scene position of slot (lane 0, row 0).
        scale: Overall scale.
    """

    def __init__(
        self,
        repo: Repo | None = None,
        *,
        orientation: str = "vertical",
        theme: Theme = ORIGINAL_THEME,
        colors: str | Callable = "uniform",
        branch_colors: Mapping[str, str] | None = None,
        arrows: str | None = None,
        edge_style: str | None = None,
        unreachable: str = "dim",
        lane_order: str = "positive",
        row_mode: str = "generation",
        branch_lanes: Mapping[str, int] | None = None,
        trunk: str | None = "auto",
        lane_titles: Mapping[int, str] | None = None,
        row_spacing: float | None = None,
        lane_spacing: float | None = None,
        show_worktree: bool = True,
        show_stash: bool = True,
        show_remote_branches: bool = True,
        show_tags: bool = True,
        phase_time: float = 0.6,
        origin: np.ndarray = ORIGIN,
        scale: float = 1.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        if unreachable not in ("dim", "show", "hide"):
            raise ValueError("unreachable must be 'dim', 'show' or 'hide'")
        self.repo = repo if repo is not None else Repo()
        self.theme = theme
        self.colors = colors
        self.branch_colors = dict(branch_colors or {})
        self.arrows = arrows or theme.arrows
        self.edge_style = edge_style or theme.edge_style
        self.unreachable = unreachable
        self.config = LayoutConfig(
            orientation=orientation,
            lane_order=lane_order,
            row_mode=row_mode,
            branch_lanes=dict(branch_lanes or {}),
            trunk=trunk,
            row_spacing=row_spacing if row_spacing is not None else theme.row_spacing,
            lane_spacing=lane_spacing if lane_spacing is not None else theme.lane_spacing,
        )
        self.lane_titles = dict(lane_titles or {})
        self.show_worktree = show_worktree
        self.show_stash = show_stash
        self.show_remote_branches = show_remote_branches
        self.show_tags = show_tags
        self.phase_time = phase_time
        #: Visual marks per commit id (see :meth:`mark`).
        self.marks: dict[str, list[str]] = {}

        self._layout = Layout()
        self._overrides: dict[str, tuple[int | None, float | None]] = {}
        self._mobs: dict[Key, Mobject] = {}
        self._sigs: dict[Key, tuple] = {}
        self._layers_of: dict[Key, str] = {}
        self._branch_color_cache: dict[str, str] = {}
        self._commit_color_cache: dict[str, str] = {}
        self._proto_cache: dict[tuple, Mobject] = {}

        origin = np.array(origin, dtype=float)
        self._anchor = VectorizedPoint(origin)
        self._unit = VectorizedPoint(origin + RIGHT * _UNIT_LEN)
        self.edges_layer = VGroup()
        self.nodes_layer = VGroup()
        self.labels_layer = VGroup()
        self.add(self._anchor, self._unit, self.edges_layer, self.nodes_layer, self.labels_layer)
        if scale != 1.0:
            self.scale(scale, about_point=origin)
        self.snap()

    # ================================================================ geometry
    @property
    def orientation(self) -> str:
        return self.config.orientation

    @property
    def scale_factor(self) -> float:
        return float(np.linalg.norm(self._unit.get_center() - self._anchor.get_center()) / _UNIT_LEN)

    @property
    def origin(self) -> np.ndarray:
        return self._anchor.get_center()

    def move_origin_to(self, point: np.ndarray) -> GitGraph:
        """Shift the graph so that slot (0, 0) is at ``point``."""
        self.shift(np.array(point, dtype=float) - self.origin)
        return self

    @property
    def time_dir(self) -> np.ndarray:
        x, y = time_axis(self.orientation)
        return np.array([x, y, 0.0])

    @property
    def lane_dir(self) -> np.ndarray:
        x, y = lane_axis(self.orientation)
        return np.array([x, y, 0.0])

    def slot_point(self, lane: float, row: float) -> np.ndarray:
        """Scene coordinates of a (possibly empty) slot."""
        x, y = slot_to_xy(lane, row, self.config)
        return self.origin + self.scale_factor * np.array([x, y, 0.0])

    def slot(self, rev: str) -> tuple[int, float]:
        return self._layout.slots[self.repo.resolve(rev)]

    def point(self, rev: str) -> np.ndarray:
        """Scene coordinates of a commit."""
        return self.slot_point(*self.slot(rev))

    def _outward(self, lane: float) -> np.ndarray:
        """Preferred side for ref labels: right of vertical graphs (left for
        negative lanes), above horizontal graphs."""
        L = self.lane_dir
        if self.orientation == "vertical":
            return L if lane >= 0 else -L
        return -L

    # ================================================================ styling
    def branch_color(self, name: str) -> str:
        """Colour of a branch (``origin/x`` uses the colour of ``x``)."""
        base = name.split("/", 1)[1] if name in self.repo.remote_branches and "/" in name else name
        for pattern, color in self.branch_colors.items():
            if fnmatch.fnmatchcase(base, pattern):
                return color
        if base not in self._branch_color_cache:
            palette = self.theme.branch_palette
            self._branch_color_cache[base] = palette[len(self._branch_color_cache) % len(palette)]
        return self._branch_color_cache[base]

    def _owner_map(self) -> dict[str, str]:
        owners: dict[str, str] = {}
        names = list(self.repo.branches)
        if self.repo.head_branch in names:
            names.remove(self.repo.head_branch)
        for b in ([self.repo.head_branch] if self.repo.head_branch in self.repo.branches else []) + names:
            for c in self.repo.first_parent_chain(self.repo.branches[b]):
                owners.setdefault(c, b)
        for b, tip in self.repo.remote_branches.items():
            for c in self.repo.first_parent_chain(tip):
                owners.setdefault(c, b.split("/", 1)[-1])
        return owners

    def commit_color(self, commit_id: str) -> str:
        if commit_id in self._commit_color_cache:
            return self._commit_color_cache[commit_id]
        commit = self.repo.commits[commit_id]
        branch = commit.branch or self._owner_map().get(commit_id)
        color = self.branch_color(branch) if branch else self.theme.commit.fill_color or "#FFFFFF"
        self._commit_color_cache[commit_id] = color
        return color

    def _commit_style(self, cid: str, unreachable: set[str]) -> CommitStyle:
        th = self.theme
        style = th.commit
        commit = self.repo.commits[cid]
        color_override: Any = None
        if self.colors == "by_branch":
            color_override = self.commit_color(cid)
        elif callable(self.colors):
            color_override = self.colors(commit, self)
        elif self.colors != "uniform":
            raise ValueError(f"unknown colors mode {self.colors!r}")
        if isinstance(color_override, str):
            style = style.merged(
                CommitStyle(
                    fill_color=color_override,
                    stroke_color=color_override,
                    text_color=readable_text_color(color_override),
                )
            )
        elif color_override is not None:
            style = style.merged(color_override)
        for m in self.marks.get(cid, []):
            if m not in th.marks:
                raise KeyError(f"unknown mark {m!r}; known marks: {sorted(th.marks)}")
            style = style.merged(th.marks[m])
        if cid == self.repo.pending_merge:
            style = style.merged(th.marks.get("conflict"))
        if cid in unreachable and self.unreachable == "dim":
            style = style.merged(th.marks.get("unreachable"))
        return style

    # ============================================================ prototypes
    def _proto(self, key: tuple, factory: Callable[[], Mobject]) -> Mobject:
        if key not in self._proto_cache:
            self._proto_cache[key] = factory()
        return self._proto_cache[key]

    def _box_proto(self, kind: str, text: str, style: BoxStyle, point_dir: tuple = (-1.0, 0.0, 0.0)) -> Mobject:
        s = round(self.scale_factor, 4)
        font = self.theme.mono_font if kind in ("branch", "remote", "head", "tag", "marker") else self.theme.font
        if kind == "tag":
            return self._proto(
                ("tag", text, style, point_dir, s),
                lambda: TagLabel(text, style, font, np.array(point_dir), scale=s).move_to(ORIGIN),
            )
        return self._proto((kind, text, style, s), lambda: LabelBox(text, style, font, scale=s).move_to(ORIGIN))

    # ======================================================== target compute
    def _visible_commits(self) -> tuple[list[str], set[str]]:
        unreach = self.repo.unreachable()
        visible = [c for c in self.repo.commits if not (c in unreach and self.unreachable == "hide")]
        return visible, unreach

    def _compute_targets(self) -> dict[Key, _Target]:
        repo, th = self.repo, self.theme
        s = self.scale_factor
        visible, unreach = self._visible_commits()
        self._layout = compute_layout(repo, self._layout, self.config, self._overrides, commits=visible)
        pos = {c: self.slot_point(*self._layout.slots[c]) for c in visible}
        styles = {c: self._commit_style(c, unreach) for c in visible}
        radius = th.commit_radius * s
        fsize = th.commit_font_size * s
        targets: dict[Key, _Target] = {}

        # ---- nodes
        for cid in visible:
            style = styles[cid]
            text = th.commit_text(repo.commits[cid].text)
            p = pos[cid]

            def build_node(text=text, style=style, p=p) -> Mobject:
                proto = self._proto(
                    ("node", text, style, round(radius, 5), round(fsize, 3)),
                    lambda: CommitNode(text, ORIGIN, radius, style, th.font, fsize),
                )
                return proto.copy().move_to(p)

            targets[("c", cid)] = _Target(("c", cid), "nodes", "node", (_r(p),), (text, style, round(s, 4)), build_node)

        # ---- edges
        T = self.time_dir
        for cid in visible:
            commit = repo.commits[cid]
            for i, parent in enumerate(commit.parents):
                if parent not in pos:
                    continue
                pl, cl = self._layout.slots[parent][0], self._layout.slots[cid][0]
                bend = "parent" if i == 0 else "child"
                if self.colors == "uniform":
                    color = th.edge_color
                else:
                    color = (styles[cid] if i == 0 else styles[parent]).stroke_color or th.edge_color
                opacity = min(styles[cid].opacity or 1.0, styles[parent].opacity or 1.0)
                pr = radius * (styles[parent].scale or 1.0)
                cr = radius * (styles[cid].scale or 1.0)
                P, C = pos[parent], pos[cid]
                geom = (_r(P), _r(C), bend if pl != cl else "", round(pr, 4), round(cr, 4))
                estyle = (color, opacity, self.arrows, self.edge_style, round(s, 4))

                def build_edge(P=P, C=C, bend=bend, color=color, opacity=opacity, pr=pr, cr=cr) -> Mobject:
                    return Edge(
                        P,
                        C,
                        radius=pr,
                        child_radius=cr,
                        time_dir=T,
                        style=self.edge_style,
                        bend=bend,
                        segment=self.config.row_spacing * s,
                        arrows=self.arrows,
                        color=color,
                        width=th.edge_width * s,
                        opacity=opacity,
                        tip_length=th.tip_length * s,
                    )

                key = ("e", cid, parent, i)
                targets[key] = _Target(key, "edges", "edge", geom, estyle, build_edge)

        # ---- labels (refs), badges, stash, lane titles
        obstacles = [(pos[c], radius * (styles[c].scale or 1.0)) for c in visible]
        placed: list[tuple[np.ndarray, float, float]] = []
        for key, target in self._label_targets(pos, styles, obstacles, placed).items():
            targets[key] = target
        return targets

    def _ref_items(self, visible: Mapping[str, np.ndarray]) -> dict[str, list[dict]]:
        repo, th = self.repo, self.theme
        items: dict[str, list[dict]] = {}

        def add(cid: str | None, **item: Any) -> None:
            if cid is not None and cid in visible:
                items.setdefault(cid, []).append(item)

        if repo.detached and repo.head_commit is not None:
            add(
                repo.head_commit,
                key=("r", "head", "HEAD"),
                kind="head",
                text=th.strings.detached,
                style=th.head,
                connect="commit",
            )
        for name, cid in repo.branches.items():
            style = th.branch
            if self.colors != "uniform":
                style = style.merged(stroke_color=self.branch_color(name), stroke_width=3.0)
            add(cid, key=("r", "branch", name), kind="branch", text=name, style=style, connect="commit")
            if repo.head_branch == name:
                add(cid, key=("r", "head", "HEAD"), kind="head", text=th.strings.head, style=th.head, connect="prev")
        if self.show_remote_branches:
            for name, cid in repo.remote_branches.items():
                style = th.remote_branch
                if self.colors != "uniform":
                    style = style.merged(stroke_color=self.branch_color(name))
                add(cid, key=("r", "remote", name), kind="remote", text=name, style=style, connect="commit")
        if self.show_tags:
            for name, tag in repo.tags.items():
                add(tag.target, key=("r", "tag", name), kind="tag", text=name, style=th.tag, connect="commit")
        for name, cid in repo.markers.items():
            add(cid, key=("r", "marker", name), kind="marker", text=name, style=th.marker, connect="commit")
        return items

    def _label_targets(self, pos, styles, obstacles, placed) -> dict[Key, _Target]:
        repo, th = self.repo, self.theme
        s = self.scale_factor
        T = self.time_dir
        targets: dict[Key, _Target] = {}
        conn_gap = (0.24 if th.ref_connector else 0.08) * s
        small_gap = 0.06 * s

        def collides(c: np.ndarray, w: float, h: float, own: str | None) -> bool:
            for p, r in obstacles:
                if own is not None and np.allclose(p, pos.get(own, p + 99)):
                    continue
                if abs(p[0] - c[0]) < w / 2 + r and abs(p[1] - c[1]) < h / 2 + r:
                    return True
            for q, qw, qh in placed:
                if abs(q[0] - c[0]) < (w + qw) / 2 + small_gap and abs(q[1] - c[1]) < (h + qh) / 2 + small_gap:
                    return True
            return False

        def place_stack(
            anchor: np.ndarray, anchor_r: float, own: str | None, items: list[dict], dirs: list[np.ndarray]
        ) -> None:
            """Place a group of labels next to ``anchor``.

            For a horizontal offset direction the labels are chained along it
            (``(C) <- [main] <- [HEAD]``); for a vertical one they form a row
            above/below the anchor, the first one centred on it.
            """
            protos = [self._box_proto(it["kind"], it["text"], it["style"]) for it in items]
            best = None
            for d in dirs:
                along = abs(d[0]) > 0.5
                c_dir = d if along else np.array(RIGHT, dtype=float)
                layout = []
                ok = True
                cur = anchor + d * anchor_r
                prev = None  # (center, extent along c_dir)
                for i, (it, proto) in enumerate(zip(items, protos, strict=True)):
                    connect = it.get("connect")
                    w, h = proto.width, proto.height
                    ext_d = extent_along(w, h, d)
                    ext_c = extent_along(w, h, c_dir)
                    first_gap = conn_gap if th.ref_connector and connect in ("commit", "prev") else small_gap
                    chain_gap = conn_gap if th.ref_connector and connect == "prev" else small_gap
                    if along:
                        gap = first_gap if i == 0 else chain_gap
                        c = cur + d * (gap + ext_d / 2)
                        target_edge, own_edge = cur.copy(), c - d * ext_d / 2
                        cur = c + d * ext_d / 2
                    else:
                        offset = anchor + d * (anchor_r + first_gap + ext_d / 2)
                        if prev is None:
                            c = offset
                            target_edge, own_edge = anchor + d * anchor_r, c - d * ext_d / 2
                        else:
                            pc, pext = prev
                            along_c = float(np.dot(pc - anchor, c_dir)) + pext / 2 + chain_gap + ext_c / 2
                            c = offset + c_dir * along_c
                            own_edge = c - c_dir * ext_c / 2
                            target_edge = pc + c_dir * pext / 2
                        prev = (c, ext_c)
                    layout.append((c, w, h, target_edge, own_edge))
                    if collides(c, w, h, own):
                        ok = False
                if best is None:
                    best = (d, layout)
                if ok:
                    best = (d, layout)
                    break
            assert best is not None
            d, layout = best
            for idx, (it, (c, w, h, prev_edge, own_edge)) in enumerate(zip(items, layout, strict=True)):
                placed.append((c, w, h))
                connect = it.get("connect")
                visible_conn = th.ref_connector and ((connect == "commit" and idx == 0) or connect == "prev")
                key = it["key"]
                kind, text, style = it["kind"], it["text"], it["style"]
                point_dir = tuple(float(x) for x in -d)
                geom = (_r(c), _r(prev_edge), _r(own_edge), visible_conn)
                tstyle = (kind, text, style, point_dir, round(s, 4))

                def build(
                    kind=kind,
                    text=text,
                    style=style,
                    c=c,
                    prev_edge=prev_edge,
                    own_edge=own_edge,
                    visible_conn=visible_conn,
                    point_dir=point_dir,
                ) -> Mobject:
                    box = self._box_proto(kind, text, style, point_dir).copy().move_to(c)
                    conn = Connector(
                        own_edge,
                        prev_edge,
                        style.stroke_color if kind != "head" else th.head.stroke_color,
                        width=max(th.edge_width * 0.8, 1.5) * s,
                        tip_length=th.tip_length * 0.8 * s,
                        visible=visible_conn,
                    )
                    return VGroup(conn, box)

                targets[key] = _Target(key, "labels", "label", geom, tstyle, build)

        radius = th.commit_radius * s
        ref_items = self._ref_items(pos)
        # place stacks of commits that are tips first (they have the most room)
        for cid in sorted(ref_items, key=lambda c: -self._layout.slots[c][1]):
            lane = self._layout.slots[cid][0]
            out = self._outward(lane)
            r = radius * (styles[cid].scale or 1.0)
            place_stack(pos[cid], r, cid, ref_items[cid], [out, T, -out, -T])

        # working tree badges
        head = repo.head
        if self.show_worktree and head is not None and head in pos:
            wt_items = []
            for name, value in (("staged", repo.worktree.staged), ("unstaged", repo.worktree.unstaged)):
                if value:
                    text = value if isinstance(value, str) else getattr(th.strings, name)
                    wt_items.append(dict(key=("w", name), kind="badge", text=text, style=th.badge, connect=None))
            if wt_items:
                lane = self._layout.slots[head][0]
                out = self._outward(lane)
                place_stack(pos[head], radius, head, wt_items, [T, -out, out, -T])
        # stash entries (anchored at their base commit)
        if self.show_stash:
            by_base: dict[str, list[dict]] = {}
            for i, entry in enumerate(repo.stashes):
                if entry.base in pos:
                    text = th.strings.stash.format(index=i)
                    by_base.setdefault(entry.base, []).append(
                        dict(key=("s", i), kind="stash", text=text, style=th.stash, connect=None)
                    )
            for base, items in by_base.items():
                lane = self._layout.slots[base][0]
                out = self._outward(lane)
                place_stack(pos[base], radius, base, items, [-out, out, T, -T])
        # lane titles
        if self.lane_titles:
            rows = [r for c, (_, r) in self._layout.slots.items() if c in pos]
            first = min(rows) if rows else 0
            vertical = self.orientation == "vertical"
            for lane, title in self.lane_titles.items():
                style = th.lane_title
                if self.colors == "by_branch":
                    style = style.merged(text_color=self.branch_color(title))
                proto = self._box_proto("title", title, style)
                # vertical graphs: titles are rotated to read along the lane
                ext = proto.width  # along the time axis (rotated in vertical)
                end = self.slot_point(lane, first) - T * (radius + small_gap * 2)
                c = end - T * ext / 2

                def build_title(title=title, c=c, style=style, vertical=vertical) -> Mobject:
                    m = self._box_proto("title", title, style).copy()
                    if vertical:
                        m.rotate(PI / 2)
                    return m.move_to(c)

                key = ("t", lane)
                targets[key] = _Target(key, "labels", "label", (_r(c),), (title, style, round(s, 4)), build_title)
        return targets

    # ============================================================= transitions
    def _layer(self, name: str) -> VGroup:
        return {"edges": self.edges_layer, "nodes": self.nodes_layer, "labels": self.labels_layer}[name]

    def transition(
        self,
        run_time: float | None = None,
        *,
        sources: Mapping[str, Mobject] | None = None,
        phase_time: float | None = None,
    ) -> Animation:
        """Animate from the currently displayed state to the current :attr:`repo` state.

        Args:
            run_time: Total run time (split evenly over the phases that are played).
            sources: ``commit id -> mobject``: new commits fly in from a copy of
                that mobject (e.g. the same commit in another repository).
            phase_time: Override :attr:`phase_time`.

        Transitions are computed immediately: play them in the order you
        created them.
        """
        targets = self._compute_targets()
        phases: dict[int, list[Animation]] = {1: [], 2: [], 3: [], 4: []}
        to_add: list[tuple[str, Mobject]] = []
        to_remove: list[tuple[str, Mobject]] = []
        new_mobs: dict[Key, Mobject] = {}
        sources = sources or {}

        for key, t in targets.items():
            old = self._mobs.get(key)
            sig = (t.geom, t.style)
            if old is None:
                mob = t.build()
                if t.kind == "node" and key[1] in sources:
                    start = sources[key[1]].copy()
                    to_add.append((t.layer, start))
                    phases[2].append(Transform(start, mob))
                    new_mobs[key] = start
                    continue
                to_add.append((t.layer, mob))
                new_mobs[key] = mob
                if t.kind == "node":
                    phases[2].append(GrowFromCenter(mob))
                elif t.kind == "edge":
                    phases[2].append(Create(mob))
                else:
                    phases[3].append(FadeIn(mob))
            else:
                new_mobs[key] = old
                if self._sigs.get(key) == sig:
                    continue
                target = t.build()
                if t.kind == "label":
                    phase = 3
                else:
                    phase = 1 if self._sigs.get(key, (None,))[0] != t.geom else 4
                phases[phase].append(Transform(old, target))
            self._layers_of[key] = t.layer

        for key, old in self._mobs.items():
            if key in targets:
                continue
            layer = self._layers_of.get(key, "labels")
            to_remove.append((layer, old))
            phases[3 if layer == "labels" else 1].append(FadeOut(old))

        self._mobs = new_mobs
        self._sigs = {k: (t.geom, t.style) for k, t in targets.items()}
        for k in [k for k in self._layers_of if k not in targets]:
            del self._layers_of[k]
        for k, t in targets.items():
            self._layers_of[k] = t.layer

        used = [p for p in (1, 2, 3, 4) if phases[p]]
        if not used:
            return Wait(run_time=0.1)
        pt = phase_time or self.phase_time
        if run_time is not None:
            pt = run_time / len(used)
        groups = [AnimationGroup(*phases[p], run_time=pt) for p in used]

        def on_begin() -> None:
            for layer, mob in to_add:
                self._layer(layer).add(mob)

        def on_finish() -> None:
            for layer, mob in to_remove:
                self._layer(layer).remove(mob)

        return GraphTransition(self, groups, on_begin, on_finish)

    def snap(self) -> GitGraph:
        """Apply the current :attr:`repo` state immediately (no animation)."""
        targets = self._compute_targets()
        new_mobs: dict[Key, Mobject] = {}
        for key, t in targets.items():
            old = self._mobs.get(key)
            sig = (t.geom, t.style)
            layer = self._layer(t.layer)
            if old is None:
                mob = t.build()
                layer.add(mob)
                new_mobs[key] = mob
            elif self._sigs.get(key) != sig:
                mob = t.build()
                old_layer = self._layer(self._layers_of.get(key, t.layer))
                if old in old_layer.submobjects:
                    idx = old_layer.submobjects.index(old)
                    old_layer.submobjects[idx] = mob
                else:
                    layer.add(mob)
                new_mobs[key] = mob
            else:
                new_mobs[key] = old
        for key, old in self._mobs.items():
            if key not in targets:
                self._layer(self._layers_of.get(key, "labels")).remove(old)
        self._mobs = new_mobs
        self._sigs = {k: (t.geom, t.style) for k, t in targets.items()}
        self._layers_of = {k: t.layer for k, t in targets.items()}
        return self

    def _do(self, fn: Callable, *args: Any, run_time: float | None = None, **kwargs: Any) -> Animation:
        fn(*args, **kwargs)
        return self.transition(run_time)

    # ========================================================= git operations
    def commit(self, id: str | None = None, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        """``git commit`` (see :meth:`Repo.commit`)."""
        return self._do(self.repo.commit, id, run_time=run_time, **kwargs)

    def chain(self, *ids: str, run_time: float | None = None, **kwargs: Any) -> Animation:
        """Several commits in one step."""
        return self._do(self.repo.chain, *ids, run_time=run_time, **kwargs)

    def add_commit(
        self, id: str, parents: Iterable[str] = (), *, run_time: float | None = None, **kwargs: Any
    ) -> Animation:
        """Low level: add a commit with explicit parents without moving any ref."""
        parents = tuple(self.repo.resolve(p) for p in parents)
        return self._do(self.repo.add_commit, Commit(id=id, parents=parents, **kwargs), run_time=run_time)

    def remove_commit(self, id: str, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.remove_commit, id, run_time=run_time)

    def branch(self, name: str, at: str = "HEAD", *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.branch, name, at, run_time=run_time, **kwargs)

    def delete_branch(self, name: str, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.delete_branch, name, run_time=run_time, **kwargs)

    def checkout(self, target: str, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.checkout, target, run_time=run_time)

    switch = checkout

    def checkout_b(self, name: str, at: str = "HEAD", *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.checkout_b, name, at, run_time=run_time, **kwargs)

    def detach(self, at: str = "HEAD", *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.detach, at, run_time=run_time)

    def tag(self, name: str, at: str = "HEAD", *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.tag, name, at, run_time=run_time, **kwargs)

    def delete_tag(self, name: str, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.delete_tag, name, run_time=run_time)

    def marker(self, name: str, at: str = "HEAD", *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.marker, name, at, run_time=run_time)

    def remove_marker(self, name: str, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.remove_marker, name, run_time=run_time)

    def reset(self, target: str, mode: str = "mixed", *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.reset, target, mode, run_time=run_time)

    def amend(self, id: str | None = None, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.amend, id, run_time=run_time, **kwargs)

    def merge(self, rev: str, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.merge, rev, run_time=run_time, **kwargs)

    def merge_continue(self, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.merge_continue, run_time=run_time)

    def merge_abort(self, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.merge_abort, run_time=run_time)

    def cherry_pick(self, rev: str, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.cherry_pick, rev, run_time=run_time, **kwargs)

    def revert(self, rev: str, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.revert, rev, run_time=run_time, **kwargs)

    def squash(self, count: int, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.squash, count, run_time=run_time, **kwargs)

    def rebase(
        self, upstream: str, branch: str | None = None, *, run_time: float | None = None, **kwargs: Any
    ) -> Animation:
        """``git rebase`` in one animation step."""
        return self._do(self.repo.rebase, upstream, branch, run_time=run_time, **kwargs)

    def _steps(self, steps: Iterator, run_time: float | None) -> Iterator[Animation]:
        for step in steps:
            anim = self.transition(run_time)
            anim.git_step = step  # type: ignore[attr-defined]
            yield anim

    def rebase_steps(
        self, upstream: str, branch: str | None = None, *, run_time: float | None = None, **kwargs: Any
    ) -> Iterator[Animation]:
        """``git rebase`` step by step: HEAD detaches, walks over the copied commits, branch moves.

        A generator of animations; each has a ``git_step`` attribute
        (:class:`~manim_git.model.RebaseStep`). Steps are computed lazily, so
        play each one before taking the next.
        """
        return self._steps(self.repo.rebase_steps(upstream, branch, **kwargs), run_time)

    def rebase_interactive(
        self, onto: str, todo: Iterable[tuple], *, run_time: float | None = None, **kwargs: Any
    ) -> Animation:
        return self._do(self.repo.rebase_interactive, onto, list(todo), run_time=run_time, **kwargs)

    def rebase_interactive_steps(
        self, onto: str, todo: Iterable[tuple], *, run_time: float | None = None, **kwargs: Any
    ) -> Iterator[Animation]:
        """One animation per todo line (plus start and finish), as a lazy generator.

        Each animation has a ``git_step`` attribute. Because steps are computed
        lazily you can change the repo in between, e.g. amend while stopped::

            for anim in graph.rebase_interactive_steps("B", todo):
                self.play(anim)
                if anim.git_step.action == "edit":
                    self.play(graph.amend())
        """
        return self._steps(self.repo.rebase_interactive_steps(onto, list(todo), **kwargs), run_time)

    def modify(self, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        """Change working tree state, e.g. ``modify(unstaged=True)``."""
        return self._do(self.repo.modify, run_time=run_time, **kwargs)

    def stage(self, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.stage, run_time=run_time)

    def discard(self, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.discard, run_time=run_time)

    def stash(self, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.stash, run_time=run_time, **kwargs)

    def stash_pop(self, index: int = 0, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.stash_pop, index, run_time=run_time, **kwargs)

    def stash_apply(self, index: int = 0, *, run_time: float | None = None, **kwargs: Any) -> Animation:
        return self._do(self.repo.stash_apply, index, run_time=run_time, **kwargs)

    def stash_drop(self, index: int = 0, *, run_time: float | None = None) -> Animation:
        return self._do(self.repo.stash_drop, index, run_time=run_time)

    def gc(self, *, run_time: float | None = None) -> Animation:
        """Remove unreachable commits."""
        return self._do(self.repo.gc, run_time=run_time)

    # ================================================================== marks
    def resolve_commits(self, revs: str | Iterable[str]) -> list[str]:
        """Resolve revisions, lists of revisions or ranges (``"a..b"``) to commit ids."""
        if isinstance(revs, str):
            if ".." in revs and "..." not in revs:
                a, b = revs.split("..", 1)
                return self.repo.range(a or "HEAD", b or "HEAD")
            return [self.repo.resolve(revs)]
        out: list[str] = []
        for r in revs:
            out.extend(self.resolve_commits(r))
        return out

    def mark(self, revs: str | Iterable[str], *marks: str, run_time: float | None = None) -> Animation:
        """Add visual marks (``"highlight"`` by default) to commits.

        Built-in marks: highlight, selected, moved, new, conflict, ours,
        theirs, base, dimmed (add more via ``theme.replace(marks=...)``).
        """
        marks = marks or ("highlight",)
        for cid in self.resolve_commits(revs):
            current = self.marks.setdefault(cid, [])
            current.extend(m for m in marks if m not in current)
        return self.transition(run_time)

    def unmark(self, revs: str | Iterable[str] | None = None, *marks: str, run_time: float | None = None) -> Animation:
        """Remove marks (all marks if none given) from commits (all commits if ``revs`` is None)."""
        ids = list(self.marks) if revs is None else self.resolve_commits(revs)
        for cid in ids:
            if cid not in self.marks:
                continue
            if marks:
                self.marks[cid] = [m for m in self.marks[cid] if m not in marks]
            else:
                self.marks[cid] = []
            if not self.marks[cid]:
                del self.marks[cid]
        return self.transition(run_time)

    def place(
        self, rev: str, lane: int | None = None, row: float | None = None, *, run_time: float | None = None
    ) -> Animation:
        """Pin a commit to a lane and/or row (moves it if already drawn).

        Can also be called *before* the commit exists (use its future id).
        """
        cid = self.repo.resolve(rev) if rev in self.repo.commits or rev in self.repo.branches else rev
        self._overrides[cid] = (lane, row)
        return self.transition(run_time)

    def relayout(self, *, run_time: float | None = None) -> Animation:
        """Forget all automatic slots and lay out from scratch (animated)."""
        self._layout = Layout()
        return self.transition(run_time)

    # ================================================================ access
    def node(self, rev: str) -> Mobject:
        """The mobject of a commit."""
        return self._mobs[("c", self.repo.resolve(rev))]

    def edge(self, child: str, parent: str) -> Mobject:
        c, p = self.repo.resolve(child), self.repo.resolve(parent)
        for key, mob in self._mobs.items():
            if key[0] == "e" and key[1] == c and key[2] == p:
                return mob
        raise KeyError(f"no edge {child} -> {parent}")

    def label(self, name: str) -> Mobject:
        """The mobject of a ref label (branch, remote branch, tag, marker or ``"HEAD"``)."""
        for kind in ("head", "branch", "remote", "tag", "marker"):
            key = ("r", kind, name)
            if key in self._mobs:
                return self._mobs[key]
        raise KeyError(f"no label {name!r}")

    def nodes(self, revs: str | Iterable[str]) -> VGroup:
        return VGroup(*[self._mobs[("c", c)] for c in self.resolve_commits(revs)])

    # =========================================================== annotations
    def _side(self, cid: str, direction: np.ndarray | None) -> np.ndarray:
        if direction is not None:
            return np.array(direction, dtype=float)
        lane = self._layout.slots[cid][0]
        return -self._outward(lane)

    def annotate(
        self,
        rev: str,
        text: str,
        direction: np.ndarray | None = None,
        *,
        boxed: bool = False,
        font_size: float | None = None,
        color: str | None = None,
        buff: float = 0.15,
    ) -> Mobject:
        """A text next to a commit (e.g. ``"HEAD~2"``). Not part of the graph: add/animate it yourself.

        The default side is opposite to the ref labels.
        """
        cid = self.repo.resolve(rev)
        th = self.theme
        s = self.scale_factor
        d = self._side(cid, direction)
        if boxed:
            mob: Mobject = LabelBox(text, th.callout, th.font, scale=s)
        else:
            mob = make_text(text, th.font, (font_size or th.callout.font_size) * s, color or th.text_color)
        node = self._mobs[("c", cid)]
        mob.next_to(node, d, buff=buff * s)
        return mob

    def callout(self, rev: str, text: str, direction: np.ndarray | None = None, *, distance: float = 0.6) -> VGroup:
        """Boxed (multi-line) text connected to a commit by a line."""
        cid = self.repo.resolve(rev)
        th = self.theme
        s = self.scale_factor
        d = self._side(cid, direction)
        box = LabelBox(text, th.callout, th.font, scale=s)
        node = self._mobs[("c", cid)]
        box.next_to(node, d, buff=distance * s)
        start = node.get_center() + d * th.commit_radius * s
        line = Line(
            start, box.get_critical_point(-d), color=th.callout.stroke_color, stroke_width=th.callout.stroke_width * s
        )
        return VGroup(line, box)

    def brace(self, revs: str | Iterable[str], text: str | None = None, direction: np.ndarray | None = None) -> VGroup:
        """A brace beside a set of commits, optionally with text."""
        group = self.nodes(revs)
        cid = self.resolve_commits(revs)[0]
        d = self._side(cid, direction)
        th = self.theme
        b = Brace(group, direction=d, color=th.text_color)
        out = VGroup(b)
        if text:
            t = make_text(text, th.font, th.callout.font_size * self.scale_factor, th.text_color)
            t.next_to(b, d, buff=0.1)
            out.add(t)
        return out

    def hull(
        self, revs: str | Iterable[str], color: str | None = None, buff: float = 0.12, opacity: float = 0.15
    ) -> Mobject:
        """A rounded box around a set of commits (e.g. to show a range)."""
        group = self.nodes(revs)
        s = self.scale_factor
        color = color or self.theme.marks["highlight"].stroke_color or "#EC5F64"
        rect = RoundedRectangle(
            width=group.width + 2 * buff * s,
            height=group.height + 2 * buff * s,
            corner_radius=self.theme.commit_radius * s + buff * s,
        )
        rect.move_to(group).set_stroke(color, width=2.5 * s).set_fill(color, opacity=opacity)
        return rect
