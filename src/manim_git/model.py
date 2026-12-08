"""Pure-Python git model (no manim imports).

The model is intentionally small: it knows commits, refs, HEAD, a simplified
working tree / stash and a reflog. It implements the git operations needed to
*explain* git (commit, merge, rebase, reset, …) with git-like semantics, but it
never stores file contents.

Commit ids are short human-readable strings (``"A"``, ``"E'"``, ``"-C"``) that
double as the label shown in a graph.
"""

from __future__ import annotations

import copy
import itertools
import re
import string
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace

__all__ = [
    "Commit",
    "GitError",
    "PushRejected",
    "RebaseStep",
    "Repo",
    "StashEntry",
    "Tag",
    "WorkTree",
    "clone",
    "fetch",
    "pull",
    "push",
]


class GitError(Exception):
    """Raised when an operation is not possible (like git would refuse it)."""


class PushRejected(GitError):
    """Raised by :func:`push` for a non-fast-forward update without ``force``."""


@dataclass(frozen=True)
class Commit:
    """An immutable commit.

    Attributes:
        id: Unique id inside a repository; also the default label.
        parents: Parent commit ids, first parent first.
        label: Optional display text (defaults to ``id``).
        message, author, date: Optional metadata (for info boxes).
        change: Identity of the *change* (patch). Copies made by rebase or
            cherry-pick share the change of the original. Defaults to ``id``.
        branch: Branch that was checked out when the commit was created. Used
            as a hint for lane assignment and colouring.
        lane, row: Optional layout hints.
        meta: Free-form extra data.
    """

    id: str
    parents: tuple[str, ...] = ()
    label: str | None = None
    message: str | None = None
    author: str | None = None
    date: str | None = None
    change: str | None = None
    branch: str | None = None
    lane: int | None = None
    row: float | None = None
    meta: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def text(self) -> str:
        return self.label if self.label is not None else self.id

    @property
    def change_id(self) -> str:
        return self.change if self.change is not None else self.id

    @property
    def is_merge(self) -> bool:
        return len(self.parents) > 1


@dataclass
class Tag:
    target: str
    message: str | None = None
    author: str | None = None
    date: str | None = None

    @property
    def annotated(self) -> bool:
        return self.message is not None


@dataclass
class WorkTree:
    """Simplified working tree state. ``True`` or a custom label string."""

    staged: bool | str = False
    unstaged: bool | str = False

    @property
    def clean(self) -> bool:
        return not self.staged and not self.unstaged


@dataclass
class StashEntry:
    base: str
    staged: bool | str = False
    unstaged: bool | str = False


@dataclass
class RebaseStep:
    """One step reported by :meth:`Repo.rebase_steps` / :meth:`Repo.rebase_interactive_steps`.

    ``action`` is one of ``start``, ``pick``, ``reuse``, ``skip``, ``reword``,
    ``edit``, ``squash``, ``fixup``, ``drop``, ``exec``, ``label``, ``reset``,
    ``merge``, ``finish``.
    """

    action: str
    old: str | None = None
    new: str | None = None
    todo_index: int | None = None


_REV_SUFFIX = re.compile(r"(~\d*|\^\d*|@\{\d+\})+")
_REV_TOKEN = re.compile(r"~(\d*)|\^(\d*)|@\{(\d+)\}")


def _auto_ids() -> Iterator[str]:
    letters = string.ascii_uppercase
    yield from letters
    for n in itertools.count(2):
        for combo in itertools.product(letters, repeat=n):
            yield "".join(combo)


class Repo:
    """A git repository model.

    Args:
        name: Optional name (e.g. ``"origin"``), purely informational.
        default_branch: Branch HEAD points to in a fresh repository.
    """

    def __init__(self, name: str | None = None, default_branch: str = "main") -> None:
        self.name = name
        self.commits: dict[str, Commit] = {}
        self.branches: dict[str, str] = {}
        self.remote_branches: dict[str, str] = {}
        self.tags: dict[str, Tag] = {}
        #: Free-form named markers shown like refs (e.g. rebase ``label`` names).
        self.markers: dict[str, str] = {}
        self.default_branch = default_branch
        self.head_branch: str | None = default_branch
        self.head_commit: str | None = None  # only used when detached
        self.upstream: dict[str, str] = {}
        self.reflog: dict[str, list[str]] = {}
        self.worktree = WorkTree()
        self.stashes: list[StashEntry] = []
        self.pending_merge: str | None = None
        self._used_ids: set[str] = set()

    # ------------------------------------------------------------------ basics
    def copy(self) -> Repo:
        return copy.deepcopy(self)

    def __contains__(self, commit_id: str) -> bool:
        return commit_id in self.commits

    def __getitem__(self, commit_id: str) -> Commit:
        return self.commits[commit_id]

    @property
    def head(self) -> str | None:
        """Commit id HEAD points to (``None`` on an unborn branch)."""
        if self.head_branch is not None:
            return self.branches.get(self.head_branch)
        return self.head_commit

    @property
    def detached(self) -> bool:
        return self.head_branch is None

    def next_id(self) -> str:
        for cid in _auto_ids():
            if cid not in self.commits and cid not in self._used_ids:
                return cid
        raise AssertionError("unreachable")

    def derive_id(self, commit_id: str, suffix: str = "'") -> str:
        """Id for a rewritten copy of ``commit_id`` (``E`` -> ``E'`` -> ``E''``)."""
        new = commit_id + suffix
        while new in self.commits or new in self._used_ids:
            new += suffix
        return new

    def add_commit(self, commit: Commit) -> Commit:
        """Low-level: add a commit object without touching any ref."""
        if commit.id in self.commits:
            raise GitError(f"commit {commit.id!r} already exists")
        for p in commit.parents:
            if p not in self.commits:
                raise GitError(f"parent {p!r} of {commit.id!r} does not exist")
        self.commits[commit.id] = commit
        self._used_ids.add(commit.id)
        return commit

    def remove_commit(self, commit_id: str) -> None:
        """Low-level: remove a commit (refs pointing to it are removed too)."""
        if any(commit_id in c.parents for c in self.commits.values()):
            raise GitError(f"commit {commit_id!r} still has children")
        del self.commits[commit_id]
        for d in (self.branches, self.remote_branches, self.markers):
            for k in [k for k, v in d.items() if v == commit_id]:
                del d[k]
        for k in [k for k, t in self.tags.items() if t.target == commit_id]:
            del self.tags[k]
        if self.head_commit == commit_id:
            self.head_commit = None

    def _log(self, ref: str, commit_id: str) -> None:
        self.reflog.setdefault(ref, []).insert(0, commit_id)

    def _set_ref(self, kind: dict[str, str], name: str, commit_id: str) -> None:
        kind[name] = commit_id
        self._log(name, commit_id)

    def _move_head(self, commit_id: str) -> None:
        """Advance HEAD (and the checked-out branch) to ``commit_id``."""
        if self.head_branch is not None:
            self._set_ref(self.branches, self.head_branch, commit_id)
        else:
            self.head_commit = commit_id
        self._log("HEAD", commit_id)

    # -------------------------------------------------------------- resolving
    def _resolve_name(self, name: str) -> str | None:
        if name == "HEAD":
            return self.head
        for d in (self.branches, self.remote_branches, self.markers):
            if name in d:
                return d[name]
        if name in self.tags:
            return self.tags[name].target
        if name in self.commits:
            return name
        return None

    def resolve(self, rev: str | Commit) -> str:
        """Resolve a revision to a commit id.

        Supports commit ids, branches, remote branches (``origin/main``), tags,
        markers, ``HEAD`` and the suffixes ``~n``, ``^n`` and ``@{n}``.
        """
        if isinstance(rev, Commit):
            return rev.id
        direct = self._resolve_name(rev)
        if direct is not None:
            return direct
        for i in range(1, len(rev)):
            base, suffix = rev[:i], rev[i:]
            if not _REV_SUFFIX.fullmatch(suffix):
                continue
            current = self._resolve_name(base)
            if current is None:
                continue
            for m in _REV_TOKEN.finditer(suffix):
                tilde, caret, at = m.groups()
                if tilde is not None:
                    for _ in range(int(tilde or 1)):
                        current = self._parent(current, 1, rev)
                elif caret is not None:
                    n = int(caret) if caret else 1
                    if n:
                        current = self._parent(current, n, rev)
                else:
                    log = self.reflog.get("HEAD" if base == "HEAD" else base, [])
                    n = int(at)
                    if n >= len(log):
                        raise GitError(f"log for {base!r} only has {len(log)} entries")
                    current = log[n]
            return current
        raise GitError(f"unknown revision {rev!r}")

    def _parent(self, commit_id: str, n: int, rev: str) -> str:
        parents = self.commits[commit_id].parents
        if len(parents) < n:
            raise GitError(f"{rev!r}: commit {commit_id!r} has no parent {n}")
        return parents[n - 1]

    # ----------------------------------------------------------- reachability
    def ancestors(self, rev: str, include_self: bool = True) -> set[str]:
        start = self.resolve(rev)
        seen: set[str] = set()
        stack = [start] if include_self else list(self.commits[start].parents)
        while stack:
            c = stack.pop()
            if c in seen:
                continue
            seen.add(c)
            stack.extend(self.commits[c].parents)
        return seen

    def is_ancestor(self, ancestor: str, descendant: str) -> bool:
        a = self.resolve(ancestor)
        return a in self.ancestors(descendant)

    def merge_base(self, a: str, b: str) -> str | None:
        common = self.ancestors(a) & self.ancestors(b)
        if not common:
            return None
        best = [c for c in common if not any(c in self.ancestors(o, False) for o in common)]
        order = list(self.commits)
        return max(best, key=order.index)

    def ref_tips(self) -> set[str]:
        tips = set(self.branches.values()) | set(self.remote_branches.values())
        tips |= set(self.markers.values()) | {t.target for t in self.tags.values()}
        tips |= {s.base for s in self.stashes}
        if self.head is not None:
            tips.add(self.head)
        if self.pending_merge is not None:
            tips.add(self.pending_merge)
        return tips

    def reachable(self) -> set[str]:
        """All commits reachable from any ref, HEAD, stash or pending merge."""
        out: set[str] = set()
        for tip in self.ref_tips():
            out |= self.ancestors(tip)
        return out

    def unreachable(self) -> set[str]:
        return set(self.commits) - self.reachable()

    def gc(self) -> list[str]:
        """Remove unreachable commits. Returns the removed ids."""
        dead = [c for c in self.commits if c in self.unreachable()]
        for cid in dead:
            del self.commits[cid]
        return dead

    def range(self, exclude: str, include: str) -> list[str]:
        """Commits reachable from ``include`` but not from ``exclude`` (``exclude..include``)."""
        keep = self.ancestors(include) - self.ancestors(exclude)
        return [c for c in self.commits if c in keep]

    def first_parent_chain(self, rev: str = "HEAD") -> list[str]:
        out = []
        cur: str | None = self.resolve(rev)
        while cur is not None:
            out.append(cur)
            parents = self.commits[cur].parents
            cur = parents[0] if parents else None
        return out

    # ------------------------------------------------------------- operations
    def commit(
        self,
        id: str | None = None,
        *,
        label: str | None = None,
        message: str | None = None,
        parents: Sequence[str] | None = None,
        lane: int | None = None,
        row: float | None = None,
        change: str | None = None,
        **meta,
    ) -> Commit:
        """Create a commit on HEAD (``git commit``)."""
        if parents is None:
            parents = (self.head,) if self.head is not None else ()
        else:
            parents = tuple(self.resolve(p) for p in parents)
        commit = Commit(
            id=id or self.next_id(),
            parents=tuple(parents),
            label=label,
            message=message,
            author=meta.pop("author", None),
            date=meta.pop("date", None),
            change=change,
            branch=self.head_branch,
            lane=lane,
            row=row,
            meta=meta,
        )
        self.add_commit(commit)
        self._move_head(commit.id)
        self.worktree.staged = False
        return commit

    def chain(self, *ids: str, **kwargs) -> list[Commit]:
        """Create several commits in a row: ``repo.chain("A", "B", "C")``."""
        return [self.commit(i, **kwargs) for i in ids]

    def branch(self, name: str, at: str = "HEAD", *, force: bool = False) -> None:
        if name in self.branches and not force:
            raise GitError(f"a branch named {name!r} already exists")
        self._set_ref(self.branches, name, self.resolve(at))

    def delete_branch(self, name: str, *, force: bool = True) -> None:
        if name not in self.branches:
            raise GitError(f"branch {name!r} not found")
        if name == self.head_branch:
            raise GitError(f"cannot delete branch {name!r} checked out")
        if not force and self.head is not None and not self.is_ancestor(self.branches[name], self.head):
            raise GitError(f"the branch {name!r} is not fully merged")
        del self.branches[name]
        self.upstream.pop(name, None)

    def rename_branch(self, old: str, new: str) -> None:
        self.branches[new] = self.branches.pop(old)
        if self.head_branch == old:
            self.head_branch = new

    def checkout(self, target: str) -> None:
        """``git checkout``/``git switch``: attach HEAD to a branch or detach it."""
        if target in self.branches:
            self.head_branch, self.head_commit = target, None
        else:
            tracking = [r for r in self.remote_branches if r.split("/", 1)[-1] == target]
            if len(tracking) == 1 and target not in self.commits and target not in self.tags:
                self.checkout_b(target, tracking[0], track=True)
                return
            commit_id = self.resolve(target)
            self.head_branch, self.head_commit = None, commit_id
        self._log("HEAD", self.head)  # type: ignore[arg-type]

    switch = checkout

    def checkout_b(self, name: str, at: str = "HEAD", *, track: bool = False) -> None:
        """``git checkout -b name [at]``.

        On an unborn ``HEAD`` (empty repository) this just switches to the new,
        still unborn branch, like ``git switch -c`` does.
        """
        if at == "HEAD" and self.head is None and self.head_branch is not None:
            if name in self.branches:
                raise GitError(f"a branch named {name!r} already exists")
            self.head_branch = name
            return
        self.branch(name, at)
        if track:
            self.upstream[name] = at
        self.checkout(name)

    def detach(self, at: str = "HEAD") -> None:
        self.head_commit = self.resolve(at)
        self.head_branch = None

    def tag(self, name: str, at: str = "HEAD", *, message: str | None = None, **meta) -> None:
        if name in self.tags:
            raise GitError(f"tag {name!r} already exists")
        self.tags[name] = Tag(self.resolve(at), message, meta.get("author"), meta.get("date"))

    def delete_tag(self, name: str) -> None:
        del self.tags[name]

    def marker(self, name: str, at: str = "HEAD") -> None:
        """Add/move a free-form marker label (e.g. ``"add_ending@{1}"``)."""
        self.markers[name] = self.resolve(at)

    def remove_marker(self, name: str) -> None:
        del self.markers[name]

    def reset(self, target: str, mode: str = "mixed") -> None:
        """``git reset --soft|--mixed|--hard <target>``."""
        if mode not in ("soft", "mixed", "hard"):
            raise ValueError(f"unknown reset mode {mode!r}")
        new = self.resolve(target)
        moved = new != self.head
        self._move_head(new)
        if mode == "hard":
            self.worktree = WorkTree()
        elif moved and mode == "soft":
            self.worktree.staged = True
        elif moved:
            self.worktree.unstaged = True
            self.worktree.staged = False

    def amend(self, id: str | None = None, *, message: str | None = None, label: str | None = None, **meta) -> Commit:
        """``git commit --amend``: replace HEAD commit by a new one with the same parents."""
        old = self.commits[self._require_head()]
        new = replace(
            old,
            id=id or self.derive_id(old.id),
            label=label,
            message=message if message is not None else old.message,
            change=None,
            branch=self.head_branch or old.branch,
            lane=None,
            row=None,
            meta={**old.meta, **meta},
        )
        self.add_commit(new)
        self._move_head(new.id)
        self.worktree.staged = False
        return new

    def merge(
        self,
        rev: str,
        *,
        id: str | None = None,
        ff: bool | str = True,
        message: str | None = None,
        conflict: bool = False,
        label: str | None = None,
        **meta,
    ) -> Commit | None:
        """``git merge``. Returns the merge commit, or ``None`` for fast-forward / up to date.

        Args:
            ff: ``True`` (default, fast-forward if possible), ``False``
                (``--no-ff``) or ``"only"`` (``--ff-only``).
            conflict: Simulate a conflict: the merge commit is created but stays
                *pending* until :meth:`merge_continue` (or :meth:`merge_abort`).
        """
        ours = self._require_head()
        theirs = self.resolve(rev)
        if self.is_ancestor(theirs, ours):
            return None
        if ff is not False and self.is_ancestor(ours, theirs):
            self._move_head(theirs)
            return None
        if ff == "only":
            raise GitError("Not possible to fast-forward, aborting.")
        commit = Commit(
            id=id or self.next_id(),
            parents=(ours, theirs),
            label=label,
            message=message or f"Merge {rev}",
            change=None,
            branch=self.head_branch,
            meta=meta,
        )
        self.add_commit(commit)
        if conflict:
            self.pending_merge = commit.id
        else:
            self._move_head(commit.id)
        return commit

    def merge_continue(self) -> None:
        if self.pending_merge is None:
            raise GitError("there is no merge in progress")
        self._move_head(self.pending_merge)
        self.pending_merge = None

    def merge_abort(self) -> None:
        if self.pending_merge is None:
            raise GitError("there is no merge to abort")
        pending, self.pending_merge = self.pending_merge, None
        del self.commits[pending]

    def cherry_pick(self, rev: str, *, id: str | None = None, label: str | None = None) -> Commit:
        src = self.commits[self.resolve(rev)]
        new = Commit(
            id=id or self.derive_id(src.id),
            parents=(self._require_head(),),
            label=label,
            message=src.message,
            author=src.author,
            change=src.change_id,
            branch=self.head_branch,
            meta=dict(src.meta),
        )
        self.add_commit(new)
        self._move_head(new.id)
        return new

    def revert(
        self, rev: str, *, id: str | None = None, mainline: int | None = None, label: str | None = None
    ) -> Commit:
        """``git revert [-m mainline] <rev>``: new commit undoing ``rev``."""
        src = self.commits[self.resolve(rev)]
        if src.is_merge and mainline is None:
            raise GitError(f"commit {src.id} is a merge but no -m option was given.")
        base = "-" + src.id
        taken = base in self.commits or base in self._used_ids
        new_id = id or (self.derive_id(base) if taken else base)
        new = Commit(
            id=new_id,
            parents=(self._require_head(),),
            label=label,
            message=f'Revert "{src.message or src.id}"',
            branch=self.head_branch,
            meta={"reverts": src.id, "mainline": mainline},
        )
        self.add_commit(new)
        self._move_head(new.id)
        return new

    def squash(
        self, count: int, *, id: str | None = None, message: str | None = None, label: str | None = None
    ) -> Commit:
        """Combine the last ``count`` commits on HEAD into one (like ``reset --soft HEAD~n && commit``)."""
        chain = self.first_parent_chain()
        if count < 1 or count > len(chain):
            raise GitError(f"cannot squash {count} commits")
        squashed = chain[:count]
        oldest = self.commits[squashed[-1]]
        new = Commit(
            id=id or self.next_id(),
            parents=oldest.parents,
            label=label,
            message=message,
            change="+".join(self.commits[c].change_id for c in reversed(squashed)),
            branch=self.head_branch,
            meta={"squashed": list(reversed(squashed))},
        )
        self.add_commit(new)
        self._move_head(new.id)
        return new

    # ------------------------------------------------------------------ rebase
    def rebase(
        self, upstream: str, branch: str | None = None, *, onto: str | None = None, **kwargs
    ) -> dict[str, str | None]:
        """``git rebase [--onto onto] upstream [branch]``.

        Returns a mapping ``old id -> new id`` (``None`` for skipped commits).
        """
        mapping: dict[str, str | None] = {}
        for step in self.rebase_steps(upstream, branch, onto=onto, **kwargs):
            if step.old is not None and step.action in ("pick", "reuse", "skip", "reword", "edit"):
                mapping[step.old] = step.new
        return mapping

    def rebase_todo(self, upstream: str, branch: str | None = None) -> list[tuple[str, str]]:
        """The default todo list git would generate (merges are dropped)."""
        tip = self.resolve(branch) if branch else self._require_head()
        todo = self.range(self.resolve(upstream), tip)
        return [("pick", c) for c in todo if not self.commits[c].is_merge]

    def rebase_steps(
        self,
        upstream: str,
        branch: str | None = None,
        *,
        onto: str | None = None,
        ids: dict[str, str] | None = None,
        skip_applied: bool = True,
        lane: int | None = None,
    ) -> Iterator[RebaseStep]:
        """Like :meth:`rebase`, but yields after every step (HEAD walks detached)."""
        if branch is not None:
            self.checkout(branch)
        todo = self.rebase_todo(upstream)
        yield from self.rebase_interactive_steps(onto or upstream, todo, ids=ids, skip_applied=skip_applied, lane=lane)

    def rebase_interactive(self, onto: str, todo: Iterable[tuple], **kwargs) -> dict[str, str | None]:
        mapping: dict[str, str | None] = {}
        for step in self.rebase_interactive_steps(onto, todo, **kwargs):
            if step.old is not None:
                mapping[step.old] = step.new
        return mapping

    def rebase_interactive_steps(
        self,
        onto: str,
        todo: Iterable[tuple],
        *,
        ids: dict[str, str] | None = None,
        skip_applied: bool = False,
        lane: int | None = None,
        keep_labels: bool = False,
    ) -> Iterator[RebaseStep]:
        """Execute a rebase todo list step by step.

        ``todo`` items are tuples: ``("pick", c)``, ``("reword", c[, message])``,
        ``("edit", c)``, ``("squash", c)``, ``("fixup", c)``, ``("drop", c)``,
        ``("exec", cmd)``, ``("label", name)``, ``("reset", label_or_rev)``,
        ``("merge", original_merge_or_None, label)``.

        ``ids`` maps original commit ids (or squash/merge results keyed by the
        commit being squashed/merged) to the id of the new commit.
        """
        ids = dict(ids or {})
        orig_branch = self.head_branch
        start = self.resolve(onto)
        self.head_branch, self.head_commit = None, start
        self._log("HEAD", start)
        created_labels: list[str] = []
        yield RebaseStep("start", new=start)

        def new_id(old: str) -> str:
            return ids.get(old) or self.derive_id(old)

        def new_commit(src: Commit, cid: str, parents: tuple[str, ...], **changes) -> Commit:
            c = replace(
                src,
                id=cid,
                parents=parents,
                label=changes.pop("label", None),
                change=changes.pop("change", src.change_id),
                branch=orig_branch or src.branch,
                lane=lane,
                row=None,
                meta={**src.meta, "rewritten_from": src.id},
            )
            c = replace(c, **changes)
            self.add_commit(c)
            self._move_head(c.id)
            return c

        for index, item in enumerate(todo):
            action, *args = item
            head = self.head
            assert head is not None
            if action in ("pick", "reword", "edit"):
                src = self.commits[self.resolve(args[0])]
                if (
                    action == "pick"
                    and skip_applied
                    and src.change_id in {self.commits[a].change_id for a in self.ancestors(head)}
                ):
                    yield RebaseStep("skip", src.id, None, index)
                    continue
                if action != "reword" and src.parents[:1] == (head,):
                    self._move_head(src.id)
                    yield RebaseStep("reuse" if action == "pick" else action, src.id, src.id, index)
                    continue
                extra = {}
                if action == "reword" and len(args) > 1:
                    extra["message"] = args[1]
                c = new_commit(src, new_id(src.id), (head,), **extra)
                yield RebaseStep(action, src.id, c.id, index)
            elif action in ("squash", "fixup"):
                src = self.commits[self.resolve(args[0])]
                prev = self.commits[head]
                cid = ids.get(src.id) or self.next_id()
                c = new_commit(
                    prev,
                    cid,
                    prev.parents,
                    change=prev.change_id + "+" + src.change_id,
                    message=prev.message if action == "fixup" else src.message or prev.message,
                )
                yield RebaseStep(action, src.id, c.id, index)
            elif action == "drop":
                yield RebaseStep("drop", self.resolve(args[0]), None, index)
            elif action == "exec":
                yield RebaseStep("exec", None, None, index)
            elif action == "label":
                self.markers[args[0]] = head
                created_labels.append(args[0])
                yield RebaseStep("label", None, head, index)
            elif action == "reset":
                target = self.resolve(args[0])
                self.head_commit = target
                self._log("HEAD", target)
                yield RebaseStep("reset", None, target, index)
            elif action == "merge":
                orig, other = args[0], args[1]
                theirs = self.resolve(other)
                src = self.commits[self.resolve(orig)] if orig else Commit(id=f"merge-{other}")
                cid = ids.get(src.id) or (self.derive_id(src.id) if orig else self.next_id())
                c = new_commit(src, cid, (head, theirs), change=None, message=src.message or f"Merge {other}")
                yield RebaseStep("merge", orig, c.id, index)
            else:
                raise GitError(f"unknown todo action {action!r}")

        if not keep_labels:
            for name in created_labels:
                self.markers.pop(name, None)
        final = self.head
        assert final is not None
        if orig_branch is not None:
            self._set_ref(self.branches, orig_branch, final)
            self.head_branch, self.head_commit = orig_branch, None
        yield RebaseStep("finish", None, final)

    # ------------------------------------------------------- worktree / stash
    def modify(self, *, staged: bool | str | None = None, unstaged: bool | str | None = None) -> None:
        """Set the (simplified) working tree state."""
        if staged is not None:
            self.worktree.staged = staged
        if unstaged is not None:
            self.worktree.unstaged = unstaged

    def stage(self) -> None:
        """``git add``: unstaged changes become staged."""
        if self.worktree.unstaged:
            self.worktree.staged = self.worktree.unstaged if isinstance(self.worktree.unstaged, str) else True
            self.worktree.unstaged = False

    def discard(self) -> None:
        self.worktree = WorkTree()

    def stash(self, *, keep_index: bool = False) -> StashEntry:
        if self.worktree.clean:
            raise GitError("No local changes to save")
        entry = StashEntry(self._require_head(), self.worktree.staged, self.worktree.unstaged)
        self.stashes.insert(0, entry)
        self.worktree = WorkTree(staged=self.worktree.staged if keep_index else False)
        return entry

    def stash_apply(self, index: int = 0, *, drop: bool = False, index_too: bool = False) -> None:
        entry = self.stashes[index]
        if index_too:
            self.worktree.staged = self.worktree.staged or entry.staged
            self.worktree.unstaged = self.worktree.unstaged or entry.unstaged
        else:
            # without --index everything comes back as unstaged
            self.worktree.unstaged = self.worktree.unstaged or entry.unstaged or entry.staged
        if drop:
            del self.stashes[index]

    def stash_pop(self, index: int = 0, *, index_too: bool = False) -> None:
        self.stash_apply(index, drop=True, index_too=index_too)

    def stash_drop(self, index: int = 0) -> None:
        del self.stashes[index]

    # ----------------------------------------------------------------- helpers
    def _require_head(self) -> str:
        if self.head is None:
            raise GitError("HEAD does not point to a commit yet")
        return self.head

    def __repr__(self) -> str:
        head = f"HEAD->{self.head_branch}" if self.head_branch else f"HEAD@{self.head_commit}"
        return f"<Repo {self.name or ''} commits={list(self.commits)} branches={self.branches} {head}>"


# --------------------------------------------------------------------- remotes
def _copy_commits(src: Repo, dst: Repo, tips: Iterable[str]) -> list[str]:
    needed: set[str] = set()
    for t in tips:
        needed |= src.ancestors(t)
    new = [c for c in src.commits if c in needed and c not in dst.commits]
    for cid in new:
        dst.add_commit(src.commits[cid])
    return new


def clone(remote: Repo, name: str = "origin", *, repo_name: str | None = None) -> Repo:
    """``git clone``: new repository with ``name/*`` remote branches and a local default branch."""
    local = Repo(repo_name, default_branch=remote.head_branch or "main")
    fetch(local, remote, name)
    branch = remote.head_branch
    if branch and branch in remote.branches:
        local.branch(branch, f"{name}/{branch}")
        local.upstream[branch] = f"{name}/{branch}"
        local.checkout(branch)
    return local


def fetch(local: Repo, remote: Repo, name: str = "origin", *, prune: bool = False, tags: bool = True) -> list[str]:
    """``git fetch``: copy missing commits and update ``name/*``. Returns new commit ids."""
    tips = list(remote.branches.values())
    if tags:
        tips += [t.target for t in remote.tags.values()]
    new = _copy_commits(remote, local, tips)
    for b, target in remote.branches.items():
        if local.remote_branches.get(f"{name}/{b}") != target:
            local._set_ref(local.remote_branches, f"{name}/{b}", target)
    if prune:
        for rb in [r for r in local.remote_branches if r.startswith(name + "/")]:
            if rb.split("/", 1)[1] not in remote.branches:
                del local.remote_branches[rb]
    if tags:
        for t, tag in remote.tags.items():
            local.tags.setdefault(t, copy.copy(tag))
    return new


def push(
    local: Repo,
    remote: Repo,
    branch: str | None = None,
    name: str = "origin",
    *,
    remote_branch: str | None = None,
    force: bool = False,
    set_upstream: bool = False,
    delete: bool = False,
) -> list[str]:
    """``git push``. Returns the commit ids copied to the remote.

    Raises:
        GitError: no upstream configured (and no explicit target / ``set_upstream``).
        PushRejected: non-fast-forward without ``force``.
    """
    branch = branch or local.head_branch
    if branch is None:
        raise GitError("You are not currently on a branch.")
    if remote_branch is None:
        up = local.upstream.get(branch)
        if up is not None and up.startswith(name + "/"):
            remote_branch = up.split("/", 1)[1]
        elif set_upstream or delete:
            remote_branch = branch
        else:
            raise GitError(f"The current branch {branch} has no upstream branch.")
    if delete:
        remote.branches.pop(remote_branch, None)
        local.remote_branches.pop(f"{name}/{remote_branch}", None)
        return []
    tip = local.branches[branch]
    current = remote.branches.get(remote_branch)
    if current is not None and not force and (current not in local.commits or not local.is_ancestor(current, tip)):
        raise PushRejected(
            f"! [rejected] {branch} -> {remote_branch} (non-fast-forward): "
            "Updates were rejected because the tip of your current branch is behind its remote counterpart."
        )
    new = _copy_commits(local, remote, [tip])
    remote._set_ref(remote.branches, remote_branch, tip)
    local._set_ref(local.remote_branches, f"{name}/{remote_branch}", tip)
    if set_upstream:
        local.upstream[branch] = f"{name}/{remote_branch}"
    return new


def pull(
    local: Repo,
    remote: Repo,
    name: str = "origin",
    *,
    rebase: bool = False,
    **merge_kwargs,
) -> Commit | None:
    """``git pull``: fetch, then merge (or rebase onto) the upstream of the current branch."""
    fetch(local, remote, name)
    branch = local.head_branch
    if branch is None:
        raise GitError("You are not currently on a branch.")
    upstream = local.upstream.get(branch, f"{name}/{branch}")
    if upstream not in local.remote_branches:
        raise GitError(f"There is no tracking information for the current branch {branch}.")
    if rebase:
        local.rebase(upstream)
        return None
    return local.merge(upstream, **merge_kwargs)
