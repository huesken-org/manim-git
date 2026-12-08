"""Themes: colours, sizes, fonts and all built-in strings."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from typing import Any

__all__ = [
    "DARK_THEME",
    "ORIGINAL_THEME",
    "BoxStyle",
    "CommitStyle",
    "Strings",
    "Theme",
    "readable_text_color",
]


def _hex_to_rgb(color: str) -> tuple[float, float, float]:
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def readable_text_color(fill: str, dark: str = "#000000", light: str = "#FFFFFF") -> str:
    """Black or white text, whichever is more readable on ``fill``."""
    try:
        r, g, b = _hex_to_rgb(fill)
    except ValueError:
        return dark
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return dark if luminance > 0.55 else light


@dataclass(frozen=True)
class CommitStyle:
    """Look of a commit node. ``None`` means "inherit" when used as an override."""

    fill_color: str | None = None
    fill_opacity: float | None = None
    stroke_color: str | None = None
    stroke_width: float | None = None
    text_color: str | None = None
    #: Global opacity multiplier (used for dimmed / unreachable commits).
    opacity: float | None = None
    #: Radius multiplier.
    scale: float | None = None

    def merged(self, other: CommitStyle | dict | None) -> CommitStyle:
        """Return a copy with all non-``None`` values of ``other`` applied."""
        if other is None:
            return self
        if isinstance(other, dict):
            other = CommitStyle(**other)
        values = {f.name: getattr(other, f.name) for f in fields(other) if getattr(other, f.name) is not None}
        return replace(self, **values)


@dataclass(frozen=True)
class BoxStyle:
    """Look of a label box (branch, tag, HEAD, badge, repo container, …)."""

    fill_color: str = "#FFFFFF"
    fill_opacity: float = 1.0
    stroke_color: str = "#000000"
    stroke_width: float = 2.0
    text_color: str = "#000000"
    corner_radius: float = 0.06
    font_size: float = 18
    padding: float = 0.08
    #: ``None`` uses the theme's monospace font for refs, sans font otherwise.
    font: str | None = None

    def merged(self, **kwargs: Any) -> BoxStyle:
        return replace(self, **{k: v for k, v in kwargs.items() if v is not None})


@dataclass(frozen=True)
class Strings:
    """All built-in texts. Replace (e.g. ``Strings(head="KOPF")``) to translate or rename."""

    head: str = "HEAD"
    detached: str = "HEAD (detached)"
    staged: str = "staged changes"
    unstaged: str = "unstaged changes"
    #: ``{index}`` is replaced by the stash index.
    stash: str = "stash@{{{index}}}"
    local_repo: str = "Local PC"
    remote_repo: str = "Central Server"
    colleague_repo: str = "Your colleague"
    fetch: str = "fetch"
    pull: str = "pull"
    push: str = "push"
    force_push: str = "force push"
    rejected: str = "rejected"
    conflict: str = "conflict"
    unreachable: str = "not reachable"


@dataclass(frozen=True)
class Theme:
    """A complete visual theme. Derive variants with :meth:`replace`."""

    name: str = "original"
    background: str = "#FFFFFF"
    #: Comma-separated fallback lists; the first installed font is used.
    font: str = "Calibri, Carlito, Open Sans, DejaVu Sans"
    mono_font: str = "Consolas, DejaVu Sans Mono, JetBrains Mono, Liberation Mono, Monospace"
    text_color: str = "#000000"

    # commits
    commit_radius: float = 0.28
    commit_font_size: float = 22
    commit: CommitStyle = CommitStyle(
        fill_color="#FFFFFF",
        fill_opacity=1.0,
        stroke_color="#000000",
        stroke_width=2.5,
        text_color="#000000",
        opacity=1.0,
        scale=1.0,
    )
    #: Overrides applied for marks (``graph.mark(..., "highlight")``).
    marks: dict[str, CommitStyle] = field(
        default_factory=lambda: {
            "highlight": CommitStyle(stroke_color="#EC5F64", stroke_width=6),
            "selected": CommitStyle(fill_color="#2E247A", stroke_color="#2E247A", text_color="#FFFFFF"),
            "moved": CommitStyle(fill_color="#FFC000", stroke_color="#000000"),
            "new": CommitStyle(fill_color="#6DAA2D", text_color="#FFFFFF"),
            "conflict": CommitStyle(fill_color="#FFFFFF", stroke_color="#EC5F64", stroke_width=5, opacity=0.8),
            "ours": CommitStyle(fill_color="#EC5F64", text_color="#FFFFFF"),
            "theirs": CommitStyle(fill_color="#6DAA2D", text_color="#FFFFFF"),
            "base": CommitStyle(fill_color="#FFC000"),
            "dimmed": CommitStyle(opacity=0.3),
            "unreachable": CommitStyle(opacity=0.3),
        }
    )
    #: Colours for ``colors="by_branch"`` (assigned in order of appearance).
    branch_palette: tuple[str, ...] = ("#2E247A", "#EC5F64", "#6DAA2D", "#FFC000", "#3A8FB7", "#9B59B6", "#E67E22")

    # edges
    edge_color: str = "#000000"
    edge_width: float = 2.5
    #: ``"child_to_parent"`` (git-correct), ``"parent_to_child"`` (time flow) or ``"none"``.
    arrows: str = "child_to_parent"
    #: ``"straight"`` or ``"curved"`` (lane changes as smooth curves, metro style).
    edge_style: str = "straight"
    tip_length: float = 0.16

    # labels
    branch: BoxStyle = BoxStyle()
    remote_branch: BoxStyle = BoxStyle(fill_color="#F2F2F2", stroke_color="#7F7F7F", text_color="#404040")
    head: BoxStyle = BoxStyle(fill_color="#EC5F64", stroke_color="#2E247A", text_color="#FFFFFF")
    tag: BoxStyle = BoxStyle(fill_color="#FFFFFF", stroke_color="#FFC000", stroke_width=3)
    marker: BoxStyle = BoxStyle(fill_color="#FFFFFF", stroke_color="#2E247A", text_color="#2E247A", corner_radius=0.0)
    badge: BoxStyle = BoxStyle(
        fill_color="#FFF2CC", stroke_color="#BF9000", text_color="#000000", font_size=15, corner_radius=0.04
    )
    stash: BoxStyle = BoxStyle(
        fill_color="#E2F0D9", stroke_color="#6DAA2D", text_color="#000000", font_size=15, corner_radius=0.04
    )
    callout: BoxStyle = BoxStyle(
        fill_color="#FFFFFF", stroke_color="#2E247A", text_color="#000000", font_size=16, padding=0.12
    )
    lane_title: BoxStyle = BoxStyle(fill_opacity=0.0, stroke_width=0.0, text_color="#2E247A", font_size=20)
    #: Repository container (used by :class:`~manim_git.RepoBox`).
    container: BoxStyle = BoxStyle(
        fill_color="#FFFFFF",
        fill_opacity=0.0,
        stroke_color="#2E247A",
        stroke_width=2.5,
        corner_radius=0.2,
        text_color="#2E247A",
        font_size=22,
        padding=0.3,
    )
    connection_color: str = "#2E247A"
    danger_color: str = "#C00000"
    #: Draw a small arrow from the first label to its commit.
    ref_connector: bool = True
    label_gap: float = 0.14

    # layout defaults
    row_spacing: float = 0.95
    lane_spacing: float = 1.0

    #: Replace ASCII ``'`` in commit labels by this (e.g. ``"′"``); ``None`` keeps it.
    prime: str | None = None
    strings: Strings = Strings()

    def replace(self, **kwargs: Any) -> Theme:
        """Copy of the theme with some values replaced.

        ``strings`` and ``marks`` may be given as dicts and are *merged*.
        """
        if isinstance(kwargs.get("strings"), dict):
            kwargs["strings"] = replace(self.strings, **kwargs["strings"])
        if isinstance(kwargs.get("marks"), dict):
            marks = dict(self.marks)
            for k, v in kwargs["marks"].items():
                marks[k] = v if isinstance(v, CommitStyle) else CommitStyle(**v)
            kwargs["marks"] = marks
        return replace(self, **kwargs)

    def commit_text(self, text: str) -> str:
        return text.replace("'", self.prime).replace("‘", self.prime) if self.prime else text


#: Look of the original training deck: white background, black outlined commits,
#: coral HEAD (#EC5F64) with indigo outline (#2E247A), amber tags.
ORIGINAL_THEME = Theme()

DARK_THEME = ORIGINAL_THEME.replace(
    name="dark",
    background="#1E1E2E",
    text_color="#FFFFFF",
    commit=CommitStyle(
        fill_color="#2B2B40",
        fill_opacity=1.0,
        stroke_color="#FFFFFF",
        stroke_width=2.5,
        text_color="#FFFFFF",
        opacity=1.0,
        scale=1.0,
    ),
    edge_color="#CCCCCC",
    branch=BoxStyle(fill_color="#2B2B40", stroke_color="#FFFFFF", text_color="#FFFFFF"),
    remote_branch=BoxStyle(fill_color="#1E1E2E", stroke_color="#888888", text_color="#BBBBBB"),
    tag=BoxStyle(fill_color="#2B2B40", stroke_color="#FFC000", text_color="#FFFFFF", stroke_width=3),
    marker=BoxStyle(fill_color="#1E1E2E", stroke_color="#8C84D6", text_color="#C8C3F0", corner_radius=0.0),
    callout=BoxStyle(fill_color="#2B2B40", stroke_color="#8C84D6", text_color="#FFFFFF", font_size=16, padding=0.12),
    lane_title=BoxStyle(fill_opacity=0.0, stroke_width=0.0, text_color="#C8C3F0", font_size=20),
    container=BoxStyle(
        fill_opacity=0.0,
        stroke_color="#8C84D6",
        stroke_width=2.5,
        corner_radius=0.2,
        text_color="#C8C3F0",
        font_size=22,
        padding=0.3,
    ),
    connection_color="#C8C3F0",
    danger_color="#FF6B6B",
)
