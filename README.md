# manim-git

[![CI](https://github.com/huesken-org/manim-git/actions/workflows/ci.yml/badge.svg)](https://github.com/huesken-org/manim-git/actions/workflows/ci.yml)
[![Examples](https://github.com/huesken-org/manim-git/actions/workflows/examples.yml/badge.svg)](https://huesken-org.github.io/manim-git/)

Animated git commit graphs for [Manim Community](https://www.manim.community/).

You describe what happens in git terms (`commit`, `checkout -b`, `merge`, `rebase -i`,
`fetch`, `push --force`, …) and get back Manim animations. The library keeps a small
in-memory model of the repository, lays out the commit graph and animates the
difference between two states. It does not decide about pauses, slides or text panels:
every operation just returns an `Animation`, and you play it however you like.

```python
from manim import Scene
from manim_git import GitGraph

class Demo(Scene):
    def construct(self):
        g = GitGraph()                     # vertical; orientation="horizontal" also works
        g.repo.chain("A", "B")             # set up a state without animating...
        self.add(g.snap())                 # ...and show it
        self.play(g.commit("C"))
        self.play(g.checkout_b("topic", "B"))
        self.play(g.commit("D"))
        self.play(g.checkout("main"))
        self.play(g.merge("topic"))
        self.play(g.mark(["C", "D"], "highlight"))
```

## Features

- **Repository model** (`Repo`, no Manim needed): commits, branches, tags, HEAD (attached
  or detached), reflog, staged/unstaged changes, stash, upstream tracking, and revision
  syntax (`HEAD~2`, `M^2`, `main@{1}`, `a..b`).
- **Operations**: commit, branch, checkout/switch, reset (soft/mixed/hard), amend,
  merge (ff / no-ff / ff-only, conflicts, abort/continue), cherry-pick, revert (with `-m`),
  squash, rebase (`--onto`, skipping commits that are already applied), interactive rebase
  (pick/reword/edit/squash/fixup/drop/exec plus label/reset/merge for `--rebase-merges`),
  stash (`--keep-index`, pop/apply/drop) and gc.
- **Step by step**: `rebase_steps` and `rebase_interactive_steps` yield one animation per
  replayed commit.
- **Remotes**: `MultiRepo` shows several repositories in boxes with connections and
  animates `clone`, `fetch`, `pull`, `push`, `--force` and rejected pushes. Commits fly from
  one repository into the other.
- **Layout**: vertical (time goes up) or horizontal (time goes right). The layout is
  incremental, so existing commits stay where they are. The default branch keeps a
  straight lane. Lanes can be fixed per branch pattern (`branch_lanes={"develop": 1,
  "feature/*": 2}`, e.g. for GitFlow) and get optional lane titles. You can also place
  commits by hand or call `relayout()`.
- **Styling**: arrows child→parent, parent→child or none; straight or curved
  ("metro") edges; colours uniform, `by_branch` or a custom function; marks that sit on
  top of the colouring (`highlight`, `selected`, `moved`, `new`, `conflict`, `ours`,
  `theirs`, `base`, `dimmed`, and your own); unreachable commits dimmed, shown or hidden.
- **Themes**: `ORIGINAL_THEME` (light, from the "GIT to the next level" training) and
  `DARK_THEME`. `Theme.replace(...)` changes fonts, colours, marks and every built-in
  text (`Strings`), e.g. for translations. Text uses Pango (`Text`), so LaTeX is not needed.
- **Annotations** that point at commits: `annotate`, `callout`, `brace` and `hull`.
  `point(rev)` gives the coordinates of a commit, for your own mobjects.

## Installation

```bash
pip install manim-git        # or: uv add manim-git
```

Manim needs Cairo, Pango and ffmpeg on the system, see the
[Manim installation guide](https://docs.manim.community/en/stable/installation.html).
On Nix you can build the Python dependencies with
`nix-shell -p pkg-config pango cairo --run 'uv sync'`.

## Concepts

`GitGraph` is a `VGroup` that wraps a `Repo` (`graph.repo`). There are two ways to change it:

1. **Wrapper methods** such as `graph.commit()`, `graph.rebase("main")` or
   `graph.merge("topic", ff=False)` change the model and return the animation.
2. **Change `graph.repo` directly**, as often as you like, then call
   `graph.transition()` to animate everything at once, or `graph.snap()` to jump there
   without animation.

A transition runs in phases: commits disappear or move, new commits and edges appear,
refs move, and finally colours change. Animations are computed when you create them,
so play them in the order you created them.

```python
from manim import RIGHT
from manim_git import MultiRepo, Repo, clone

server = Repo()
server.chain("A", "B")
local = clone(server)
local.commit("C")

mr = MultiRepo()
mr.add_repo("local", local, "Local PC", width=4, height=5)
mr.add_repo("origin", server, "Central Server", width=4, height=5)
mr.arrange_repos(RIGHT)
mr.connect("local", "origin", "origin")
self.add(mr)                       # inside Scene.construct
self.play(mr.push("local", "origin"))
```

## Examples

**[See all examples rendered, with their source](https://huesken-org.github.io/manim-git/)**
(rebuilt on every push to `main`).

`examples/` has 46 scenes, grouped by topic (`basics`, `merging`, `rewriting`,
`remotes`, `stash`, `referencing`, `workflows`, `styles`). Choose the orientation with an
environment variable:

```bash
uv run manim -pql examples/rewriting.py InteractiveRebase
MANIM_GIT_ORIENTATION=horizontal uv run manim -pql examples/remotes.py FetchPullPush
```

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run python scripts/build_gallery.py   # render all examples into site/
```

## License

MIT
