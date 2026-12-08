"""manim-git: animated git commit graphs for Manim Community.

Quick start::

    from manim import *
    from manim_git import *

    class Demo(Scene):
        def construct(self):
            graph = GitGraph()
            graph.repo.chain("A", "B")
            self.add(graph.snap())
            self.play(graph.commit("C"))
            self.play(graph.checkout_b("topic", "B"))
            self.play(graph.commit("D"))
            self.play(graph.checkout("main"))
            self.play(graph.merge("topic"))
"""

from . import model
from .graph import GitGraph, GraphTransition
from .layout import Layout, LayoutConfig, compute_layout
from .mobjects import Badge, CommitNode, Connector, Edge, LabelBox, TagLabel
from .model import (
    Commit,
    GitError,
    PushRejected,
    RebaseStep,
    Repo,
    StashEntry,
    Tag,
    WorkTree,
    clone,
    fetch,
    pull,
    push,
)
from .remote import Connection, MultiRepo, RepoBox
from .theme import DARK_THEME, ORIGINAL_THEME, BoxStyle, CommitStyle, Strings, Theme

__version__ = "0.1.0"

__all__ = [
    "DARK_THEME",
    "ORIGINAL_THEME",
    "Badge",
    "BoxStyle",
    "Commit",
    "CommitNode",
    "CommitStyle",
    "Connection",
    "Connector",
    "Edge",
    "GitError",
    "GitGraph",
    "GraphTransition",
    "LabelBox",
    "Layout",
    "LayoutConfig",
    "MultiRepo",
    "PushRejected",
    "RebaseStep",
    "Repo",
    "RepoBox",
    "StashEntry",
    "Strings",
    "Tag",
    "TagLabel",
    "Theme",
    "WorkTree",
    "clone",
    "compute_layout",
    "fetch",
    "model",
    "pull",
    "push",
]
