"""Shared helpers for the example scenes.

Every example renders in vertical or horizontal layout, chosen by the
environment variable ``MANIM_GIT_ORIENTATION`` (default ``vertical``)::

    MANIM_GIT_ORIENTATION=horizontal uv run manim -pql examples/basics.py LinearHistory
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from manim import DOWN, LEFT, UP, Animation, FadeIn, FadeTransform, Scene, Text

sys.path.insert(0, str(Path(__file__).parent))

from manim_git import ORIGINAL_THEME, GitGraph, Repo, Theme

ORIENTATION = os.environ.get("MANIM_GIT_ORIENTATION", "vertical")
VERTICAL = ORIENTATION == "vertical"


class GitScene(Scene):
    """Scene with the theme background and helpers for a single graph."""

    theme: Theme = ORIGINAL_THEME

    def setup(self) -> None:
        self.camera.background_color = self.theme.background

    def make_graph(self, repo: Repo | None = None, *, shift=None, **kwargs) -> GitGraph:
        """A graph whose first commit sits at the start of the frame (bottom / left)."""
        if shift is None:
            shift = DOWN * 2.6 if VERTICAL else LEFT * 4.5
        kwargs.setdefault("orientation", ORIENTATION)
        kwargs.setdefault("theme", self.theme)
        graph = GitGraph(repo, origin=shift, **kwargs)
        self.add(graph)
        return graph

    def title(self, text: str) -> Text:
        t = Text(text, font_size=30, color=self.theme.text_color).to_edge(UP, buff=0.3)
        self.add(t)
        return t

    def caption(self, text: str) -> Text:
        """Small caption at the bottom (stand-in for the command panel the integration provides)."""
        t = Text(text, font_size=22, color=self.theme.text_color).to_edge(DOWN, buff=0.25)
        return t

    def say(self, text: str) -> Animation:
        """Animation that shows/replaces the caption."""
        new = self.caption(text)
        old = getattr(self, "_caption", None)
        self._caption = new
        return FadeIn(new) if old is None else FadeTransform(old, new)
