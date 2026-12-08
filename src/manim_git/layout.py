"""Lane/row layout of a commit graph (pure Python, no manim).

A commit gets a *slot* ``(lane, row)``. ``row`` runs along the time axis,
``lane`` across it. The layout is *incremental*: commits that already have a
slot keep it, so adding commits never reshuffles an existing picture.

Orientation only matters when slots are turned into coordinates
(:func:`slot_to_xy`): ``vertical`` puts time bottom → top, ``horizontal`` left → right.
"""

from __future__ import annotations

import fnmatch
import itertools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from .model import Commit, Repo

__all__ = ["Layout", "LayoutConfig", "compute_layout", "lane_axis", "slot_to_xy", "time_axis"]

_EPS = 0.01


@dataclass
class LayoutConfig:
    """Options for automatic layout.

    Args:
        orientation: ``"vertical"`` (bottom → top) or ``"horizontal"`` (left → right).
        lane_order: Order in which new lanes are tried: ``"positive"`` (1, 2, 3, …),
            ``"negative"`` (-1, -2, …) or ``"alternate"`` (1, -1, 2, -2, …).
        row_mode: ``"generation"`` (row = longest path from a root, side branches
            sit next to their siblings) or ``"order"`` (row = creation order, every
            commit gets its own row like ``git log --graph``).
        branch_lanes: Fixed lanes per branch name pattern (``{"main": 0,
            "develop": 1, "feature/*": 2}``), matched against the branch a commit
            was created on.
        row_spacing, lane_spacing: Distance between rows / lanes in scene units
            (before any scaling of the graph).
        trunk: Branch whose first-parent chain is kept in one straight lane:
            other commits do not take a lane the trunk still needs. ``"auto"``
            uses the repository's default branch (falling back to ``HEAD``),
            ``None`` disables this.
    """

    orientation: str = "vertical"
    lane_order: str = "positive"
    row_mode: str = "generation"
    branch_lanes: Mapping[str, int] = field(default_factory=dict)
    row_spacing: float = 1.0
    lane_spacing: float = 1.0
    trunk: str | None = "auto"

    def __post_init__(self) -> None:
        if self.orientation not in ("vertical", "horizontal"):
            raise ValueError(f"orientation must be 'vertical' or 'horizontal', not {self.orientation!r}")
        if self.lane_order not in ("positive", "negative", "alternate"):
            raise ValueError(f"unknown lane_order {self.lane_order!r}")
        if self.row_mode not in ("generation", "order"):
            raise ValueError(f"unknown row_mode {self.row_mode!r}")


@dataclass
class Layout:
    """Slots of all placed commits plus lane occupancy (for further placement)."""

    slots: dict[str, tuple[int, float]] = field(default_factory=dict)
    #: lane -> list of (lo, hi, owner commit id)
    spans: dict[int, list[tuple[float, float, str]]] = field(default_factory=dict)

    def copy(self) -> Layout:
        return Layout(dict(self.slots), {k: list(v) for k, v in self.spans.items()})

    def forget(self, commit_id: str) -> None:
        """Remove a commit's slot and the lane space it occupied."""
        self.slots.pop(commit_id, None)
        for lane in self.spans:
            self.spans[lane] = [sp for sp in self.spans[lane] if sp[2] != commit_id]

    def lane(self, commit_id: str) -> int:
        return self.slots[commit_id][0]

    def row(self, commit_id: str) -> float:
        return self.slots[commit_id][1]

    def occupy(self, lane: int, lo: float, hi: float, owner: str = "") -> None:
        if hi < lo:
            lo, hi = hi, lo
        self.spans.setdefault(lane, []).append((lo, hi, owner))

    def is_free(self, lane: int, lo: float, hi: float) -> bool:
        return all(hi < a or lo > b for a, b, _ in self.spans.get(lane, []))

    def max_row(self) -> float:
        return max((r for _, r in self.slots.values()), default=-1)


def _lane_candidates(order: str) -> Iterable[int]:
    n = 1
    while True:
        if order == "positive":
            yield n
        elif order == "negative":
            yield -n
        else:
            yield n
            yield -n
        n += 1


def compute_layout(
    repo: Repo,
    previous: Layout | None = None,
    config: LayoutConfig | None = None,
    overrides: Mapping[str, tuple[int | None, float | None]] | None = None,
    commits: Iterable[str] | None = None,
) -> Layout:
    """Place all commits of ``repo`` that do not have a slot in ``previous`` yet.

    Args:
        overrides: ``commit id -> (lane, row)``; ``None`` entries mean "automatic".
        commits: Restrict to these commit ids (in repo order); default all.
    """
    config = config or LayoutConfig()
    overrides = overrides or {}
    layout = previous.copy() if previous else Layout()
    wanted = set(commits) if commits is not None else set(repo.commits)
    # commits that disappeared (deleted or hidden) free their space
    for cid in [c for c in layout.slots if c not in wanted or c not in repo.commits]:
        layout.forget(cid)

    trunk_next = _trunk_next(repo, config.trunk)
    for cid, commit in repo.commits.items():
        if cid not in wanted:
            continue
        if cid in layout.slots:
            # explicit override changed after placement
            ov = overrides.get(cid)
            if ov is not None:
                lane, row = layout.slots[cid]
                layout.slots[cid] = (ov[0] if ov[0] is not None else lane, ov[1] if ov[1] is not None else row)
            continue
        _place(repo, commit, layout, config, overrides.get(cid, (None, None)), trunk_next)
    return layout


def _trunk_next(repo: Repo, trunk: str | None) -> dict[str, str]:
    """``parent -> child`` along the trunk's first-parent chain."""
    if trunk is None:
        return {}
    if trunk == "auto":
        tip = repo.branches.get(getattr(repo, "default_branch", "main")) or repo.head
    else:
        tip = repo.branches.get(trunk)
    if tip is None:
        return {}
    chain = repo.first_parent_chain(tip)
    return {parent: child for child, parent in itertools.pairwise(chain)}


def _place(
    repo: Repo, commit: Commit, layout: Layout, config: LayoutConfig, ov: tuple, trunk_next: Mapping[str, str]
) -> None:
    parents = [p for p in commit.parents if p in layout.slots]
    ov_lane, ov_row = ov
    # ---- row
    if ov_row is not None:
        row = float(ov_row)
    elif commit.row is not None:
        row = float(commit.row)
    elif config.row_mode == "order":
        row = layout.max_row() + 1
    else:
        row = max((layout.row(p) for p in parents), default=-1) + 1

    # ---- lane
    lane: int | None = ov_lane if ov_lane is not None else commit.lane
    if lane is None and commit.branch is not None:
        for pattern, fixed in config.branch_lanes.items():
            if fnmatch.fnmatchcase(commit.branch, pattern):
                lane = fixed
                break
    if lane is None:
        # lanes reserved for branch patterns are not used by other branches
        reserved = set(config.branch_lanes.values())
        candidates = (c for c in _lane_candidates(config.lane_order) if c not in reserved)
        if parents:
            p = parents[0]
            plane, prow = layout.slots[p]
            # the parent's lane is still needed by the trunk's next commit
            trunk_child = trunk_next.get(p)
            needed = trunk_child is not None and trunk_child != commit.id and trunk_child not in layout.slots
            if plane not in reserved and not needed and layout.is_free(plane, prow + _EPS, row):
                lane = plane
            else:
                lane = next(c for c in candidates if layout.is_free(c, prow + _EPS, row))
        else:
            if 0 not in reserved and layout.is_free(0, row - 0.5, row + 0.5):
                lane = 0
            else:
                lane = next(c for c in candidates if layout.is_free(c, row - 0.5, row + 0.5))

    layout.slots[commit.id] = (lane, row)
    # ---- occupancy
    cid = commit.id
    if parents:
        plane, prow = layout.slots[parents[0]]
        if plane == lane:
            layout.occupy(lane, prow, row, cid)
        else:
            layout.occupy(lane, prow + _EPS, row, cid)
        for q in parents[1:]:
            qlane, qrow = layout.slots[q]
            if qlane != lane:
                layout.occupy(qlane, qrow, row - _EPS, cid)
    else:
        layout.occupy(lane, row, row, cid)


def time_axis(orientation: str) -> tuple[float, float]:
    """Unit vector (x, y) pointing in the direction of time."""
    return (0.0, 1.0) if orientation == "vertical" else (1.0, 0.0)


def lane_axis(orientation: str) -> tuple[float, float]:
    """Unit vector (x, y) pointing towards increasing lane numbers."""
    return (1.0, 0.0) if orientation == "vertical" else (0.0, -1.0)


def slot_to_xy(lane: float, row: float, config: LayoutConfig) -> tuple[float, float]:
    tx, ty = time_axis(config.orientation)
    lx, ly = lane_axis(config.orientation)
    r = row * config.row_spacing
    ln = lane * config.lane_spacing
    return (tx * r + lx * ln, ty * r + ly * ln)
