<p align="center">
  <img src="assets/banner.svg" alt="skill-library — agent skills from Precedent Labs" width="100%">
</p>

<p align="center">
  <a href="https://docs.claude.com/en/docs/claude-code/plugin-marketplaces"><img alt="Claude Code plugin marketplace" src="https://img.shields.io/badge/Claude_Code-plugin_marketplace-D97757?style=for-the-badge&logo=anthropic&logoColor=white"></a>
  <img alt="plugins" src="https://img.shields.io/badge/plugins-2-38BDF8?style=for-the-badge">
  <img alt="skills" src="https://img.shields.io/badge/skills-5-A78BFA?style=for-the-badge">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-22C55E?style=for-the-badge"></a>
</p>

<p align="center">
  <img alt="develop-loop version" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fprecedentlabs%2Fskill-library%2Fmaster%2F.claude-plugin%2Fmarketplace.json&query=%24.plugins%5B0%5D.version&label=develop-loop&color=6366F1">
  <img alt="optimization version" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fprecedentlabs%2Fskill-library%2Fmaster%2F.claude-plugin%2Fmarketplace.json&query=%24.plugins%5B1%5D.version&label=optimization&color=0EA5E9">
  <img alt="last commit" src="https://img.shields.io/github/last-commit/precedentlabs/skill-library?color=64748B">
</p>

<p align="center">
  <b>Reusable agent workflows, distilled from real sessions.</b><br>
  Triage that picks what to fix next, a develop loop that every change goes through, model-tiered<br>
  subagent fanout, and an optimization loop where every change is kept or reverted by a measurement.
</p>

<p align="center">
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-the-skills">Skills</a> ·
  <a href="#-how-they-fit-together">How they fit together</a> ·
  <a href="#-principles">Principles</a> ·
  <a href="#-contributing-a-skill">Contributing</a>
</p>

---

## ⚡ Quick start

Add the marketplace and install the plugins inside Claude Code:

```text
/plugin marketplace add precedentlabs/skill-library
/plugin install develop-loop@precedentlabs-skills
/plugin install optimization@precedentlabs-skills
```

A local checkout works too:

```text
/plugin marketplace add ./skill-library
```

Upgrading from `review-loop`: the plugin was renamed to `develop-loop` and
`review-fix-fanout` became `tiered-fanout`. Remove the old plugin as well, or both sets of
skills stay loaded:

```text
/plugin uninstall review-loop@precedentlabs-skills
```

Skills trigger on their own when a request matches their description. The two that take an
argument can also be invoked directly:

```text
/optimization:optimize cut cold-start time
/develop-loop:triage-findings backlog.md
```

### oh-my-pi

[oh-my-pi](https://github.com/can1357/oh-my-pi) installs the same marketplace:

```text
/marketplace add precedentlabs/skill-library
/marketplace install develop-loop@precedentlabs-skills
/marketplace install optimization@precedentlabs-skills
```

Upgrading from `review-loop`: also run `/marketplace uninstall review-loop@precedentlabs-skills`.

Direct invocation needs `skills.enableSkillCommands: true`:
`/skill:optimize cut cold-start time`, `/skill:triage-findings backlog.md`.

oh-my-pi ignores the `model` of Claude-format plugin agents, so without routing every
`dl-*` agent runs on the parent's model and the tiers are lost. `tiered-fanout` checks the
routing before its first spawn and, when it is missing, asks once: add it, or run the
session untiered on the parent's model. Route the `dl-*` agents through model roles in
`~/.omp/agent/config.yml` (or a project's `.omp/config.yml`); point a role at another
provider's model to change a tier everywhere:

```yaml
modelRoles:
  dl_light: anthropic/claude-haiku-5-5:high
  dl_standard: anthropic/claude-sonnet-5-6:high
  dl_deep: anthropic/claude-opus-5-6:medium
  dl_review: anthropic/claude-opus-5-6:high
  dl_architect: anthropic/claude-opus-5-6:high
task:
  agentModelOverrides:
    dl-implementer-light: "@dl_light"
    dl-implementer-standard: "@dl_standard"
    dl-implementer-deep: "@dl_deep"
    dl-runner: "@dl_light"
    dl-reviewer: "@dl_review"
    dl-architect: "@dl_architect"
```

Tool limits (`disallowedTools`) are Claude Code only: in oh-my-pi, `dl-reviewer`,
`dl-architect` and `dl-runner` keep to their limits by their prompts.

Set each spawn's thinking level in one place: oh-my-pi's task `effort` overrides a
`:level` on the role or model (`hi` is the model's highest level), so the skills
never pass it.

## 🧰 The skills

| Plugin | Skill | In one line |
|---|---|---|
| **develop-loop** | [`triage-findings`](plugins/develop-loop/skills/triage-findings/SKILL.md) | Findings in, decisions out: fix now · quick sweep · defer · reject · needs decision; selects the next batch |
| **develop-loop** | [`task-decomposition`](plugins/develop-loop/skills/task-decomposition/SKILL.md) | Large non-trivial work: a contract, then a DAG of step cards checked by a script and dispatched as parallel units |
| **develop-loop** | [`implement-review-fix-loop`](plugins/develop-loop/skills/implement-review-fix-loop/SKILL.md) | All implementation work: implement in disjoint units, then review → fix until no critical, major or minor finding is left |
| **develop-loop** | [`tiered-fanout`](plugins/develop-loop/skills/tiered-fanout/SKILL.md) | The loop's implement and fix work on parallel subagents, each on the model tier its difficulty needs, one owner per file |
| **optimization** | [`optimize`](plugins/optimization/skills/optimize/SKILL.md) | Metric-driven loop: baseline, profile, one change per iteration, accept or reject by measurement |

<details>
<summary><b>⚖️ <code>triage-findings</code></b> — decide what is worth fixing, pick the next batch</summary>

<br>

For a pile of findings — a review report, a backlog file, scanner or scout output. Produces
one table the user can approve in one read; it never changes code.

- **Verify before judging** — every finding is checked against the current tree; scanner and
  small-model findings are leads, not facts.
- **Project context overrides defaults** — repo rules and recorded decisions are read first.
- **Gates (first match decides)** — invalid → reject; contradicts a decision → needs decision;
  security / data loss / correctness → fix now; regression → fix now; unmet requirement or
  stale contract doc → fix now.
- **Value versus cost** for everything left, plus rules for performance, duplication, taste,
  tests and fixes that are worse than the problem.
- **Nothing is rejected silently** — every reject carries a reason a reviewer could not
  re-raise unchanged; deferrals carry a revisit trigger.
- **Next batch** — ordered by gate and severity, grouped by owning file, capped (default 5
  groups), handed to `implement-review-fix-loop`; the rest stays queued in the table.

</details>

<details>
<summary><b>🧩 <code>task-decomposition</code></b> — split large work into a DAG of parallel steps</summary>

<br>

For large, non-trivial work: a spec or feature that would otherwise be one long run. Whether work
is large enough is the orchestrator's own judgement; trivial and single-unit changes never
decompose. When unsure, a guide helps: three or more units, one needing another's commit; a file
three or more units must edit; or a measured feature with a checkpoint step. The decision and its
reason are recorded beside the loop's signal check.

- **Contract first** — the measurement contract is approved by the user through the ask tool
  before any step is cut; generic before local.
- **Shape the DAG** — hot files are split or serialised, zero-behaviour splits go first, shared
  registration lines get a fixed insertion rule, wire contracts come before their consumers,
  pure logic before effects; dependencies are code facts; card preconditions are grep-checked.
- **Scratch plan file** — `.develop-loop/<feature>.plan.md` in the main checkout, excluded
  through `.git/info/exclude`, never committed. Every card is written before the first dispatch.
- **Step cards** — id, title, depends, touches, do, tests, done-when, tier and size; the grammar
  is fixed, so a script can read it.
- **`plan_check.py`** — stdlib Python; errors for unknown or cyclic dependencies, missing
  bullets and paths nobody creates; conflicts over every unordered pair that lists one file,
  unless both list it with distinct `(after …)` anchors; then waves, the critical path and hot
  files (listed without an anchor); every run stamps each card heading and the plan title with
  its line count.
- **Waves → todo** — waves become todo phases between a contract phase and a finish phase; the
  orchestrator ticks a step only when its unit is committed after review.
- **Rolling dispatch** — a step starts once its dependencies are committed on the feature
  branch and a worktree slot is free; a checked plan has no two unordered steps sharing a
  file except at distinct anchors. The longest remaining chain goes first.
- **Pointer prompts** — implementer, fixer and reviewer prompts carry the step id, never the
  card text; the subagent greps the plan title and its card heading and reads exactly the
  stamped number of lines, no other card.
- **Resume from git** — unit commit subjects carry the step id (`S07 <title>`, after any prefix
  the repo requires), so an interrupted run rebuilds its todo list from the plan file, `git log`
  and `git worktree list`.

</details>

<details>
<summary><b>🔁 <code>implement-review-fix-loop</code></b> — implement, then loop review → fix until clean</summary>

<br>

For **all implementation work**: features, fixes, doc and test changes, batches from
`triage-findings`, accepted `optimize` changes; a small change runs the loop at its
smallest, never skips review. The orchestrator decides, gates and commits; subagents
implement, review and fix. Nothing is "done" on a subagent's word: the loop ends only on a
reviewer verdict (or a short cosmetic tail) **plus** a green full gate the orchestrator judged
itself.

- **Who runs which tests** — implementers and fixers run targeted tests only (the tests they
  add and the existing tests of the code they change); reviewers run only their own
  throwaway probes, never the project's tests; the orchestrator runs a round check (format,
  lint, build) each round and the full test suite once, after every unit passed all its
  review rounds, plus once for a refactor unit before feature units build on it.
- **Contract first** — open decisions are written down before any code; work is split into
  units ordered by risk, with disjoint file sets when they run in parallel.
- **Cause before fix** — a bug whose cause is unknown gets a diagnosis item first, on the Deep
  tier (Standard when the repro is reliable and the cause sits in one module); the orchestrator
  decides the fix from its result.
- **Architecture map before code** — when any redesign signal holds (no clear data owner,
  work around an existing mechanism, 2+ crates or modules touched, a concern carved out of
  mixed modules), checked and recorded in the decision record before any implementer
  runs, `dl-architect` maps where it belongs, what to reuse and delete, and whether a
  preparatory refactor makes it smaller, with both paths sized. It reads only the code
  around the change, never the whole project. A refactor reaching beyond the feature's
  files, changing a contract or growing the change goes to the user for approval; a
  chosen refactor lands first as its own behaviour-preserving unit.
- **Less code** — each unit has a size budget, measured with `git diff --numstat` every
  round and reported per unit; simplify requests and refactor units run in simplify mode
  (behaviour unchanged, net code lines down, the only binding budget; a refactor unit is
  accepted by the size its map or card states); other budgets
  are advisory; fixes that change no behaviour add no tests; implementers follow smallest-change
  rules and cut their own diff before reporting.
- **Design rethink** — only when a reviewer judges a redesign most probably necessary
  (findings share a structural root cause a different structure removes), `dl-architect`
  proposes a restructure, reading only the code the diff and findings touch; if it
  resolves the findings with less code or fewer concepts, the user approves or declines
  it, and the proposal's stated size becomes the restructure's acceptance test.
- **Loop size** — trivial, single unit or multi-unit: the size sets which steps apply
  (architecture map, decision record, worktree, reviewers, live check, live smoke, polish
  round); gate and review are never skipped.
- **Explicit severity scale** — critical / major / minor / nit, restated in every reviewer
  prompt; code the contract did not need counts as major.
- **Review lenses** — reviews work through twelve named lenses (intent, correctness,
  simplicity, concurrency, failure behaviour, blast radius, security, tests, performance,
  duplication, placement, docs and operability), split between two reviewers when the loop
  runs two; a finding needs a trigger or design evidence. Reviewers may write throwaway
  probes; a probe that proves a finding stays in the worktree, the finding points to it, and
  the fixer uses it as the repro and deletes it. What neither reading nor a probe settles is
  listed for the orchestrator to run, or reported as residual risk.
- **Diff plus blast radius** — findings count on changed lines and in the code the change
  affects (callers, callees, consumers, entry points, old code newly exposed) when the
  change causes, exposes or relies on the defect; units on a trust boundary get a threat
  model.
- **Convergence rule** — from round 2 on, only regressions, unmet requirements or defects on
  changed lines or in their blast radius block; everything else goes to a backlog instead
  of looping forever.
- **Per-round protocol** — implement → round check + spot-read → `git add -N` (so new files
  show in the diff) → live check when a visible surface changed → review of the diff and its
  blast radius (`TIER: keep | up`, `VERDICT: PASS | FIX`) → fix (the fixer triages and writes a
  handoff file the re-review reads) → round check →
  re-review → … → full gate once at the end; implement and fix run through `tiered-fanout`;
  fixes go to subagents, and the orchestrator edits only in the few cases the skill lists,
  such as the takeover round below. The reviewer writes its report to a file and returns a
  brief; reports and handoffs are files under `.dl/`, deleted at the end.
- **Reviewer upgrades the fixer** — reviewers always run on `opus-5-6:high`; a review that
  finds many problems in the developer's code sends the next round's findings that need
  the author's reasoning to a fresh agent one tier above the higher of the author's and the
  finding's current tier, or at the findings' own tier if that is higher.
- **Round cap** — three automatic fix rounds with tier escalation, then a takeover round:
  the orchestrator fixes the unit itself and has it reviewed again.
- **Worktrees** per unit when units run in parallel, or when the current checkout holds
  uncommitted changes the work does not build on, created and removed by the shipped
  `dl_git.py` helper (`wt-add`, `wt-rm`); ready-to-use
  [prompt templates](plugins/develop-loop/skills/implement-review-fix-loop/prompts.md) for
  reviewer, re-review and polish round.

</details>

<details>
<summary><b>🔀 <code>tiered-fanout</code></b> — develop or fix with model-tiered subagents</summary>

<br>

For the develop loop's implement and fix work — feature units, approved fixes, sweeps — on
parallel subagents without file collisions, wasted model spend, silent guessing, or a gate
that fails at the very end. On its own it only runs tests, the gate or deployments.

| Tier | Agent | Model:effort | Work |
|---|---|---|---|
| Light | `dl-implementer-light`, `dl-runner` | `haiku-5-5:high` | docs, simple tests, mechanical edits and call-site migrations, mechanical lint fixes, running tests, deployments |
| Standard | `dl-implementer-standard` | `sonnet-5-6:high` | small to medium coding work, new small primitives, missing test cases, dedupe helpers; no complicated algorithms |
| Deep | `dl-implementer-deep` | `opus-5-6:medium` | multi-module work, concurrency, complex algorithms, optimisations, large reasoning-heavy tasks, bugs with an unknown cause |
| Review | `dl-reviewer` | `opus-5-6:high` | every review in the loop; read-only apart from throwaway probes, its report file and backlog append on PASS |
| Architecture | `dl-architect` | `opus-5-6:high` | architecture map before code, design rethink proposals; read-only |

The Work column is a guide when unsure; the orchestrator classifies each item by its own
judgement of difficulty; fixes take the reviewer's fix-group class.

Each implementer's system prompt carries the rules every task needs (owned files only,
targeted tests only, no gate, no commit, smallest change and size measurement, reviewer
probes as repro, ask the parent, struggle handoff, report format); `dl-reviewer`,
`dl-architect` and `dl-runner` carry their limits, the ask rule and their report format.
Task prompts carry only the work.

- **Escalation ladder** — `haiku-5-5:high` → `sonnet-5-6:high` → `opus-5-6:medium`, one step
  at a time (a misclassified item goes straight to the tier its work needs), always to a fresh
  agent. Triggers: the agent itself struggles and sends a
  *struggle handoff* (its work, the struggle, what it tried) so a stronger model continues
  from its working tree; two failed fixes at one tier (red gate, unresolved finding or
  regression); a reviewer's `TIER: up`; or the orchestrator's own call.
- **One owner per file** — shared docs belong to one docs task or the parent; code tasks
  report the wording they need instead of editing the doc (with a plan: unordered cards share
  only paths both list with distinct `(after …)` anchors).
- **Fresh, small contexts for follow-ups** — a fix goes back to a live session only at the
  same or higher tier, in code it wrote, while its context is small; later rounds' test, lint
  and dedupe findings are tiered on their own.
- **Ask, don't guess** — every spawned agent asks the parent when unsure or blocked; the
  parent answers with a binding decision, an ownership change, an escalation, or a question
  to the user.
- **Self-contained tasks**, spawned **once, in one batch**; a report per item or fix group and per agent
  goes back to the loop.

</details>

<details>
<summary><b>📈 <code>optimize</code></b> — measured, one change at a time</summary>

<br>

For making something measurably better — speed, latency, memory, binary or index size,
build or test time, token or API cost — as a disciplined, possibly unattended loop.

- **Frame the goal** — objective metric, per-goal invariants, guardrail metrics, boundaries
  that need an operator decision, stop rules, autonomy.
- **Build the measuring stick** — baseline is a named commit in its own worktree;
  representative workloads; a measured noise floor.
- **Profile first**, then **one change per iteration**, each in a fresh worktree.
- **Accept only** when the metric moves outside the noise floor, in the predicted direction,
  on more than one workload — with every invariant and guardrail intact. Rejections are
  recorded like acceptances, so ideas are not retried.
- **Develop-loop review** — every accepted change goes through `implement-review-fix-loop`
  (from its review step) before merge; the invariants are re-checked after its fixes, and a
  fix on the measured path is re-measured. Needs the `develop-loop` plugin.
- **Stop rules** — candidates below ~10 % of their path, operator decisions needed, three
  rejections in a row, target met, or budget spent. The stop reason is always stated.

</details>

## 🧭 How they fit together

```mermaid
flowchart TD
    P[("findings: review report · scanner output")] --> T
    T["triage-findings<br/><i>verify · decide · select next batch</i>"] -- "next batch" --> L
    T -- "large work" --> TD
    S[/"spec / feature request"/] -- "large work" --> TD
    S -- "otherwise" --> L
    TD["task-decomposition<br/><i>contract · DAG · plan check · waves</i>"] -- "parallel units, rolling" --> L
    L["implement-review-fix-loop<br/><i>implement → gate → review → fix, until clean</i>"] -- "implement / fix items" --> F
    F["tiered-fanout<br/><i>difficulty → model tier, one owner per file</i>"] -- "reports, tiers, escalations" --> L
    F --> H["Light · haiku"] & M["Standard · sonnet"] & D["Deep · opus"]
    L -- "out of scope" --> B[("backlog.md")]
    B --> T
    T -. defer .-> B
    O["optimize<br/><i>profile → change → measure</i>"] -- "every accepted change" --> L
```

- Calls run one way: `triage-findings` or a spec → `task-decomposition` (large work only) →
  `implement-review-fix-loop` → `tiered-fanout`. The only path back up is `backlog.md`, which
  triage reads to select the next batch. `task-decomposition` writes no code: it plans and checks
  the steps; the loop runs each step as one unit.
- Inside the loop, `tiered-fanout` does the implement and fix steps; its agents never
  commit, and the loop owns the gate and the re-review. Outside the loop it only runs
  tests, the gate or deployments; every code or doc change goes through the loop.
- `optimize` keeps the timing loop serial; every accepted change goes through
  `implement-review-fix-loop` review before it is merged.

## 🧱 Principles

These run through every skill:

| | |
|---|---|
| **Evidence over assertion** | A finding is a claim until verified; a speed-up is a confound until a clean A/B confirms it. |
| **The orchestrator owns the gate** | Subagents implement, review and fix; only the orchestrator judges the gate (a cheap runner may execute it) and commits. |
| **Every change goes through the develop loop** | No change of any size lands without `implement-review-fix-loop`'s gate and review; only runs that change no files, and discarded `optimize` experiments, bypass it. |
| **Ask, don't guess** | Spawned agents that are unsure or blocked ask the orchestrator instead of working around the problem. |
| **Cheapest adequate model** | Work is tiered by difficulty; a struggling agent, two failed fixes at one tier, a reviewer's `TIER: up` or the orchestrator's call moves the item up the ladder instead of retrying it at the same tier. Reviewers always run on the strongest model. |
| **One owner per file** | Parallel work is partitioned so no two agents edit the same file at once; with a plan, two cards share a file only at distinct `(after …)` anchors, and registration lines follow a fixed insertion rule, merged at integration. |
| **Decisions are written down** | Open questions are settled before code; rejects, deferrals and accepted trade-offs carry their reasons. |
| **Loops must converge** | Explicit stop conditions, round caps and backlogs instead of endless polishing. |
| **Less code wins** | Size is measured every round; deletion comes before addition; a restructure that leaves simpler code is proposed to the user, never taken unilaterally. |
| **Operators decide trade-offs** | Rule exceptions, new dependencies and durability or security trade-offs are surfaced, never taken unilaterally. |

Every skill ends with a *pitfalls seen* section: failure modes observed in real sessions
that the procedure now guards against.

## 🗂️ Layout

```text
.
├── .claude-plugin/
│   └── marketplace.json            # marketplace catalogue (name: precedentlabs-skills)
├── scripts/
│   ├── lint.py                     # consistency lint: agent bodies, versions and descriptions, § references, model ids, BOMs
│   ├── test_dl_git.py              # unit tests for dl_git.py (stdlib unittest)
│   └── test_plan_check.py          # unit tests for plan_check.py (stdlib unittest)
└── plugins/
    ├── develop-loop/
    │   ├── .claude-plugin/plugin.json
    │   ├── agents/                 # dl-implementer-light|standard|deep, dl-reviewer, dl-architect, dl-runner
    │   └── skills/
    │       ├── triage-findings/SKILL.md
    │       ├── task-decomposition/
    │       │   ├── SKILL.md
    │       │   └── plan_check.py   # step-card checker: conflicts, waves, critical path
    │       ├── implement-review-fix-loop/
    │       │   ├── SKILL.md
    │       │   ├── dl_git.py       # worktree, size, snapshot/delta, integrate helpers
    │       │   └── prompts.md      # reviewer / re-review / polish-round templates
    │       └── tiered-fanout/SKILL.md  # tiers, agents, task templates, ask-the-parent rule
    └── optimization/
        ├── .claude-plugin/plugin.json
        └── skills/
            └── optimize/SKILL.md
```

## 🤝 Contributing a skill

1. Put it at `plugins/<plugin>/skills/<name>/SKILL.md` with `name` and `description`
   frontmatter (the description starts with "Use when…").
2. New plugin: add its `.claude-plugin/plugin.json` and an entry in
   [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json).
3. Bump the plugin `version` in both files when a skill changes.
4. Update the skill table and the plugin/skill counts in this README.
5. Agents: the three `dl-implementer-*` files share one body and differ only in `name`,
   `description`, `model` and `effort`; change the body in all three. A model change also
   goes into the oh-my-pi `modelRoles` snippet above. Skill and agent bodies name tiers,
   not models: model ids live only in the agent frontmatter, the agent table in
   `tiered-fanout` §4 and this README.
6. Run `python scripts/lint.py` before committing. It checks that the implementer bodies
   are identical, plugin versions and descriptions match in both files, no Markdown file or
   manifest starts with a UTF-8 BOM, every `§N` reference resolves, model ids appear only
   where step 5 allows, and this README's agent table and routing snippet match the agent
   frontmatter.

## 📄 License

[MIT](LICENSE) © Precedent Labs

---

<p align="center">
  <sub>Built by <a href="https://github.com/precedentlabs">Precedent Labs</a> · procedures earned the hard way, so your agents don't have to.</sub>
</p>
