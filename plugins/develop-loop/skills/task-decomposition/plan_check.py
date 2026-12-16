#!/usr/bin/env python3
"""Check a task-decomposition plan file: card grammar, dependency DAG, path ownership.

Usage: python3 plan_check.py PLAN [--repo DIR]

DIR (default: the current directory) is where Touches paths are resolved. Prints one line
per fact, errors first (`error ...`, `conflict ...`), then `plan:`, `W<n>`, `cards`, and the
`hot` / `anchor` warnings. Exit 0 when there is no error, 1 on any error, 2 on a usage error.
Standard library only.
"""

import argparse
import posixpath
import re
import sys
from pathlib import Path

HEADING = re.compile(r"^#### (S\d+[a-z]?) \u00b7 (.+)$")
NEAR = re.compile(r"^#+\s*S\d+")
FENCE = re.compile(r"^\s*(`{3,})")
BULLET = re.compile(r"^- \*\*(.+?)\*\*")
PATH = re.compile(r"`([^`]+)`(?:\s*\((new|mention|after(?:`[^`]*`|[^)`])*)\))?")
REQUIRED = ("Do", "Tests", "Done when")
NOT_OWNED_DIRS = {"tests", "test", "docs"}
NOT_OWNED_EXT = {".md", ".txt", ".csv", ".jsonl", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".lock"}


class Card:
    def __init__(self, cid, start):
        self.id, self.start, self.end = cid, start, start
        self.bullets = {}
        self.deps = []
        self.paths = []  # (path, note) with note in "", "new", "mention", "after ..."


def parse(lines):
    """(cards, heading errors, header end). `start`/`end` are 1-based, `end` is the last non-blank line."""
    cards, bad, card, bullet, fence, header_end = [], [], None, None, None, 0
    for n, line in enumerate(lines, 1):
        was_open, tick = fence is not None, FENCE.match(line)
        if tick and not was_open:
            fence = (len(tick.group(1)), n)
        elif tick and was_open and len(tick.group(1)) >= fence[0] and line.strip() == tick.group(1):
            fence = None
        fenced = was_open or fence is not None
        m = None if fenced else HEADING.match(line)
        if not cards and not m and line.strip():
            header_end = n
        if m:
            card, bullet = Card(m.group(1), n), None
            cards.append(card)
        elif not fenced and line.startswith("#"):
            card = bullet = None
            if NEAR.match(line):
                bad.append('error line %d: not a card heading (want "#### Sxx \u00b7 title")' % n)
        elif card:
            b = None if fenced else BULLET.match(line)
            if b:
                bullet = b.group(1)
                card.bullets[bullet] = line[b.end():]
            elif bullet:
                card.bullets[bullet] += "\n" + line
        if card and line.strip():
            card.end = n
    if fence:
        bad.append("error line %d: unclosed ``` fence" % fence[1])
    for card in cards:
        fill(card)
    return cards, bad, header_end


def fill(card):
    text = card.bullets.get("Depends")
    if text is None:
        return
    head, _, touches = text.partition("**Touches**")
    card.deps = [t for t in re.split(r"[,\s]+", head.split(" \u00b7 ")[0]) if t and t != "none"]
    card.paths = [(posixpath.normpath(m.group(1)), m.group(2) or "") for m in PATH.finditer(touches)]


def footprint(card):
    """Owned paths as (display, segment tuple); a wildcard owns the directory before its first `*`."""
    out = []
    for path, note in card.paths:
        parts = path.split("/")
        if note == "mention" or NOT_OWNED_DIRS & set(parts[:-1]) or Path(path).suffix.lower() in NOT_OWNED_EXT:
            continue
        stars = [i for i, p in enumerate(parts) if "*" in p]
        out.append((path, tuple(parts[: stars[0]]) if stars else tuple(parts)))
    return out


def overlap(a, b):
    n = min(len(a), len(b))
    return a[:n] == b[:n]


def ancestors(cards):
    """Per card index: the set of card indexes it transitively depends on (cycle-safe)."""
    first = {}
    for i, c in enumerate(cards):
        first.setdefault(c.id, i)
    result = []
    for i in range(len(cards)):
        seen, stack = set(), [i]
        while stack:
            for d in cards[stack.pop()].deps:
                if d in first and first[d] not in seen:
                    seen.add(first[d])
                    stack.append(first[d])
        result.append(seen)
    return result, first


def structural_errors(cards, first):
    out, ids = [], set()
    for c in cards:
        if c.id in ids:
            out.append("error %s: duplicate id" % c.id)
        ids.add(c.id)
    for c in cards:
        out += ["error %s: depends on unknown %s" % (c.id, d) for d in c.deps if d not in first]
    state, stack = {}, []

    def visit(i):
        state[i] = 1
        stack.append(i)
        for d in cards[i].deps:
            j = first.get(d)
            if j is None:
                continue
            if state.get(j) == 1:
                out.append("error %s: dependency cycle" % " ".join(cards[k].id for k in stack[stack.index(j):] + [j]))
            elif j not in state:
                visit(j)
        stack.pop()
        state[i] = 2

    for i in range(len(cards)):
        if i not in state:
            visit(i)
    return out


def card_errors(cards, anc, repo):
    out = []
    for i, c in enumerate(cards):
        for name in ("Depends",) + REQUIRED:
            if name not in c.bullets:
                out.append("error %s: missing bullet %s" % (c.id, name))
        if "Depends" in c.bullets and not c.paths:
            out.append("error %s: missing Touches" % c.id)
        for path, note in c.paths:
            if note == "mention" or "*" in path or (repo / path).exists():
                continue
            if any(n == "new" and p == path for j in anc[i] | {i} for p, n in cards[j].paths):
                continue
            maker = next((o.id for o in cards if (path, "new") in o.paths), None)
            if maker:
                out.append("error %s: `%s` is created by %s, which %s does not depend on" % (c.id, path, maker, c.id))
            else:
                out.append("error %s: `%s` does not exist and no card creates it" % (c.id, path))
    return out


def unordered_pairs(cards, anc):
    for i in range(len(cards)):
        for j in range(i + 1, len(cards)):
            if i not in anc[j] and j not in anc[i]:
                yield i, j


def conflicts(cards, anc, feet):
    out = []
    for i, j in unordered_pairs(cards, anc):
        shared = []
        for pa, ta in feet[i]:
            for pb, tb in feet[j]:
                if overlap(ta, tb):
                    p = pa if len(ta) >= len(tb) else pb
                    if p not in shared:
                        shared.append(p)
        both = {p for p, n in cards[i].paths if n == "new"} & {p for p, n in cards[j].paths if n == "new"}
        shared = [p for p in shared if p not in both] + ["%s (both create)" % p for p in sorted(both)]
        if shared:
            out.append("conflict %s %s: %s" % (cards[i].id, cards[j].id, ", ".join(shared)))
    return out


def waves(cards, first):
    wave = {}

    def of(i):
        if i not in wave:
            wave[i] = 1 + max([of(first[d]) for d in cards[i].deps] or [0])
        return wave[i]

    return [of(i) for i in range(len(cards))]


def critical_path(cards, first, wave):
    i = max(range(len(cards)), key=lambda k: (wave[k], -k))
    path = [i]
    while wave[i] > 1:
        i = min(first[d] for d in cards[i].deps if wave[first[d]] == wave[i] - 1)
        path.append(i)
    return [cards[k].id for k in reversed(path)]


def anchored(note):
    return note == "new" or note.startswith("after")


def warnings(cards, anc, feet):
    out, owners = [], {}
    for c, foot in zip(cards, feet):
        for path in dict.fromkeys(p for p, _ in foot):
            owners.setdefault(path, []).append(c.id)
    for path, ids in owners.items():
        if len(ids) >= 3 and len(ids) * 3 > len(cards):
            out.append("hot %s %d/%d: %s" % (path, len(ids), len(cards), " ".join(ids)))
    for i, j in unordered_pairs(cards, anc):
        a, b = cards[i], cards[j]
        owned = {p for p, _ in feet[i]}
        shared = [pa for pa, na in a.paths for pb, nb in b.paths if pa == pb and pa not in owned and "*" not in pa
                  and "mention" not in (na, nb) and not (anchored(na) and anchored(nb))]
        if shared:
            out.append("anchor %s %s: %s" % (a.id, b.id, ", ".join(dict.fromkeys(shared))))
    return out


def check(lines, repo):
    cards, bad, header_end = parse(lines)
    if not cards:
        return bad + ["error: no cards"], True
    anc, first = ancestors(cards)
    feet = [footprint(c) for c in cards]
    structural = bad + structural_errors(cards, first)
    errors = structural + card_errors(cards, anc, repo) + conflicts(cards, anc, feet)
    out = list(errors)
    if not structural:
        wave = waves(cards, first)
        path = critical_path(cards, first, wave)
        out.append("plan: %d steps \u00b7 %d waves \u00b7 critical path %s" % (len(cards), max(wave), "\u2192".join(path)))
        for w in range(1, max(wave) + 1):
            out.append("W%d %s" % (w, " ".join(c.id for c, cw in zip(cards, wave) if cw == w)))
    spans = ["%s %d-%d" % (c.id, c.start, c.end) for c in cards]
    out.append("cards " + " \u00b7 ".join((["header 1-%d" % header_end] if header_end else []) + spans))
    return out + warnings(cards, anc, feet), bool(errors)


def main(argv):
    parser = argparse.ArgumentParser(prog="plan_check.py", description="Check a task-decomposition plan file.")
    parser.add_argument("plan")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="directory Touches paths resolve against")
    args = parser.parse_args(argv[1:])
    try:
        lines = Path(args.plan).read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        print("plan_check.py: cannot read %s: %s" % (args.plan, exc), file=sys.stderr)
        return 2
    out, failed = check(lines, args.repo)
    print("\n".join(out))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
