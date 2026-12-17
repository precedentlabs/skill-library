#!/usr/bin/env python3
"""Tests for plugins/develop-loop/skills/task-decomposition/plan_check.py.

Usage: python3 scripts/test_plan_check.py

Each test writes a plan and the repo files it references into a temporary directory and
runs the checker as a subprocess. Standard library only.
"""

import os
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
        self.plan = self.repo / "x.plan.md"

    def run_file(self, data, files=("src/a.rs",)):
        """Write `data` (bytes; None keeps the current file) as the plan, run the checker on it; returns (exit code, output lines)."""
        for f in files:
            (self.repo / f).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / f).write_text("")
        if data is not None:
            self.plan.write_bytes(data)
        r = subprocess.run(
            [sys.executable, str(CHECKER), str(self.plan), "--repo", str(self.repo)],
            capture_output=True, text=True, encoding="utf-8",
        )
        return r.returncode, r.stdout.splitlines()

    def run_plan(self, *cards, files=("src/a.rs",), body=None, header=HEADER):
        text = header + "\n" + ("\n\n".join(cards) if body is None else body) + "\n"
        return self.run_file(text.encode("utf-8"), files)

    def stamped(self):
        """The plan's lines, split on "\n" only; the last element is what follows the final newline."""
        return self.plan.read_bytes().decode("utf-8").split("\n")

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
            "stamped 5 headings",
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
        self.assertEqual(code, 0)
        self.assertIn("#### S01 \u00b7 Title S01 \u00b7 6 lines", self.stamped())

    def test_fenced_lines_do_not_end_a_card(self):
        fence = "- **Tests** assert it\n```sh\n# comment\n```"
        code, out = self.run_plan(card("S01").replace("- **Tests** assert it", fence))
        self.assertEqual(code, 0)
        self.assertIn("#### S01 \u00b7 Title S01 \u00b7 9 lines", self.stamped())

    def test_unclosed_fence_is_an_error(self):
        do = "- **Do** copy:\n```rust\nfn x() {}"
        code, out = self.run_plan(card("S01").replace("- **Do** change it", do), card("S02", touches="`src/b.rs` (new)"))
        self.assertEqual(code, 1)
        self.assertEqual(out[0], "error line 14: fenced line matches a card pointer grep; indent or reword it")
        self.assertEqual(out[1], "error line 8: unclosed ``` fence")
        self.assertFalse([l for l in out if l.startswith("plan:")])

    def test_fence_closes_only_on_a_long_enough_fence(self):
        do = "- **Do** snippet:\n````md\n```sh\n# c\n````"
        code, out = self.run_plan(card("S01").replace("- **Do** change it", do), card("S02", touches="`src/b.rs` (new)"))
        self.assertEqual(code, 0)
        self.assertEqual([l for l in self.stamped() if l.startswith("####")],
                         ["#### S01 \u00b7 Title S01 \u00b7 10 lines", "#### S02 \u00b7 Title S02 \u00b7 6 lines"])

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

    def test_missing_title_is_an_error(self):
        want = 'error: no "# Plan:" title line before the first card'
        code, out = self.run_plan(card("S01"), header="")
        self.assertEqual((code, out[0]), (1, want))
        self.assertFalse([l for l in out if l.startswith("plan:")])
        code, out = self.run_plan(body=card("S01") + "\n\n# Plan: late", header="")
        self.assertEqual((code, out[0]), (1, want))
        self.assertFalse([l for l in out if "second" in l])

    def test_second_title_line_is_an_error(self):
        code, out = self.run_plan(card("S01"), header=HEADER + "# Plan: again\n")
        self.assertEqual((code, out[0]), (1, 'error line 4: second "# Plan:" line'))

    def test_fenced_pointer_lookalikes_are_errors(self):
        want = "error line 9: fenced line matches a card pointer grep; indent or reword it"
        for inner in ("#### S02 \u00b7 x", "#### S02a \u00b7 x", "# Plan: y"):
            fence = "- **Do** md:\n```md\n%s\n```" % inner
            code, out = self.run_plan(card("S01").replace("- **Do** change it", fence))
            self.assertEqual((code, [l for l in out if l.startswith("error")]), (1, [want]), inner)
            self.assertFalse([l for l in out if l.startswith("plan:")])
            self.assertEqual(self.stamped()[8], inner)
        for inner in ("  #### S02 \u00b7 x", "#### S02", "  # Plan: y", "## Plan: y"):
            fence = "- **Do** md:\n```md\n%s\n```" % inner
            code, out = self.run_plan(card("S01").replace("- **Do** change it", fence))
            self.assertEqual((code, [l for l in out if l.startswith("error")]), (0, []), inner)
            self.assertEqual(self.stamped()[8], inner)

    def test_stamps_a_fresh_plan(self):
        code, out = self.run_plan(card("S01"), card("S02", "S01", "`src/b.rs` (new)"))
        self.assertEqual((code, out[-1]), (0, "stamped 3 headings"))
        text = self.stamped()
        self.assertEqual(text[0], "# Plan: demo \u00b7 3 lines")
        self.assertEqual([l for l in text if l.startswith("####")],
                         ["#### S01 \u00b7 Title S01 \u00b7 6 lines", "#### S02 \u00b7 Title S02 \u00b7 6 lines"])
        self.assertEqual(len(text), 3 + 1 + 6 + 1 + 6 + 1)

    def test_second_run_changes_nothing(self):
        self.run_plan(card("S01"), card("S02", "S01", "`src/b.rs` (new)"))
        first = self.plan.read_bytes()
        os.utime(self.plan, ns=(10**18, 10**18))
        code, out = self.run_file(None)
        self.assertEqual(code, 0)
        self.assertFalse([l for l in out if l.startswith(("stamped", "error", "dropped"))])
        self.assertEqual(self.plan.read_bytes(), first)
        self.assertEqual(self.plan.stat().st_mtime_ns, 10**18)

    def test_stale_stamp_is_rewritten(self):
        stale = card("S01").replace("Title S01", "Title S01 \u00b7 99 lines")
        title = "# Plan: demo \u00b7 3 lines"
        code, out = self.run_plan(stale, header=HEADER.replace("# Plan: demo", title))
        self.assertEqual((code, out[-1]), (0, "stamped 1 headings"))
        text = self.stamped()
        self.assertEqual((text[0], text[4]), (title, "#### S01 \u00b7 Title S01 \u00b7 6 lines"))

    def test_title_span_counts_blank_lines_inside_the_header(self):
        body = "\n# Plan: demo\n\nDecision record: none\nShared files: none\n\n" + card("S01") + "\n"
        code, out = self.run_file(body.encode("utf-8"))
        self.assertEqual((code, out[-1]), (0, "stamped 2 headings"))
        self.assertEqual(self.stamped()[1], "# Plan: demo \u00b7 4 lines")

    def test_text_before_the_title_is_an_error(self):
        code, out = self.run_plan(card("S01"), header="\n\nintro\n" + HEADER)
        self.assertEqual((code, out[0]), (1, 'error line 3: text before the "# Plan:" title'))

    def test_stamps_even_when_there_are_errors(self):
        code, out = self.run_plan(card("S01", "S99"))
        self.assertEqual((code, out[-1]), (1, "stamped 2 headings"))
        self.assertIn("#### S01 \u00b7 Title S01 \u00b7 6 lines", self.stamped())

    def test_line_endings_and_final_newline_are_kept(self):
        before = HEADER + "\n" + card("S01")
        after = HEADER.replace("demo", "demo \u00b7 3 lines") + "\n" + card("S01").replace("Title S01", "Title S01 \u00b7 6 lines")
        for eol in (b"\n", b"\r\n"):
            for tail in (b"", b"\n"):
                code, out = self.run_file(before.encode("utf-8").replace(b"\n", eol) + tail.replace(b"\n", eol))
                self.assertEqual((code, out[-1]), (0, "stamped 2 headings"))
                self.assertEqual(self.plan.read_bytes(), after.encode("utf-8").replace(b"\n", eol) + tail.replace(b"\n", eol))

    def test_bom_is_dropped(self):
        stamped = HEADER.replace("demo", "demo \u00b7 3 lines") + "\n" + card("S01").replace("Title S01", "Title S01 \u00b7 6 lines") + "\n"
        code, out = self.run_file(b"\xef\xbb\xbf" + stamped.encode("utf-8"))
        self.assertEqual((code, out[-1]), (0, "dropped BOM"))
        self.assertFalse([l for l in out if l.startswith("stamped")])
        self.assertEqual(self.plan.read_bytes(), stamped.encode("utf-8"))
        code, out = self.run_file(b"\xef\xbb\xbf" + HEADER.encode("utf-8") + b"\n" + card("S01").encode("utf-8"))
        self.assertEqual(out[-2:], ["stamped 2 headings", "dropped BOM"])
        self.assertFalse(self.plan.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_only_newline_splits_lines(self):
        marks = card("S01").replace("- **Do** change it", "- **Do** a\u2028b\x0cc\n  foo\x0c#### S02 \u00b7 T")
        code, out = self.run_plan(marks)
        self.assertEqual((code, out[0]), (0, "plan: 1 steps \u00b7 1 waves \u00b7 critical path S01"))
        self.assertIn("#### S01 \u00b7 Title S01 \u00b7 7 lines", self.stamped())
        self.assertEqual(self.stamped()[7], "  foo\x0c#### S02 \u00b7 T")

    def test_checkpoint_and_dots_in_titles_survive_stamping(self):
        s1 = card("S01").replace("Title S01", "Do things [checkpoint]")
        s2 = card("S02", touches="`src/b.rs` (new)").replace("Title S02", "Fix a \u00b7 b notes")
        code, out = self.run_plan(s1, s2)
        self.assertEqual((code, out[0]), (0, "plan: 2 steps \u00b7 1 waves \u00b7 critical path S01"))
        self.assertEqual([l for l in self.stamped() if l.startswith("####")],
                         ["#### S01 \u00b7 Do things [checkpoint] \u00b7 6 lines", "#### S02 \u00b7 Fix a \u00b7 b notes \u00b7 6 lines"])
        code, out = self.run_file(self.plan.read_bytes())
        self.assertEqual((code, [l for l in out if l.startswith(("error", "stamped"))]), (0, []))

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
