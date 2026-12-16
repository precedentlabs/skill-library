#!/usr/bin/env python3
"""Tests for plugins/develop-loop/skills/task-decomposition/plan_check.py.

Usage: python3 scripts/test_plan_check.py

Each test writes a plan and the repo files it references into a temporary directory and
runs the checker as a subprocess. Standard library only.
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECKER = Path(__file__).resolve().parent.parent / "plugins/develop-loop/skills/task-decomposition/plan_check.py"
HEADER = "# Plan: demo\nDecision record: none \u00b7 Base: main@abc123 \u00b7 Test pathspec: tests/\nShared files: none\n"


def card(cid, deps="none", touches="`src/a.rs`", skip=()):
    """One valid card (6 lines); `skip` drops bullets by name, touches=None drops the Touches part."""
    depends = "- **Depends** %s" % deps + ("" if touches is None else " \u00b7 **Touches** " + touches)
    bullets = {
        "Depends": depends,
        "Do": "- **Do** change it",
        "Tests": "- **Tests** assert it",
        "Done when": "- **Done when** `make test` green",
        "Tier": "- **Tier** Light \u00b7 **Size** +10 / +5",
    }
    lines = ["#### %s \u00b7 Title %s" % (cid, cid)] + [v for k, v in bullets.items() if k not in skip]
    return "\n".join(lines)


class PlanCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)

    def run_plan(self, *cards, files=("src/a.rs",), body=None, header=HEADER):
        for f in files:
            (self.repo / f).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / f).write_text("")
        plan = self.repo / "x.plan.md"
        plan.write_text(header + "\n" + ("\n\n".join(cards) if body is None else body) + "\n", encoding="utf-8")
        r = subprocess.run(
            [sys.executable, str(CHECKER), str(plan), "--repo", str(self.repo)],
            capture_output=True, text=True, encoding="utf-8",
        )
        return r.returncode, r.stdout.splitlines()

    def test_valid_plan(self):
        code, out = self.run_plan(
            card("S01", touches="`src/a.rs`"),
            card("S02", "S01", "`src/b.rs` (new)"),
            card("S03", "S01", "`src/c.rs` (new)"),
            card("S04", "S02, S03", "`src/d.rs` (new)"),
        )
        self.assertEqual(code, 0)
        self.assertEqual(out, [
            "plan: 4 steps \u00b7 3 waves \u00b7 critical path S01\u2192S02\u2192S04",
            "W1 S01", "W2 S02 S03", "W3 S04",
            "cards header 1-3 \u00b7 S01 5-10 \u00b7 S02 12-17 \u00b7 S03 19-24 \u00b7 S04 26-31",
        ])

    def test_unknown_dep(self):
        code, out = self.run_plan(card("S01", "S99"))
        self.assertEqual(code, 1)
        self.assertEqual(out[0], "error S01: depends on unknown S99")
        self.assertFalse([l for l in out if l.startswith(("plan:", "W1"))])

    def test_cycle(self):
        code, out = self.run_plan(card("S01", "S02", "`src/a.rs`"), card("S02", "S01", "`src/b.rs` (new)"))
        self.assertEqual(code, 1)
        self.assertIn("error S01 S02 S01: dependency cycle", out)
        code, out = self.run_plan(card("S01", "S01"))
        self.assertEqual(code, 1)
        self.assertIn("error S01 S01: dependency cycle", out)

    def test_duplicate_id(self):
        code, out = self.run_plan(card("S01"), card("S01", touches="`src/b.rs` (new)"))
        self.assertEqual(code, 1)
        self.assertIn("error S01: duplicate id", out)
        self.assertFalse([l for l in out if l.startswith("plan:")])

    def test_missing_bullet(self):
        code, out = self.run_plan(card("S01", skip=("Tests",)))
        self.assertEqual(code, 1)
        self.assertEqual(out[0], "error S01: missing bullet Tests")
        self.assertIn("plan: 1 steps \u00b7 1 waves \u00b7 critical path S01", out)

    def test_missing_touches(self):
        code, out = self.run_plan(card("S01", touches=None))
        self.assertEqual(code, 1)
        self.assertEqual(out[0], "error S01: missing Touches")

    def test_new_by_transitive_dep_ok(self):
        code, out = self.run_plan(
            card("S01", touches="`src/n.rs` (new)"),
            card("S02", "S01", "`src/m.rs` (new)"),
            card("S03", "S02", "`src/n.rs`"),
        )
        self.assertEqual((code, [l for l in out if l.startswith("error")]), (0, []))

    def test_new_by_non_dependency(self):
        code, out = self.run_plan(card("S01", touches="`src/n.rs` (new)"), card("S02", touches="`src/n.rs`"))
        self.assertEqual(code, 1)
        self.assertIn("error S02: `src/n.rs` is created by S01, which S02 does not depend on", out)

    def test_missing_without_creator(self):
        code, out = self.run_plan(card("S01", touches="`src/x.rs`"))
        self.assertEqual(code, 1)
        self.assertEqual(out[0], "error S01: `src/x.rs` does not exist and no card creates it")

    def test_conflict_across_waves(self):
        code, out = self.run_plan(
            card("S01", touches="`src/shared.rs`"),
            card("S02", touches="`src/b.rs` (new)"),
            card("S03", "S02", "`src/c.rs` (new)"),
            card("S04", "S03", "`src/shared.rs`"),
            files=("src/shared.rs",),
        )
        self.assertEqual(code, 1)
        self.assertEqual([l for l in out if l.startswith("conflict")], ["conflict S01 S04: src/shared.rs"])

    def test_ordered_pair_sharing_file(self):
        code, out = self.run_plan(card("S01", touches="`src/a.rs`"), card("S02", "S01", "`src/a.rs`"))
        self.assertEqual((code, [l for l in out if l.startswith(("error", "conflict"))]), (0, []))

    def test_wildcard_footprint_overlap(self):
        code, out = self.run_plan(
            card("S01", touches="`src/api/*.rs`"),
            card("S02", touches="`src/api/routes.rs`"),
            card("S03", touches="`src/other/*.rs`"),
            files=("src/api/routes.rs",),
        )
        self.assertEqual(code, 1)
        self.assertEqual([l for l in out if l.startswith("conflict")], ["conflict S01 S02: src/api/routes.rs"])

    def test_mention_skipped(self):
        code, out = self.run_plan(
            card("S01", touches="`src/a.rs`"),
            card("S02", touches="`src/a.rs` (mention), `src/ghost.rs` (mention), `src/b.rs` (new)"),
        )
        self.assertEqual(code, 0)
        self.assertFalse([l for l in out if l.startswith(("error", "conflict", "hot"))])

    def test_hot_file_warning(self):
        cards = [
            card("S01", touches="`src/lib.rs`"),
            card("S02", "S01", "`src/lib.rs`"),
            card("S03", "S02", "`src/lib.rs`"),
            card("S04", "S03", "`src/d.rs` (new)"),
            card("S05", "S04", "`src/e.rs` (new)"),
        ]
        code, out = self.run_plan(*cards, files=("src/lib.rs",))
        self.assertEqual(code, 0)
        self.assertIn("hot src/lib.rs 3/5: S01 S02 S03", out)
        code, out = self.run_plan(*cards[:2], cards[2].replace("src/lib.rs", "src/f.rs"), *cards[3:], files=("src/lib.rs", "src/f.rs"))
        self.assertFalse([l for l in out if l.startswith("hot")])

    def test_touches_continuation_lines(self):
        two_line = card("S01").replace("`src/a.rs`", "`src/a.rs`,\n  `src/b.rs` (new)")
        code, out = self.run_plan(two_line, card("S02", touches="`src/b.rs`"))
        self.assertIn("conflict S01 S02: src/b.rs", out)

    def test_near_miss_heading_is_an_error(self):
        want = 'error line 12: not a card heading (want "#### Sxx \u00b7 title")'
        for head in ("#### S02 - b", "### S02 \u00b7 b", "#### S02 \u2022 b", "#### S02 \u00b7 "):
            code, out = self.run_plan(card("S01"), card("S02", touches="`src/b.rs` (new)").replace("#### S02 \u00b7 Title S02", head))
            self.assertEqual((code, out[0]), (1, want), head)
            self.assertFalse([l for l in out if l.startswith("plan:")])

    def test_paths_are_normalised(self):
        files = ("src/api/routes.rs", "src/a.rs")
        code, out = self.run_plan(card("S01", touches="`src/api/`"), card("S02", touches="`src/api/routes.rs`"), files=files)
        self.assertIn("conflict S01 S02: src/api/routes.rs", out)
        code, out = self.run_plan(card("S01", touches="`./src/a.rs`"), card("S02", touches="`src/a.rs`"), files=files)
        self.assertIn("conflict S01 S02: src/a.rs", out)
        code, out = self.run_plan(card("S01", touches="`./src/n.rs` (new)"), card("S02", "S01", "`src/n.rs`"))
        self.assertEqual((code, [l for l in out if l.startswith("error")]), (0, []))

    def test_both_create_conflict(self):
        code, out = self.run_plan(
            card("S01", touches="`src/n.rs` (new), `tests/t.rs` (new)"),
            card("S02", touches="`src/n.rs` (new), `tests/t.rs` (new)"),
        )
        self.assertEqual(code, 1)
        self.assertEqual([l for l in out if l.startswith("conflict")],
                         ["conflict S01 S02: src/n.rs (both create), tests/t.rs (both create)"])

    def test_depends_reason_after_first_separator(self):
        s2 = card("S02", "S01 \u00b7 needs Foo type", "`src/b.rs` (new)")
        code, out = self.run_plan(card("S01"), s2)
        self.assertEqual((code, "W2 S02" in out), (0, True))

    def test_forward_dependency_is_ordered(self):
        code, out = self.run_plan(card("S01", "S02"), card("S02"))
        self.assertEqual((code, [l for l in out if l.startswith(("error", "conflict"))]), (0, []))

    def test_hot_needs_more_than_a_third(self):
        cards = [card("S01", touches="`src/lib.rs`"), card("S02", "S01", "`src/lib.rs`"), card("S03", "S02", "`src/lib.rs`")]
        cards += [card("S%02d" % k, touches="`src/f%d.rs` (new)" % k) for k in range(4, 10)]
        code, out = self.run_plan(*cards, files=("src/lib.rs",))
        self.assertEqual(code, 0)
        self.assertFalse([l for l in out if l.startswith("hot")])

    def test_card_ends_at_other_heading(self):
        code, out = self.run_plan(body=card("S01") + "\n\n## Notes\nsome text\n- **Do** stray")
        self.assertEqual((code, out[-1]), (0, "cards header 1-3 \u00b7 S01 5-10"))

    def test_fenced_lines_do_not_end_a_card(self):
        fence = "- **Tests** assert it\n```sh\n# comment\n#### S09 \u00b7 fake\n```"
        code, out = self.run_plan(card("S01").replace("- **Tests** assert it", fence))
        self.assertEqual((code, out[-1]), (0, "cards header 1-3 \u00b7 S01 5-14"))

    def test_unclosed_fence_is_an_error(self):
        do = "- **Do** copy:\n```rust\nfn x() {}"
        code, out = self.run_plan(card("S01").replace("- **Do** change it", do), card("S02", touches="`src/b.rs` (new)"))
        self.assertEqual(code, 1)
        self.assertEqual(out[0], "error line 8: unclosed ``` fence")
        self.assertFalse([l for l in out if l.startswith("plan:")])

    def test_fence_closes_only_on_a_long_enough_fence(self):
        do = "- **Do** snippet:\n````md\n```sh\n# c\n````"
        code, out = self.run_plan(card("S01").replace("- **Do** change it", do), card("S02", touches="`src/b.rs` (new)"))
        self.assertEqual(code, 0)
        self.assertIn("S01 5-14 \u00b7 S02 16-21", out[-1])

    def test_fenced_bullet_is_not_a_bullet(self):
        do = "- **Do** md:\n```md\n- **Depends** S99 \u00b7 **Touches** `src/zz.rs`\n```"
        code, out = self.run_plan(card("S01").replace("- **Do** change it", do))
        self.assertEqual((code, [l for l in out if l.startswith("error")]), (0, []))

    def test_unordered_prose_edit_conflicts(self):
        code, out = self.run_plan(card("S01", touches="`docs/g.md`"), card("S02", touches="`docs/g.md`"), files=("docs/g.md",))
        self.assertEqual(code, 1)
        self.assertIn("conflict S01 S02: docs/g.md", out)

    def test_distinct_anchors_may_share_a_file(self):
        code, out = self.run_plan(
            card("S01", touches="`tests/x.rs` (after `fn a`)"),
            card("S02", touches="`tests/x.rs` (after `fn b`)"),
            files=("tests/x.rs",),
        )
        self.assertEqual((code, [l for l in out if l.startswith(("error", "conflict"))]), (0, []))

    def test_anchored_plus_bare_conflicts(self):
        code, out = self.run_plan(
            card("S01", touches="`tests/x.rs` (after `fn a`)"), card("S02", touches="`tests/x.rs`"), files=("tests/x.rs",)
        )
        self.assertEqual((code, [l for l in out if l.startswith("conflict")]), (1, ["conflict S01 S02: tests/x.rs"]))

    def test_anchors_count_only_on_one_exact_path(self):
        code, out = self.run_plan(
            card("S01", touches="`src/api/*` (after `fn a`)"),
            card("S02", touches="`src/api/r.rs` (after `fn b`)"),
            files=("src/api/r.rs",),
        )
        self.assertEqual((code, [l for l in out if l.startswith("conflict")]), (1, ["conflict S01 S02: src/api/r.rs"]))

    def test_same_anchor_conflicts(self):
        code, out = self.run_plan(
            card("S01", touches="`tests/x.rs` (after `fn a`)"),
            card("S02", touches="`tests/x.rs` (after `fn a`)"),
            files=("tests/x.rs",),
        )
        self.assertEqual((code, [l for l in out if l.startswith("conflict")]), (1, ["conflict S01 S02: tests/x.rs (same anchor)"]))

    def test_hot_counts_only_unanchored_entries(self):
        cards = [card("S0%d" % k, touches="`tests/x.rs` (after `fn f%d`)" % k) for k in (1, 2, 3)]
        cards += [card("S04", touches="`src/d.rs` (new)"), card("S05", touches="`src/e.rs` (new)")]
        code, out = self.run_plan(*cards, files=("tests/x.rs",))
        self.assertEqual(code, 0)
        self.assertFalse([l for l in out if l.startswith("hot")])

    def test_header_omitted_when_empty(self):
        code, out = self.run_plan(card("S01"), header="")
        self.assertEqual((code, out[-1]), (0, "cards S01 2-7"))

    def test_empty_plan(self):
        code, out = self.run_plan(body="no cards here")
        self.assertEqual((code, out), (1, ["error: no cards"]))

    def test_usage_error(self):
        for args in ([], [str(self.repo / "missing.plan.md")]):
            r = subprocess.run([sys.executable, str(CHECKER), *args], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()
