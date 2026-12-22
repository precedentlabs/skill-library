#!/usr/bin/env python3
"""Tests for plugins/develop-loop/skills/implement-review-fix-loop/dl_git.py.

Usage: python3 scripts/test_dl_git.py

Each test builds a temporary git repo and runs the script as a subprocess. Standard library only.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins/develop-loop/skills/implement-review-fix-loop/dl_git.py"
LINES = "".join("line %d\n" % i for i in range(1, 6))
# the console default encoding, as on a Windows console without UTF-8 mode
ENV = dict({k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}, PYTHONUTF8="0")


def git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, "git %s: %s" % (" ".join(args), r.stderr)
    return r.stdout.strip()


class DlGit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            git(self.repo, "config", k, v)
        self.write(self.repo, "src/a.py", LINES)
        self.write(self.repo, "tests/t.py", LINES)
        self.commit(self.repo, "base")
        self.base = git(self.repo, "rev-parse", "HEAD")

    @staticmethod
    def write(base, rel, text):
        p = Path(base) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    @staticmethod
    def commit(cwd, msg):
        git(cwd, "add", "-A")
        git(cwd, "commit", "-q", "-m", msg)

    def run_dl(self, *args):
        r = subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            cwd=self.repo, env=ENV, capture_output=True, text=True, encoding="utf-8",
        )
        return r.returncode, r.stdout.strip(), r.stderr

    def wt_add(self, unit, base="main"):
        code, out, err = self.run_dl("wt-add", unit, "--base", base, "--root", self.root / "wts", "--repo", self.repo)
        self.assertEqual(code, 0, err)
        return Path(out)

    def unit_commit(self, unit, rel, text):
        wt = self.wt_add(unit)
        self.write(wt, rel, text)
        self.commit(wt, unit)
        return wt

    def test_wt_add_creates_worktree_and_branch_at_base(self):
        self.write(self.repo, "src/b.py", "x\n")
        self.commit(self.repo, "later")
        wt = self.wt_add("u1", base=self.base)
        self.assertEqual(wt.resolve(), (self.root / "wts" / "u1").resolve())
        self.assertTrue((wt / "src/a.py").is_file())
        self.assertFalse((wt / "src/b.py").exists())
        self.assertEqual(git(wt, "rev-parse", "--abbrev-ref", "HEAD"), "fix/u1")
        self.assertEqual(git(self.repo, "rev-parse", "fix/u1"), self.base)

    def test_size_splits_code_and_tests(self):
        wt = self.wt_add("u1")
        self.write(wt, "src/a.py", "line 1\nnew 2\nnew 3\nline 4\nline 5\n")  # +2 -2
        self.write(wt, "src/new.py", "a\nb\nc\n")  # untracked, +3
        self.write(wt, "tests/t.py", LINES + "more\n")  # +1
        self.write(wt, "tests/new_test.py", "a\nb\n")  # untracked, +2
        self.write(wt, "src/x.dl-probe.py", "p\n" * 9)  # excluded
        self.write(wt, "tests/dl-probe-case.py", "p\n" * 9)  # excluded
        self.write(wt, "dl-probe-top.py", "p\n" * 9)  # excluded
        (wt / "src/blob.bin").write_bytes(b"\x00\x01\x02" * 50)  # binary, ignored
        code, out, err = self.run_dl("size", wt, "--base", self.base, "--tests", "tests/")
        self.assertEqual((code, out), (0, "code +5 -2 \u00b7 tests +3 -0"), err)
        self.assertNotIn("dl-probe", git(wt, "ls-files"))  # probes never enter the real index

    def test_size_accepts_several_pathspecs(self):
        wt = self.wt_add("u1")
        self.write(wt, "tests/n.py", "a\n")
        self.write(wt, "tests/data.txt", "a\nb\nc\nd\n")  # not matched by the glob
        self.write(wt, "docs/d.md", "a\nb\n")
        self.write(wt, "src/c.py", "a\nb\nc\n")
        code, out, err = self.run_dl("size", wt, "--base", self.base, "--tests", "tests/*.py", "docs/")
        self.assertEqual((code, out), (0, "code +7 -0 \u00b7 tests +3 -0"), err)

    def test_snap_then_delta_counts_only_post_snap_lines(self):
        wt = self.wt_add("u1")
        self.write(wt, "src/a.py", LINES + "one\n")
        self.write(wt, "src/new.py", "a\nb\n")
        self.write(wt, "src/p.dl-probe.py", "p\n")
        before = git(wt, "status", "--porcelain")
        index = Path(wt, git(wt, "rev-parse", "--git-path", "index"))
        index_bytes = index.read_bytes() if index.exists() else None
        code, tree, err = self.run_dl("snap", wt)
        self.assertEqual(code, 0, err)
        self.assertEqual(git(wt, "status", "--porcelain"), before)  # untracked files still untracked
        self.assertEqual(index.read_bytes() if index.exists() else None, index_bytes)
        names = git(wt, "ls-tree", "-r", "--name-only", tree).splitlines()
        self.assertEqual(sorted(names), ["src/a.py", "src/new.py", "tests/t.py"])

        self.write(wt, "src/a.py", LINES + "one\ntwo\n")  # +1
        self.write(wt, "src/new.py", "a\nc\n")  # +1 -1
        self.write(wt, "src/later.py", "x\ny\nz\n")  # untracked, +3
        self.write(wt, "src/q.dl-probe.py", "p\n" * 7)
        code, out, err = self.run_dl("delta", wt, tree)
        self.assertEqual((code, out), (0, "delta 6 lines (+5 -1) in 3 files"), err)
        self.assertNotIn("dl-probe", git(wt, "ls-files"))

    def test_snap_keeps_tracked_ignored_files_and_modes(self):
        self.write(self.repo, ".gitignore", "*.log\n")
        self.write(self.repo, "keep.log", "a\nb\n")
        self.write(self.repo, "run.sh", "echo\n")
        git(self.repo, "add", "-f", ".gitignore", "keep.log", "run.sh")
        git(self.repo, "update-index", "--chmod=+x", "run.sh")
        git(self.repo, "commit", "-q", "-m", "ignored and executable")
        wt = self.wt_add("u1")
        code, tree, err = self.run_dl("snap", wt)
        self.assertEqual(code, 0, err)
        self.assertEqual(tree, git(wt, "rev-parse", "HEAD^{tree}"))
        raw = subprocess.run([sys.executable, str(SCRIPT), "snap", str(wt)], env=ENV, capture_output=True).stdout
        self.assertEqual(raw, tree.encode() + b"\n")  # LF only: shells capture it without a trailing \r
        self.assertEqual(self.run_dl("delta", wt, tree)[1], "delta 0 lines (+0 -0) in 0 files")
        self.write(wt, "x.dl-probe.py", "p\n")
        git(wt, "add", "x.dl-probe.py")  # a probe staged in the real index stays out of the snap
        self.write(wt, "x.dl-probe.py", "edited after staging\n")
        self.assertEqual(self.run_dl("snap", wt)[1:], (tree, ""))
        # no real index (yet): seeded from HEAD instead
        Path(wt, git(wt, "rev-parse", "--git-path", "index")).unlink()
        self.assertEqual(self.run_dl("snap", wt)[1:], (tree, ""))

    def test_integrate_fast_forwards_two_units_in_turn(self):
        wt1 = self.unit_commit("u1", "src/one.py", "1\n")
        wt2 = self.unit_commit("u2", "src/two.py", "2\n")
        code, _, err = self.run_dl("integrate", wt1, "--onto", "main", "--repo", self.repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(git(self.repo, "rev-parse", "main"), git(wt1, "rev-parse", "HEAD"))
        code, _, err = self.run_dl("integrate", wt2, "--onto", "main", "--repo", self.repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(git(self.repo, "rev-parse", "main"), git(wt2, "rev-parse", "HEAD"))
        self.assertEqual(git(self.repo, "rev-list", "--merges", "--count", "main"), "0")
        self.assertEqual(git(self.repo, "log", "--format=%s", "main").splitlines(), ["u2", "u1", "base"])
        # checked-out branch: its working tree moved with it
        self.assertTrue((self.repo / "src/one.py").is_file() and (self.repo / "src/two.py").is_file())

    def test_integrate_updates_branch_not_checked_out(self):
        wt = self.unit_commit("u1", "src/one.py", "1\n")
        git(self.repo, "switch", "-q", "-c", "other")
        code, _, err = self.run_dl("integrate", wt, "--onto", "main", "--repo", self.repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(git(self.repo, "rev-parse", "main"), git(wt, "rev-parse", "HEAD"))
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD"), "other")

    def test_integrate_onto_branch_shadowed_by_tag_and_full_ref(self):
        wt1 = self.unit_commit("u1", "src/one.py", "1\n")
        wt2 = self.unit_commit("u2", "src/two.py", "2\n")
        git(self.repo, "tag", "main", self.base)
        self.write(self.repo, "src/m.py", "m\n")
        self.commit(self.repo, "main moves")
        moved = git(self.repo, "rev-parse", "refs/heads/main")
        code, _, err = self.run_dl("integrate", wt1, "--onto", "main", "--repo", self.repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(git(wt1, "rev-parse", "HEAD~1"), moved)
        code, _, err = self.run_dl("integrate", wt2, "--onto", "refs/heads/main", "--repo", self.repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/main"), git(wt2, "rev-parse", "HEAD"))
        self.assertEqual(git(self.repo, "for-each-ref", "refs/heads/refs"), "")

    def test_integrate_into_branch_checked_out_in_another_worktree(self):
        wt = self.unit_commit("u1", "src/one.py", "1\n")
        git(self.repo, "switch", "-q", "-c", "other")
        holder = self.root / "holder"
        git(self.repo, "worktree", "add", "-q", str(holder), "main")
        code, _, err = self.run_dl("integrate", wt, "--onto", "main", "--repo", self.repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(git(holder, "rev-parse", "HEAD"), git(wt, "rev-parse", "HEAD"))
        self.assertTrue((holder / "src/one.py").is_file())
        self.assertEqual(git(holder, "status", "--porcelain"), "")

    def test_integrate_and_wt_rm_refuse_detached_worktree(self):
        wt = self.root / "detached"
        git(self.repo, "worktree", "add", "-q", "--detach", str(wt), "main")
        self.write(wt, "src/one.py", "1\n")
        self.commit(wt, "unit work")
        head = git(wt, "rev-parse", "HEAD")
        for extra in (("integrate", "--onto", "main"), ("wt-rm",)):
            code, _, err = self.run_dl(extra[0], wt, *extra[1:], "--repo", self.repo)
            self.assertEqual(code, 1, extra)
            self.assertIn("not on a branch", err)
        self.assertEqual(git(self.repo, "rev-parse", "main"), self.base)
        self.assertEqual(git(wt, "rev-parse", "HEAD"), head)

    def test_integrate_aborts_rebase_stopped_without_conflict(self):
        wt = self.wt_add("u1")
        self.write(wt, "n.py", "n\n")
        self.commit(wt, "add n")
        git(wt, "rm", "-q", "n.py")
        git(wt, "commit", "-q", "-m", "drop n")
        head = git(wt, "rev-parse", "HEAD")
        self.write(wt, "n.py", "untracked\n")  # replaying "add n" would overwrite it
        self.write(self.repo, "m.py", "m\n")
        self.commit(self.repo, "main moves")
        code, _, err = self.run_dl("integrate", wt, "--onto", "main", "--repo", self.repo)
        self.assertEqual(code, 1)
        self.assertIn("rebase aborted", err)
        self.assertEqual(git(wt, "rev-parse", "--abbrev-ref", "HEAD"), "fix/u1")
        self.assertEqual(git(wt, "rev-parse", "HEAD"), head)
        self.assertEqual((wt / "n.py").read_text(), "untracked\n")

    def test_integrate_conflict_exits_1_and_leaves_unit_branch(self):
        wt1 = self.unit_commit("u1", "src/a b.py", "mine 1\n")
        wt2 = self.unit_commit("u2", "src/a b.py", "theirs 1\n")
        self.assertEqual(self.run_dl("integrate", wt1, "--onto", "main", "--repo", self.repo)[0], 0)
        main, unit = git(self.repo, "rev-parse", "main"), git(wt2, "rev-parse", "fix/u2")
        code, _, err = self.run_dl("integrate", wt2, "--onto", "main", "--repo", self.repo)
        self.assertEqual(code, 1)
        self.assertIn("conflicting files: src/a b.py", err)
        self.assertEqual(git(wt2, "rev-parse", "fix/u2"), unit)
        self.assertEqual(git(wt2, "rev-parse", "--abbrev-ref", "HEAD"), "fix/u2")  # rebase aborted
        self.assertEqual(git(wt2, "status", "--porcelain"), "")
        self.assertEqual(git(self.repo, "rev-parse", "main"), main)

    def test_wt_rm_removes_worktree_and_merged_branch(self):
        wt = self.unit_commit("u1", "src/one.py", "1\n")
        self.assertEqual(self.run_dl("integrate", wt, "--onto", "main", "--repo", self.repo)[0], 0)
        code, _, err = self.run_dl("wt-rm", wt, "--repo", self.repo)
        self.assertEqual(code, 0, err)
        self.assertFalse(wt.exists())
        self.assertEqual(git(self.repo, "branch", "--list", "fix/u1"), "")

    def test_wt_rm_refuses_unmerged_branch(self):
        wt = self.unit_commit("u1", "src/one.py", "1\n")
        code, _, err = self.run_dl("wt-rm", wt, "--repo", self.repo)
        self.assertEqual(code, 1)
        self.assertIn("unmerged", err)
        self.assertFalse(wt.exists())  # worktree already removed
        self.assertNotEqual(git(self.repo, "branch", "--list", "fix/u1"), "")

    def test_wt_rm_keeps_worktree_with_uncommitted_files(self):
        for unit, rel in (("u1", "src/untracked.py"), ("u2", "src/a.py")):
            wt = self.unit_commit(unit, "src/one.py", "1\n")
            self.write(wt, rel, "uncommitted\n")
            code, _, err = self.run_dl("wt-rm", wt, "--repo", self.repo)
            self.assertEqual(code, 1, unit)
            self.assertEqual((wt / rel).read_text(), "uncommitted\n")
            self.assertNotEqual(git(self.repo, "branch", "--list", "fix/" + unit), "")

    def test_usage_error_exits_2(self):
        self.assertEqual(self.run_dl("size")[0], 2)
        self.assertEqual(self.run_dl("snap", self.root / "missing")[0], 2)
        self.assertEqual(self.run_dl("integrate", self.repo, "--onto", "main", "--repo", self.root / "missing")[0], 2)

    def test_help_shows_command_usage(self):
        code, out, _ = self.run_dl("-h")
        self.assertEqual(code, 0)
        self.assertIn("wt-rm WORKTREE", out)
        self.assertIn("quote globs", out)


if __name__ == "__main__":
    unittest.main()
