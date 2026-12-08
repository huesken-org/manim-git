from manim_git.layout import LayoutConfig, compute_layout, slot_to_xy
from manim_git.model import Repo


def test_linear_history_single_lane():
    r = Repo()
    r.chain("A", "B", "C")
    lay = compute_layout(r)
    assert lay.slots == {"A": (0, 0), "B": (0, 1), "C": (0, 2)}


def test_side_branch_gets_new_lane_next_to_sibling():
    r = Repo()
    r.chain("A", "B", "C", "D")
    r.checkout_b("topic", "B")
    r.chain("E", "F")
    lay = compute_layout(r)
    assert lay.slots["E"] == (1, 2)
    assert lay.slots["F"] == (1, 3)


def test_merge_row_after_both_parents():
    r = Repo()
    r.chain("A", "B")
    r.checkout_b("topic", "A")
    r.chain("C", "D", "E")
    r.checkout("main")
    r.merge("topic", id="M")
    lay = compute_layout(r)
    assert lay.slots["M"] == (0, 4)


def test_layout_is_incremental_and_stable():
    r = Repo()
    r.chain("A", "B", "C")
    first = compute_layout(r)
    r.checkout_b("x", "A")
    r.commit("D")
    second = compute_layout(r, first)
    for cid in "ABC":
        assert second.slots[cid] == first.slots[cid]
    assert second.slots["D"][0] != 0


def test_lane_reuse_when_free():
    r = Repo()
    r.chain("A", "B", "C", "D", "E", "F")
    r.checkout_b("t1", "A")
    r.commit("X")  # lane 1 rows 1
    r.checkout_b("t2", "D")
    r.commit("Y")  # lane 1 again, row 4
    lay = compute_layout(r)
    assert lay.slots["X"][0] == 1
    assert lay.slots["Y"][0] == 1


def test_overlapping_branches_get_different_lanes():
    r = Repo()
    r.chain("A", "B", "C", "D")
    r.checkout_b("t1", "A")
    r.chain("X1", "X2", "X3")
    r.checkout_b("t2", "B")
    r.commit("Y")
    lay = compute_layout(r)
    assert lay.slots["X1"][0] == 1
    assert lay.slots["Y"][0] == 2


def test_alternate_lane_order():
    r = Repo()
    r.chain("A", "B", "C")
    r.checkout_b("t1", "A")
    r.commit("X")
    r.checkout_b("t2", "A")
    r.commit("Y")
    lay = compute_layout(r, config=LayoutConfig(lane_order="alternate"))
    assert {lay.slots["X"][0], lay.slots["Y"][0]} == {1, -1}


def test_branch_lanes_and_overrides():
    r = Repo()
    r.commit("A")
    r.checkout_b("develop")
    r.commit("B")
    r.checkout_b("feature/x")
    r.commit("C")
    cfg = LayoutConfig(branch_lanes={"develop": 1, "feature/*": 2})
    lay = compute_layout(r, config=cfg, overrides={"A": (None, 5)})
    assert lay.slots["B"][0] == 1
    assert lay.slots["C"][0] == 2
    assert lay.slots["A"] == (0, 5)


def test_row_mode_order():
    r = Repo()
    r.chain("A", "B")
    r.checkout_b("t", "A")
    r.commit("C")
    lay = compute_layout(r, config=LayoutConfig(row_mode="order"))
    assert lay.slots["C"][1] == 2


def test_orientation_mapping():
    v = LayoutConfig(orientation="vertical", row_spacing=1, lane_spacing=2)
    h = LayoutConfig(orientation="horizontal", row_spacing=1, lane_spacing=2)
    assert slot_to_xy(1, 3, v) == (2, 3)
    assert slot_to_xy(1, 3, h) == (3, -2)


def test_trunk_keeps_its_lane():
    r = Repo()
    r.commit("A")
    r.checkout_b("topic")
    r.chain("B", "C")  # created first, but not on main's first-parent chain
    r.checkout("main")
    r.merge("topic", ff=False, id="M")
    lay = compute_layout(r)
    assert lay.lane("A") == lay.lane("M") == 0
    assert lay.lane("B") == lay.lane("C") == 1
    no_trunk = compute_layout(r, config=LayoutConfig(trunk=None))
    assert no_trunk.lane("B") == 0
