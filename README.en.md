# agent-pap

**Personal Agent Protocol** — a full-flow protocol lab that turns "AI edits your code" into something measurable, reproducible, and auditable.

[中文](./README.md) · [Changelog](./CHANGELOG.md)

---

## What this is

The hard part of letting an AI modify your code isn't getting output — it's **knowing whether the output is any good**:

- It passed once. Was that skill, or luck?
- Tests are green. Is the code correct, or **are the tests not testing anything**?
- The model says "this can't be done." Is that a capability limit, or **a bug in your own pipeline**?

Each of those is turned into a mechanism here:

| Question | Mechanism |
|---|---|
| Does one pass count? | Golden set × repeated sampling, reporting both `p1` and `P3` |
| Does green count? | **Mutation testing**: break the code on purpose, check the assertions go red |
| Does "can't be done" count? | Force a code coordinate for the failure; "not capable" is a banned explanation |

---

## Architecture in one line

```
task → compiler(IR) → router → assemble system+user → executor(observe/mutate/verify) → five-step record
                          ↑
                 byte-frozen system block (the foundation of cache hits)
```

**Layers** (upper may call lower, never the reverse — enforced by tests):

| Layer | Contents |
|---|---|
| L0 | `build_system` / `envelope` — pure functions, system block byte-frozen |
| L1 | `compiler` / `router` / `session` |
| L2 | `runner` / `executor` / `code_anchors` / `llm` |
| L3 | `store` / `claims` / `ledger` / `progress` / `audit` / `handoff` |
| L4 | tool quality checks |
| L5 | `pipeline` / `regress` / `gate_selfcheck` / `step_run` |

---

## Three hard constraints (the foundation)

### 1. The system block is byte-frozen

Not a single byte of `build_system()` output may change. Change one and the cache hit rate goes to zero, doubling cost.

- Guarded by snapshot: `python3 tests/snapshot_tool.py --check`
- Report fields always go into the user block, never system

### 2. The executor recognizes only three actions

`observe` / `act` / `verify`. `act` defaults to `dry_run`; `risk=L2` never applies.
Emitting `<tool_call>` counts as a format error — one retry, then `FAIL(E_ACTION_CHANNEL)`.

### 3. Every conclusion carries its denominator

Any pass rate or hit rate in the README must carry `n=`, or a count, or "single run" **on the same line**.
Enforced by `tools/lint_numbers.py` — the commit is blocked otherwise.

---

## Measured results

### Golden pass rate

| Point | Result | Basis |
|---|---|---|
| First run | 29/60 = 48% | n=60, 20 cases × 3 runs |
| After retry-reason feedback | 54/60 = 90% | same |
| After three silent defects fixed | **60/60 = 100%** | n=60, 872 s, single model |

**Read the basis**: 3 runs per case only shows "this batch held", not "stable 100%".
All 60 results are `verify: PASS(1.000)`, not `NOT_RUN`.

### Mutation testing

| Scope | Result |
|---|---|
| Full (262 mutants) | **259/262 = 99%** |
| Gate sample (68 mutants) | **68/68 = 100%** |

All surviving mutants are "uncovered mutants" — the golden case only tests the branch its task touches. By design, not a defect.

### Cache

| Slot | system bytes | Hit rate | Structural ceiling |
|---|---|---|---|
| v_lean (default) | 686 B | — | — |
| v_project | 1943 B | 0.674 | 0.667 |
| v_rich | 3761 B | 0.834 | 0.830 |

`v_lean` stays the default: 6-turn cost 0.001003 vs 0.001232 CNY, quality 3/3 vs 0/3.

---

## Quick start

```bash
# All gates (nine of them, ~90 s)
bash run.sh

# Tests only
python3 -m pytest tests -q

# Golden set (deterministic, no model calls)
python3 golden/run.py

# Mutation testing
python3 tools/mutation_check.py --sample 3

# Against a real model
export PAP_API_KEY=sk-xxx
export PAP_BASE_URL=https://api.deepseek.com/v1
export PAP_OFFLINE=0
python3 pipeline.py --model=deepseek-flash --demo
```

---

## The nine gates (`run.sh`)

```
self-check      tests/snapshot_tool.py --check    system bytes unchanged
full chain      pipeline.py --demo                five steps complete
judge health    gate_selfcheck.py                 the judge judges correctly
false positive  experiments/audit_fp.py           0/14 wrong, 0/5 missed
golden health   tools/check_base_state.py         base must not already pass
number basis    tools/lint_numbers.py             conclusions carry n
mutation        tools/mutation_check.py           assertions catch errors
tests           pytest tests -q                   191 tests
```

---

## Layout

```
agent-pap/
├── build_system.py       L0: system assembly (byte-frozen)
├── envelope.py           L0: META/DELTA/NOTE three-zone envelope
├── compiler.py           L1: natural language → IR
├── router.py             L1: routing decisions
├── runner.py             L2: executor main loop
├── executor.py           L2: action execution (incl. replace_function)
├── code_anchors.py       L2: code anchors (files >40 lines go two-stage)
├── llm.py                L2: model calls (retry/timeout/offline switch)
├── store.py              L3: atomic counters
├── claims.py             L3: evidence ledger (hash change ⇒ STALE)
├── pipeline.py           L5: full-chain orchestration
├── golden/               20 golden cases + runner + repeat measurement
├── tests/                191 tests
├── tools/                gate scripts (lint / mutation / dependency graph)
├── docs/                 architecture, recording spec, roadmap
├── dsh/                  dsh-go adaptation (introduced in v0.0.2)
└── errors/               v0.9-era error archive (migrated to error-dataset)
```

---

## Versions

| Version | Content |
|---|---|
| **v0.0.1** | The original four files (LICENSE / README / CHANGELOG / .gitignore) |
| **v0.0.2** | First dsh-go adaptation (the `dsh/` directory) |
| v0.9 | Protocol lab: 24 modules, 162 tests, dependency graph, A-class acceptance |
| v1.0 | 20 golden cases, five-step record, repeat measurement, layer violations 7→0 |
| v1.1 | Observe cap of 2, `unsupported` split into subtypes, docstring-only replacement |
| v1.2 | Three silent defects, baseline 48%→100%, mutation testing |

See [CHANGELOG.md](./CHANGELOG.md).

---

## Design trade-offs (every one was paid for)

| Decision | Why |
|---|---|
| Byte-freeze the system block | Cache hits on 128-token boundaries; one changed byte kills the whole block |
| Two-stage anchors | For files >40 lines, send structure first, full text on demand — 71% context saved |
| Never prune the tool list | Measured: 12→1 tools dropped PASS from 30/30 to 26/30 |
| No 100% mutation requirement | Golden cases are targeted checks; demanding 100% invites filler assertions |
| "Not capable" is a banned phrase | Four times the model "couldn't", four times the pipeline had dropped information |

---

## Related repositories

- [error-dataset](https://github.com/renzehao2011-sys/error-dataset) — error archive (15 ERR + 3 AI-PAT + 3 ADR)
- [AgentCacheBoost](https://github.com/renzehao2011-sys/AgentCacheBoost) — earlier parent repo (this project was split out of it)

---

## License

MIT, see [LICENSE](./LICENSE).
