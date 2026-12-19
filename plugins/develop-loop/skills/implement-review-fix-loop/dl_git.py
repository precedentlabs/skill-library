#!/usr/bin/env python3
"""Git helpers for the develop loop: unit worktrees, size and delta counts, snapshots, integration.

Usage: python3 dl_git.py COMMAND ...

  wt-add UNIT --base REF --root DIR [--prefix fix/] [--repo DIR]
      git worktree add DIR/UNIT -b PREFIXUNIT REF; prints the worktree's absolute path.
  size WORKTREE --base SHA --tests 'PATHSPEC'...
      `git add -N .`, then numstat against SHA; prints `code +A -R · tests +A -R`. Tests are the
      files matching the git pathspecs (quote globs; matched inside WORKTREE); binary rows are ignored.
  snap WORKTREE
      Prints the tree id of the working tree (tracked + untracked non-ignored files), built
      through a temporary copy of the index; the real index is not touched.
  delta WORKTREE TREE
      `git add -N .`, then numstat against TREE; prints `delta N lines (+A -R) in F files`.
  integrate WORKTREE --onto BRANCH [--repo DIR]
      Rebases the worktree's branch onto BRANCH, then fast-forwards BRANCH to it (`merge
      --ff-only` in the worktree that has BRANCH checked out, else `fetch . unit:BRANCH`). A rebase
      that stops is aborted; conflicted files are named.
  wt-rm WORKTREE [--repo DIR]
      Removes the worktree (never forced: uncommitted or untracked files refuse), then deletes its
      branch with `branch -d` (refuses an unmerged branch; the worktree is already gone then).

--repo is the main checkout (default: the current directory). integrate and wt-rm refuse a
worktree that is not on a branch. Files with `dl-probe` in their name are excluded from size, snap
and delta and never added to the index. Exit 0 on success, 1 on a git failure or conflict (git's
stderr is passed through, plus a one-line reason), 2 on a usage error. Standard library only.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

NO_PROBE = ":(exclude,glob)**/*dl-probe*"


class Fail(Exception):
    pass


def git(cwd, *args, env=None, fail=None):
    """Run git in `cwd`; returns stdout. A failure passes git's stderr through and raises Fail(fail or reason)."""
    r = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if r.returncode:
        sys.stderr.write(r.stderr)
        raise Fail(fail or "git %s failed (exit %d)" % (args[0], r.returncode))
    return r.stdout


def git_path(wt, name):
    return os.path.join(wt, git(wt, "rev-parse", "--git-path", name).strip())


def numstat(wt, ref, pathspecs):
    """(added, removed, files) over text files changed between `ref` and the working tree, after `add -N`."""
    git(wt, "add", "-N", "--", ".", NO_PROBE)
    out = git(wt, "diff", "--no-renames", "--numstat", ref, "--", *pathspecs, NO_PROBE)
    rows = [(int(a), int(r)) for a, r, _ in (line.split("\t", 2) for line in out.splitlines()) if a != "-"]
    return sum(a for a, _ in rows), sum(r for _, r in rows), len(rows)


def branch_of(wt):
    """The worktree's branch name; Fail when HEAD is detached."""
    return git(wt, "symbolic-ref", "-q", "HEAD", fail="%s is not on a branch" % wt).strip()[len("refs/heads/"):]


def wt_add(a):
    path = os.path.abspath(os.path.join(a.root, a.unit))
    git(a.repo, "worktree", "add", path, "-b", a.prefix + a.unit, a.base)
    print(path)


def size(a):
    ta, tr, _ = numstat(a.worktree, a.base, a.tests)
    aa, ar, _ = numstat(a.worktree, a.base, ["."])
    print("code +%d -%d \u00b7 tests +%d -%d" % (aa - ta, ar - tr, ta, tr))


def snap(a):
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
        index = git_path(a.worktree, "index")
        if os.path.exists(index):
            shutil.copyfile(index, env["GIT_INDEX_FILE"])
        else:
            git(a.worktree, "read-tree", "HEAD", env=env)
        git(a.worktree, "rm", "-rqf", "--cached", "--ignore-unmatch", "--", ":(glob)**/*dl-probe*", env=env)
        git(a.worktree, "add", "-A", "--", ".", NO_PROBE, env=env)
        print(git(a.worktree, "write-tree", env=env).strip())


def delta(a):
    added, removed, files = numstat(a.worktree, a.tree, ["."])
    print("delta %d lines (+%d -%d) in %d files" % (added + removed, added, removed, files))


def integrate(a):
    unit, onto = branch_of(a.worktree), a.onto.removeprefix("refs/heads/")
    try:
        git(a.worktree, "rebase", "refs/heads/" + onto, fail="rebase of %s onto %s failed" % (unit, onto))
    except Fail as e:
        files = git(a.worktree, "diff", "--name-only", "--diff-filter=U").splitlines()
        if any(os.path.exists(git_path(a.worktree, d)) for d in ("rebase-merge", "rebase-apply")):
            git(a.worktree, "rebase", "--abort")
            e = Fail("%s; rebase aborted" % e)
        raise Fail("%s; conflicting files: %s" % (e, ", ".join(files))) if files else e
    holder = None
    for block in git(a.repo, "worktree", "list", "--porcelain").split("\n\n"):
        lines = block.splitlines()
        if "branch refs/heads/" + onto in lines:
            holder = lines[0][len("worktree "):]
    ref = "refs/heads/" + unit
    if holder:
        git(holder, "merge", "--ff-only", ref)
    else:
        git(a.repo, "fetch", ".", "%s:refs/heads/%s" % (ref, onto))
    print("%s fast-forwarded to %s" % (onto, unit))


def wt_rm(a):
    unit = branch_of(a.worktree)
    git(a.repo, "worktree", "remove", a.worktree)
    git(a.repo, "branch", "-d", unit, fail="worktree removed; branch %s not deleted (unmerged?)" % unit)
    print("removed %s and branch %s" % (a.worktree, unit))


def parser():
    p = argparse.ArgumentParser(
        prog="dl_git.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, repo=True):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        if repo:
            s.add_argument("--repo", default=".", help="main checkout (default: current directory)")
        return s

    s = cmd("wt-add", wt_add)
    s.add_argument("unit")
    s.add_argument("--base", required=True)
    s.add_argument("--root", required=True)
    s.add_argument("--prefix", default="fix/")
    s = cmd("size", size, repo=False)
    s.add_argument("worktree")
    s.add_argument("--base", required=True)
    s.add_argument("--tests", nargs="+", required=True, help="git pathspecs (quote globs; matched inside WORKTREE)")
    s = cmd("snap", snap, repo=False)
    s.add_argument("worktree")
    s = cmd("delta", delta, repo=False)
    s.add_argument("worktree")
    s.add_argument("tree")
    s = cmd("integrate", integrate)
    s.add_argument("worktree")
    s.add_argument("--onto", required=True)
    s = cmd("wt-rm", wt_rm)
    s.add_argument("worktree")
    return p


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    p = parser()
    a = p.parse_args()
    for k in ("repo", "worktree"):
        if hasattr(a, k):
            setattr(a, k, os.path.abspath(getattr(a, k)))
            if not os.path.isdir(getattr(a, k)):
                p.error("%s: no such directory: %s" % (k, getattr(a, k)))
    try:
        a.fn(a)
    except Fail as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
