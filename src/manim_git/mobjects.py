"""Mobjects used by :class:`~manim_git.GitGraph` (commit nodes, edges, labels, …).

They are plain manim ``VGroup`` subclasses and can also be used standalone.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Circle,
    Polygon,
    Rectangle,
    RoundedRectangle,
    Text,
    VGroup,
    VMobject,
)

from .theme import BoxStyle, CommitStyle

__all__ = [
    "Badge",
    "CommitNode",
    "Connector",
    "Edge",
    "LabelBox",
    "TagLabel",
    "make_text",
    "resolve_font",
]


@lru_cache(maxsize=1)
def _installed_fonts() -> frozenset[str]:
    try:
        import manimpango

        return frozenset(manimpango.list_fonts())
    except Exception:  # pragma: no cover - manimpango always present with manim
        return frozenset()


@lru_cache(maxsize=64)
def resolve_font(spec: str | None) -> str:
    """Pick the first installed font of a comma-separated list (``""`` = manim default)."""
    if not spec:
        return ""
    fonts = _installed_fonts()
    candidates = [f.strip() for f in spec.split(",") if f.strip()]
    for c in candidates:
        if c in fonts:
            return c
    return ""


def make_text(text: str, font: str | None, font_size: float, color: str, opacity: float = 1.0) -> Text:
    t = Text(text, font=resolve_font(font), font_size=font_size, color=color)
    if opacity < 1:
        t.set_opacity(opacity)
    return t


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else np.array(RIGHT, dtype=float)


def _triangle(tip: np.ndarray, direction: np.ndarray, length: float, color: str, opacity: float) -> Polygon:
    d = _unit(direction)
    perp = np.array([-d[1], d[0], 0.0])
    base = tip - d * length
    w = length * 0.42
    tri = Polygon(tip, base + perp * w, base - perp * w)
    tri.set_fill(color, opacity=opacity).set_stroke(color, width=0, opacity=opacity)
    return tri


class CommitNode(VGroup):
    """A commit: circle + label."""

    def __init__(
        self,
        text: str,
        center: np.ndarray,
        radius: float,
        style: CommitStyle,
        font: str | None,
        font_size: float,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        op = style.opacity if style.opacity is not None else 1.0
        r = radius * (style.scale or 1.0)
        circle = Circle(radius=r)
        circle.set_fill(style.fill_color, opacity=(style.fill_opacity or 0.0) * op)
        circle.set_stroke(style.stroke_color, width=style.stroke_width or 0, opacity=op)
        label = make_text(text, font, font_size, style.text_color or "#000000", op)
        max_w = 1.55 * r
        if label.width > max_w:
            label.scale_to_fit_width(max_w)
        circle.move_to(center)
        label.move_to(center)
        self.circle = circle
        self.label = label
        self.add(circle, label)


class Edge(VGroup):
    """A connection between a parent and a child commit (path + optional arrow tip).

    Args:
        parent, child: Centres of the parent and child commit.
        radius: Commit radius (the path is trimmed by it).
        time_dir: Unit vector of the time axis (used for curved edges).
        style: ``"straight"`` or ``"curved"``.
        bend: Where a curved lane change happens: ``"parent"`` (branch-off) or ``"child"`` (merge).
        segment: Length of one row (curved edges change lanes within one row).
        arrows: ``"child_to_parent"``, ``"parent_to_child"`` or ``"none"``.
    """

    def __init__(
        self,
        parent: np.ndarray,
        child: np.ndarray,
        *,
        radius: float,
        time_dir: np.ndarray,
        style: str = "straight",
        bend: str = "parent",
        segment: float = 1.0,
        arrows: str = "child_to_parent",
        color: str = "#000000",
        width: float = 2.5,
        opacity: float = 1.0,
        tip_length: float = 0.16,
        child_radius: float | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        P = np.array(parent, dtype=float)
        C = np.array(child, dtype=float)
        T = _unit(np.array(time_dir, dtype=float))
        rp = radius
        rc = child_radius if child_radius is not None else radius
        tip_at_parent = arrows == "child_to_parent"
        tip_at_child = arrows == "parent_to_child"
        trim_p = rp + (tip_length if tip_at_parent else 0)
        trim_c = rc + (tip_length if tip_at_child else 0)

        d = float(np.dot(C - P, T))
        perp_offset = np.linalg.norm((C - P) - d * T)
        path = VMobject()
        if style == "curved" and perp_offset > 1e-6 and d > rp + rc:
            start, end = P + T * trim_p, C - T * trim_c
            tip_p_point, tip_p_dir = P + T * rp, -T
            tip_c_point, tip_c_dir = C - T * rc, T
            if d <= segment * 1.05:
                self._s_curve(path, start, end, T, new=True)
            elif bend == "parent":
                Q = C - T * (d - segment)
                self._s_curve(path, start, Q, T, new=True)
                path.add_line_to(end)
            else:
                Q = P + T * (d - segment)
                path.start_new_path(start)
                path.add_line_to(Q)
                self._s_curve(path, Q, end, T, new=False)
        else:
            u = _unit(C - P)
            start, end = P + u * trim_p, C - u * trim_c
            tip_p_point, tip_p_dir = P + u * rp, -u
            tip_c_point, tip_c_dir = C - u * rc, u
            path.set_points_as_corners([start, end])
        # draw from child to parent, so ``Create`` grows the edge out of a new commit
        path.reverse_points()
        path.set_stroke(color, width=width, opacity=opacity)
        path.set_fill(opacity=0)
        self.path = path
        self.add(path)
        if tip_at_parent:
            self.tip = _triangle(tip_p_point, tip_p_dir, tip_length, color, opacity)
            self.add(self.tip)
        elif tip_at_child:
            self.tip = _triangle(tip_c_point, tip_c_dir, tip_length, color, opacity)
            self.add(self.tip)
        else:
            self.tip = None

    @staticmethod
    def _s_curve(path: VMobject, a: np.ndarray, b: np.ndarray, T: np.ndarray, new: bool) -> None:
        h = float(np.dot(b - a, T))
        if new:
            path.start_new_path(a)
        path.add_cubic_bezier_curve_to(a + T * h / 2, b - T * h / 2, b)


class LabelBox(VGroup):
    """A text in a (rounded) box, e.g. a branch label."""

    def __init__(
        self, text: str, style: BoxStyle, font: str | None, scale: float = 1.0, opacity: float = 1.0, **kwargs
    ) -> None:
        super().__init__(**kwargs)
        label = make_text(text, style.font or font, style.font_size * scale, style.text_color, opacity)
        ref = make_text("Hg", style.font or font, style.font_size * scale, style.text_color)
        pad = style.padding * scale
        h = max(label.height, ref.height) + 2 * pad
        w = label.width + 2 * pad * 1.4
        if style.corner_radius > 0:
            box = RoundedRectangle(width=w, height=h, corner_radius=min(style.corner_radius * scale, h / 2))
        else:
            box = Rectangle(width=w, height=h)
        box.set_fill(style.fill_color, opacity=style.fill_opacity * opacity)
        box.set_stroke(style.stroke_color, width=style.stroke_width, opacity=opacity if style.stroke_width else 0)
        label.move_to(box)
        self.box = box
        self.label = label
        self.add(box, label)


class TagLabel(VGroup):
    """A tag: a pentagon ("flag") whose point faces ``point_dir``."""

    def __init__(
        self,
        text: str,
        style: BoxStyle,
        font: str | None,
        point_dir: np.ndarray = LEFT,
        scale: float = 1.0,
        opacity: float = 1.0,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        label = make_text(text, style.font or font, style.font_size * scale, style.text_color, opacity)
        ref = make_text("Hg", style.font or font, style.font_size * scale, style.text_color)
        pad = style.padding * scale
        h = max(label.height, ref.height) + 2 * pad
        w = label.width + 2 * pad * 1.4
        p = h * 0.45
        d = _unit(np.array(point_dir, dtype=float))
        horizontal = abs(d[0]) >= abs(d[1])
        if horizontal:
            s = 1 if d[0] > 0 else -1
            pts = [
                [-s * w / 2, h / 2, 0],
                [s * w / 2, h / 2, 0],
                [s * (w / 2 + p), 0, 0],
                [s * w / 2, -h / 2, 0],
                [-s * w / 2, -h / 2, 0],
            ]
        else:
            s = 1 if d[1] > 0 else -1
            pts = [
                [-w / 2, -s * h / 2, 0],
                [-w / 2, s * h / 2, 0],
                [0, s * (h / 2 + p), 0],
                [w / 2, s * h / 2, 0],
                [w / 2, -s * h / 2, 0],
            ]
        shape = Polygon(*[np.array(q, dtype=float) for q in pts])
        shape.set_fill(style.fill_color, opacity=style.fill_opacity * opacity)
        shape.set_stroke(style.stroke_color, width=style.stroke_width, opacity=opacity)
        label.move_to(np.zeros(3))
        self.box = shape
        self.label = label
        self.add(shape, label)


class Badge(LabelBox):
    """Small box for working tree state ("staged changes") or stash entries."""


class Connector(VGroup):
    """Short arrow from ``start`` to ``end`` (tip at ``end``). Invisible if ``visible`` is False."""

    def __init__(
        self,
        start: np.ndarray,
        end: np.ndarray,
        color: str,
        width: float,
        tip_length: float,
        visible: bool = True,
        opacity: float = 1.0,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        start = np.array(start, dtype=float)
        end = np.array(end, dtype=float)
        op = opacity if visible else 0.0
        d = end - start
        length = float(np.linalg.norm(d))
        tl = min(tip_length, length * 0.6) if length > 1e-6 else tip_length
        u = _unit(d)
        line = VMobject()
        line.set_points_as_corners([start, end - u * tl * 0.9 if length > 1e-6 else end])
        line.set_stroke(color, width=width, opacity=op)
        tip = _triangle(end, u, tl, color, op)
        self.add(line, tip)


def extent_along(mob_width: float, mob_height: float, direction: np.ndarray) -> float:
    """Size of a box along a (unit, axis-aligned-ish) direction."""
    return abs(direction[0]) * mob_width + abs(direction[1]) * mob_height


# convenient re-exports for direction constants used by graph code
DIRECTIONS = {"up": UP, "down": DOWN, "left": LEFT, "right": RIGHT}
