---
name: task-decomposition
description: Use when large, non-trivial work should be split, by your own judgement, into parallel steps: a DAG of step cards, each handed as one unit to implement-review-fix-loop. Use to plan large work, break a big feature or spec into steps, or parallelise it. Not for trivial or single-unit work.
---

# Task decomposition: large work → DAG of step cards

Hierarchy: this skill plans → `implement-review-fix-loop` runs each step as one unit → `tiered-fanout` implements and fixes. One step card = one unit = one commit.

Orchestrator decomposes itself, never a subagent: plan = top-level contract, like the decision record (`implement-review-fix-loop` §0). Inputs: scout briefing (its `## Hot files` seed the §3 census); architecture map if any (its prep refactor → zero-behaviour split steps, Placement → Touches, Reuse/Delete → Do).

Card = input format of the loop, not prose. Implementer builds exactly one card; reviewer judges diff against that card. Ambiguous, inert or self-contradicting card → not a bad commit but three fix rounds and a stop.

## 1. When to decompose

Own judgement decides whether work is large and non-trivial enough to decompose; frontier-model judgement is trusted. Trivial and Single unit (Loop size, `implement-review-fix-loop` §0): never. Guide when unsure, never a constraint:
- (a) ≥3 units, at least one needing another's commit;
- (b) a file ≥3 units must edit;
- (c) measured feature with a checkpoint step (§5).

Recorded beside the signal-check line in the decision record: `Decomposition: plan <path>` or `Decomposition: none — <one-line reason>`. None → loop's own unit partition (`implement-review-fix-loop` §0 and §5), no plan file.

## 2. Contract before slicing

Two decisions settled before the first card, never inside one. Card = slice of a settled design; agent settling design writes per-callsite code, review argues taste.

**Measurement contract first** (feature moves latency, memory, accuracy, detection quality, cost):
- every moved metric: definition, exact command, pinned input, result file. No command → reviewer cannot judge it.
- thresholds are numbers: "p95 ≤ 500 ms on <named input>", never "fast enough".
- knobs named: config keys a checkpoint may tune. Anything else changed to pass = blocker.
- human-only measurements say so: who confirms, how recorded. Agent-labelled audit = proxy.

Written into decision record, shown to user via ask tool, approved **before any card**. No approval (no answer, no ask tool) → no checkpoint card against that threshold; final report lists it undecided.

**Generic before local.** Design mechanism once, at narrowest seam every consumer already passes through; then slice. Slicing never chooses design.
- Find the seam: one model every stage reads, one result type every format renders, one interface the check path calls, one config loader.
- Extend, never sibling: grep for code doing half the work; too narrow (type named for one case, scope one caller opens) → widen or rename, migrate every caller, no alias.
- Never shrink design to fit a fence: generic design too big for one step → split: zero-behaviour lettered step lands the generalisation, feature step uses it. Fence limits a step, never the design.
- Say it in the card: per-callsite shortcut easy → Do names the shared seam plus prohibition ("rendered once from the shared result type; no format builds its own"); a Tests clause proves it on a surface the card does not touch.

## 3. Shape the DAG

Two things serialise steps: a Depends (waits for a commit) and a shared path not anchored by both cards (checker conflict, §6). Per-issue slicing gives both.
- **Hot-file census before slicing.** Files every feature must touch: service impl and handlers, schema/metastore module, client facade, CLI command enum and dispatch, crate roots with re-exports, whole-service test mocks, e2e script. File in >~1/3 of planned steps serialises the plan: design problem, not scheduling.
- **Split hot files first**, zero-behaviour lettered steps (`S01a`, `S01b`): move code by concern into modules named for the concern a later step adds (`service/leases.rs`, `cli/lease.rs`). Each: public paths unchanged (re-exports); tests unchanged except a moved mock; existing suite passes unchanged; footprint disjoint from other split steps. They follow the refactor-unit rule (`implement-review-fix-loop` §0): simplify mode, own full gate before dependants branch. Feature steps then name their own modules.
- **Shared remainder → registration lines.** Places that must stay single (trait impl block, CLI enum, schema list) shrink to one line per feature: delegating method, enum variant + dispatch arm, `mod`/`pub use`. Each declared in plan header `Shared files:` with line kind and insertion position (proto order, alphabetical; never end of block). Registration lines need no Touches listing. Step changing more than registration lines (struct field, seam signature) lists the file **and** Depends on every step adding a registration line there: the adder does not list the file, so the checker cannot keep them apart.
- **Whole-service test mocks**: every step adding a method edits the mock → hot, unless each step anchors its addition (distinct `(after …)` anchors).
- **Shared wire contract in one first step** (IDL: `.proto`, OpenAPI, DDL): all new messages, fields, numbers; pins numbers once, takes IDL out of feature steps' Touches. Change that cannot move (new RPC forcing handler + every mock, enum member every `match` must cover) stays with its step, which lists the IDL.
- **Pure logic first**: detection, planning, parsing as pure functions in the lowest module, dependency-free steps, first in their chain, not last.
- **Dependencies are code facts**: Depends only when later step's code, tests or text needs what earlier one makes. Never to order doc edits: shared docs/tests get a distinct `(after <anchor>)` per card; plan header states table rows go in sort order.
- **Merge chains with no parallel gain.** Merge two cards into one when all hold: the second depends only on the first; the first has no other dependant; they share Touches; combined Size fits the unit budget (`implement-review-fix-loop` §0); neither is a lettered split (§3 hot-file split, §8 `S07a`/`S07b`), a zero-behaviour or generalisation step (§2), or a `[checkpoint]`. Each card costs one implementer plus one or two reviewers; a chain with no parallel gain pays that twice.

## 4. The plan file

- Path `<main checkout>/.develop-loop/<feature>.plan.md`, always given absolute (worktree subagents read it there).
- `.develop-loop/` added once to `.git/info/exclude`, never `.gitignore`. Never under `.git/` (Claude Code protected path: every write prompts, denied in dontAsk); never `/tmp` (outside working dir).
- Written once by orchestrator: every card in full, checked (§6), before first dispatch. Amended in place (§8), checker re-run after every amendment. Deleted at loop finish, after final report, unless a unit stopped (`implement-review-fix-loop` §7). Never committed.
- Decision record unchanged: committed, one convention (`implement-review-fix-loop` §0). Cards copy in the decision text they need; subagents never open the record.

## 5. Step cards

```
# Plan: <feature> · <n> lines
Decision record: <path | none> · Base: <branch>@<sha> · Test pathspec: <pathspec>
Shared files: <file>: <registration line kind, insertion position; needs no listing>   (one line per file, or `none`)

#### S01 · <imperative title, ≤60 chars> · <n> lines
- **Depends** none · **Touches** `src/a.rs`, `src/b/mod.rs` (new), `tests/x.rs` (after `fn y`)
- **Do** <end state as observable behaviour; exact functions/types/files; cites decision/metric; mechanism only when load-bearing and its precondition grep-checked>
- **Tests** <one clause per reviewer-checkable assertion: input, surface, observable result>
- **Done when** <command that returns green> + <manual check and who performs it, if any>
- **Tier** Light|Standard|Deep · **Size** +<code> / +<tests>
```

- Heading exact: `#### S07 · title`; id = `S` + digits + optional lowercase letter; separator = space, U+00B7, space. Line like a heading (`#… S07`) not matching it → checker error. `[checkpoint]` in title marks a checkpoint.
- ` · <n> lines` stamp: authors omit it; the checker writes or refreshes it on every run, on each card heading and the plan title (and drops a leading BOM, which would hide line 1 from the pointer grep). n = heading through the card's last non-blank line (title: through the header's last non-blank line). The `# Plan:` title must be the first non-blank line; missing title, a second one, or text before it → checker error. A fenced line at column 0 matching `^(# Plan:|#### S\d+[a-z]? )` → checker error (the pointer grep is not fence-aware).
- Card ends at next line starting with `#` outside a fenced code block: sub-structure in bold, never headings. Fences must close (unclosed → checker error); a fence closes only on a backtick-only line at least as long as its opener (block containing `` ``` `` → wrap in ` ```` `). Fenced lines never count as headings or bullets.
- Required: Depends bullet with Touches part, Do, Tests, Done when. Tier/Size line optional (tier hint → `tiered-fanout` §2; Size → unit budget). No checkbox: todo holds status.

**Depends**: ids before the first ` · `, or `none`; free reason text may follow before `**Touches**`: `- **Depends** S01 · needs Foo type · **Touches** …`. Code facts only (§3). Extra dep → chain longer for nothing; missing dep → step starts on a tree lacking its prerequisite.

**Touches**: scope fence, agent's map, dispatch fence. Backticked paths, continuation lines allowed. Notes: `(new)` card creates it; `(mention)` named, not edited (checker skips it); `(after <anchor>)` insertion point in a shared file. Owned = every path not `(mention)`; unordered steps may share a path only when both list it with distinct `(after …)` anchors. Wildcard owns its directory → serialises it; split instead. Complete, always: Touches once named ~60 % of files a job read, navigation ~31 % of generation time; naming real files = cheapest speed-up. Missing file → agent cannot finish inside its fence, two running steps edit it unseen. No listing needed: `Shared files:` registration lines, step's own tests and test helpers.

**Do**: end state as observable behaviour; exact functions, types, files; cites decision or metric. Mechanism only when load-bearing, precondition grep-checked in today's tree first: "change X so Y" → X exists, Y reachable. Decision text copied in, never "see D4".

**Tests**: one clause per reviewer-checkable assertion: input, surface, observable result (status, header, rendered DOM, DB state, computed value); never wiring, defaults, mock echoes. Never forbids what Do requires; never asserts work that cannot exist after this step (fixer cannot fix a card).

**Done when**: targeted command returning green (never the full suite; loop's full gate runs once, `implement-review-fix-loop` §7) + each human-only check and who does it ("user confirms X; final report lists it"). Agent cannot claim a human observation.

Fences, every card:
- **Size**: loop's per-unit budget (`implement-review-fix-loop` §0). Over at authoring → split now (§8).
- **Scope**: Touches + own tests.
- **No stubs**: complete slice or split; no `todo!()`, no "wired but returns empty".
- **Green tree at the boundary**: step leaves round check green; dependants branch from its commit.
- **Bounded behaviour**: malformed, partial, hostile input → rule a reviewer checks by reading code ("inputs that fail to parse yield no unit; the rest unaffected"), never "handles broken input gracefully". Review finds a gap → amend the rule (a decision) first, then code one more case.

**Checkpoint step** (`[checkpoint]`): measures, builds nothing. Do: contract command on pinned input, commit result file (records measured commit and the steps it holds), change only named knobs, each change backed by a result. Miss after every knob → commit the measurement only, stop for user with `<metric> <observed> vs <required>`. Never lower a threshold in the card that misses it; new threshold = new decision, own commit.

Last pass per card: *could a reviewer decide from this card alone whether a diff satisfies it?* Two readings → two review outcomes.

## 6. Check, waves, todo

`python3 <this skill's directory>/plan_check.py PLAN [--repo DIR]`: `plan_check.py` sits beside this SKILL.md (harness shows the skill's base directory); DIR = main checkout, default cwd. Run after writing and after every amendment. Every run stamps line counts in place (§5). Only the checker computes waves, conflicts, hot files, line counts: never hand-count, never an ad-hoc script. Exit 0 ok, 1 error, 2 usage or plan unreadable/unwritable.

|Line|Means|Do|
|---|---|---|
|`error S05: …`|unknown dep, cycle, duplicate id, missing bullet or Touches, path missing with no creator, path created by a step not depended on|fix the card; nothing dispatches while any error stands|
|`error line N: not a card heading …`|heading-like line (`#… S07`) not matching §5|fix the heading|
|``error line N: unclosed ``` fence``|fence opened, never closed|close the fence|
|`error: no "# Plan:" title line …`, `error line N: second "# Plan:" line`, `error line N: text before the "# Plan:" title`|title missing, second, or not the first non-blank line|one `# Plan:` title line, first non-blank line, before the first card|
|`error line N: fenced line matches a card pointer grep; …`|fenced line at column 0 matches `^(# Plan:\|#### S\d+[a-z]? )`|indent or reword it|
|`conflict S05 S09: <path>`, `… (same anchor)`|unordered steps list one path, not both with distinct `(after …)` anchors|split the file (§3), give both distinct `(after …)` anchors, or add a Depends with its reason after the first ` · `|
|`conflict S05 S09: <path> (both create)`|unordered steps both mark a path `(new)`|one creator; the other Depends on it|
|`plan: N steps · W waves · critical path …`|summary; critical path = longest chain|long path → pure logic first, split steps (§3)|
|`W1 S01 S02 …`|wave = 1 + max wave of deps|todo phases (below)|
|`hot <path> k/N: …`|path listed without `(after …)` by >1/3 of steps and ≥3 (warning)|split it or anchor each addition (§3)|
|`stamped <k> headings`|stamps rewritten in place|re-read the plan before editing it|
|`dropped BOM`|leading BOM removed so the pointer grep matches line 1|re-read the plan before editing it|

Todo phases, display and ordering only (dispatch: §7):
- `0 · Contract`: decision record with signal-check and decomposition lines, measurement contract approved, plan checked.
- `W1`…`Wn`: items `S07 · title`.
- `Finish`: full gate, live smoke, final report, plan deleted (§4).

Claude Code flat TodoWrite: items prefixed `W2 · S07 · title`. Only orchestrator ticks; done = unit committed after review passed.

## 7. Dispatch and hand-off

Rolling, never wave by wave. Step starts when every Depends is committed on the feature branch and a worktree/build slot is free (`implement-review-fix-loop` §6): a checked plan has no unordered path sharing except at distinct anchors, ordered steps never run together. Among ready steps: longest remaining chain first. Dependent unit branches from the feature-branch tip holding its deps. After each integration: round check = format/lint/build only; red → orchestrator fixes the integration, has it re-reviewed (like rebase conflicts, `implement-review-fix-loop` §5) before dependants branch. Full gate once at the end (`implement-review-fix-loop` §7). Split steps: own full gate before dependants branch (§3).

Implementer (`tiered-fanout` §4 new-work template), fresh fixer (`tiered-fanout` §4 fresh-fixer template) and reviewer prompts (`implement-review-fix-loop` §3) carry a pointer, never card text:

`Card: <plan path>, step S07. Run grep -nE '^(# Plan:|#### S07 )' <plan path>; each hit "N:… · K lines" → read lines N..N+K-1 (Read: offset N, limit K); read nothing else in the plan. Files you may edit: its Touches, the step's own tests, registration lines the header's "Shared files:" allows. Do/Tests/Done when = Change/Tests/Acceptance.`

No line numbers: valid across amendments once re-stamped (§8). Prompt adds only worktree, base sha, environment, mode (fixes and reviews), repo rules, active bar; header supplies Test pathspec, card supplies Size. Subagents read only the header and their card; Touches + checker conflicts enforce ownership.

Commit subject: step id after any prefix the repo rules require (`S07 <title>`, `feat: S07 <title>`). Resume after an interrupted session: plan file + feature-branch `git log` subjects grepped for `\bS07\b` → committed steps; `git worktree list`: step with an existing worktree resumes its loop at the round its state shows, else its worktree is removed; rebuild todo, re-run checker, continue dispatch.

## 8. Splitting and amending

- Card over a fence → lettered split recorded **before code**: `S07a`, `S07b` right after `S07`, each a full card; dependants' Depends updated. "Part 2 of S07" is not a card.
- Work outgrows fence mid-implementation → keep it, land it whole; never stash.
- Wrong card = doc defect; cards are contract. Finding correct but card at fault → amend card (and decision record, committed, when a decision changed); never bend code to fit. Fixer cannot fix a card: orchestrator amends, re-dispatches.
- Amendment = card: precondition grep, Tests-vs-Do check, checker run. Order: edit the card → checker run re-stamps → only then send a live session the delta `Card S07 amended: <changed bullets, old → new>; re-read via pointer if unsure` (sent before the run, a re-read via pointer gets a stale count). Fresh agents read the stamped card.

## Pitfalls seen

- Per-issue slicing: 51-step plan, one file in 28 steps, three more in 19–22; three parallel workers ~1.2× faster than one (simulated). Deps were not the bottleneck (dropping doc-only deps: chain 24 → 21, no gain); splitting the eight hottest files first → ~1.5× (simulated) → census and split steps (§3).
- Card told agent to wrap `:root[data-theme="dark"]` in a media query; nothing ever set `data-theme` → inert card → grep precondition (§5).
- Tests clause removed a selector Do needed kept → step could not pass its own definition (§5).
- Done when "manual pass recorded" → same major three rounds in a row: agent cannot claim a human observation (§5).
- Amendment fixed CSS half of the inert card; template still printed literal `data-theme="light"` → shipped incomplete, blocker next round → amendment gets the full check (§8).
- Parser card promised recovery from any broken input → eight review rounds, new failing probe each, until spec said "complete syntax nodes only" → bounded behaviour (§5).
- Implementer stopped mid-work to ask for a split, discarded finished green implementation → split before code (§8).
