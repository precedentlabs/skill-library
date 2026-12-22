# Prompt templates

Replace `<…>`. Keep the severity bar and stop condition in every reviewer prompt. The
role rules (read-only except probes, its report file and PASS backlog append; evidence rule, lenses, ask the orchestrator, output
format, `DESIGN:`, `TIER:` and `VERDICT:` lines) live in the `dl-reviewer` agent; the
architect's in `dl-architect`; implementer, fix, diagnosis and runner tasks are in `tiered-fanout` §4.
The orchestrator runs `git -C <path> add -N .` before sending the round-1 or re-review
prompt, so the diff shows new files. Without plugin agents, paste the agent file's body
above each prompt and set the model as `tiered-fanout` §4 says.

## Scout (harness's read-only scout, §0)

```
Map the code for <feature / decision-record ids, with the record's absolute main-checkout path>: files, symbols and file:line facts an
implementer needs. Change nothing. End with `## Redesign signals`: crates/packages/modules
the change touches (count); modules where the feature's concern is mixed with others;
existing mechanisms the feature overlaps or works around; who owns the feature's data.
Then `## Hot files`: files most changes of this feature must touch, with counts (used by `task-decomposition` §3).
```

## Architecture map (`dl-architect`, map mode)

```
Mode: map. Feature: <spec | decision-record ids in the record's absolute main-checkout path>. Repo rules: <absolute path>.
Redesign signals: <signal-check line from the decision record, with evidence>.
Scope: <files and modules around the change; read nothing beyond their direct callers and callees>.
Scout briefing: <attached | none>. Test pathspec: <pathspec>.
Other units (ignore): <list>.
```

## Design rethink (`dl-architect`, rethink mode)

```
Mode: rethink. Unit <name>, round <N>. Worktree <path>, base <sha>.
Diff: `git -C <path> diff <base>`; size so far: code <+A −R>, tests <+A −R>.
Trigger: <reviewer's DESIGN line, verbatim>. Scope: code the diff and these findings touch.
Reports and handoffs: <paths>.
Architecture map: <path | none>. Contract: <absolute main-checkout paths | card pointer>. Repo rules: <absolute path>.
Other units and their files: <list>.
```

## Reviewer, round 1 (`dl-reviewer`)

```
Unit <name>, round 1. Worktree <path>, base <sha>. Report: <path>. Backlog: <absolute path of backlog.md>.
Diff: `git -C <path> diff <base>`. Contract: <absolute main-checkout paths | card pointer>. Other units (ignore): <list>.
Repo rules: <absolute path of the rules file>.
Bar: critical/major/minor all count; nits are optional.
Mode: <feature | simplify: lenses Intent, Correctness (behaviour preserved), Simplicity, Duplication; finding whose fix adds code (characterization tests aside) → Out of scope unless it fixes a regression the unit caused>.
Architecture map: <path | none>. Size: code <+A −R>, tests <+A −R>; budget <budget>.
Rejected design proposals: <one line + user's reason each | none>.
Live findings: <ids + one line each | none> (the orchestrator's live check; do not re-raise them, do not judge rendering you cannot prove by reading).
Severity scale: <the table from SKILL.md §1>
Lenses: <all | the subset this reviewer takes; lens tag <tag> when two reviewers run>.
Check especially: <risk list for this unit>
Threat model: <who is untrusted and what they control | none>
Probes: <command that runs one of your own probe files | none: cannot run here>. Never the full test suite or the project's tests. Keep each probe that proves a finding and name its path and run command in the finding; its fixer deletes it; on `VERDICT: PASS` delete all.
Tier of the code's author: <Light | Standard | Deep>.
```

## Re-review (same reviewer session)

```
Unit <name>, round <N+1>. The fixer (<tier>) addressed your findings in the working tree.
Report: <new path>. Previous reports: <paths, for a fresh reviewer | none>. Handoffs: <paths>. Backlog: <absolute path of backlog.md>.
Answers to your questions: <list, or none>.
Your "Not checked" items, now run: <check: result, or none>.
Live findings: <ids + one line each | none> (do not re-raise them, do not judge rendering you cannot prove by reading).
Decisions changed since round <N>: <ids | none>.
Verify each prior finding is resolved (handoffs hold the finding map, rejections and design friction).
Scope: <whole current diff | delta: git -C <path> diff <snap>, plus its blast radius>.
Then review the scope above; later-round rule applies.
Judge the `TIER:` line against the fixer's tier.
```

## Exhaustive-enumeration helper (the harness's read-only scout)

```
Enumerate EVERY <string/const/call site> that <reaches X>. Be exhaustive; say which grep
patterns you used. Output: table value → file:line. Change nothing.
Unsure what counts as reaching <X>, or blocked? Ask the orchestrator if you can message
it; otherwise list the open cases under `## Unsure` instead of guessing.
```

## Polish round (dispatched through tiered-fanout to the tier's agent)

```
# Target
Worktree `<absolute path>`. Files you may edit: <list>. Environment: <as in the fix template, `tiered-fanout` §4>.
Base: <sha>. Size: <budget | none>, tests = `<pathspec>`. Mode: <feature | simplify>.
Items (live-check and smoke findings with severity), each with the orchestrator's decision: <id: decision>.
Review: <report paths>; your items: <ids> | none (below-bar items; triage per your fix-round rules).
Handoff: <path>.
# Change
For every item: check it still holds on the current tree, then apply the decision. If it
no longer holds, report `rejected: stale — <reason>` instead of editing. Repeats across rounds = one
fix. Re-read a file right before each edit.
Final answer: fix-round brief.
```
