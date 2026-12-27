# agent-pap

**Personal Agent Protocol** — a **full-flow optimisation suite** that does six things at once:

**Prompt optimisation · Output optimisation · Context management · Tool pruning · Cache hit rate · Self-audit**

[中文](./README.md) · [Changelog](./CHANGELOG.md)

---

## Why this exists

Point optimisation doesn't work when you're building an AI agent.

Tune the prompt and the context fills up. Trim the context and the model starts guessing.
Add a self-audit and the audit itself burns tokens. **Every optimisation creates a new problem elsewhere.**

So the goal here isn't "make one thing good" — it's **making the six stop fighting each other**:
turn the whole chain into something measurable, reproducible and auditable, where every change
can be falsified by data.

Below is what each of the six actually did and what the measurements said — **including the failures**.

---

## 1. Prompt optimisation

### What we did

Separated the system block (control law + slot + envelope + tool table) from the user block
(task body + context), then ablated the system block segment by segment to find **which part
actually does any work**.

### Measured

| Ablation (n=6/cell) | Result |
|---|---|
| Full protocol system | **0/6** |
| Bare system | 6/6 |
| Structured user | 6/6 |

**The protocol system block was actively hurting.** Cutting it down segment by segment
(3 tasks x 1 sample per variant):

```
2100B → drop ENVELOPE 1064B (1/3) → drop ENVELOPE+TOOLS 705B (2/3)
                                    └ control law+slot 705B (3/3, identical condition)
```

The two 705B variants are the same bytes (`v_simple` has no CONTEXT PACK); the 2/3 vs 3/3
difference is model noise. The current default `v_lean` is 686B and was not measured in this
batch — the old "686B 3/3" line is not a result of this experiment. The current `v_lean` only has
the single-sample cross-domain result 2/6 (vs `v_simple` 0/6); see
[`docs/EARLY_OPTIMIZATION_AUDIT.md`](./docs/EARLY_OPTIMIZATION_AUDIT.md).

### Carrier effect

The same information works or doesn't depending on where it sits:

| Carrier | Success |
|---|---|
| Skeleton + key names in docstring | **25/30** |
| Minimal semantic slot | 19/30 |
| Skeleton only | 9/30 |
| Ban written at the end as ACCEPT | 9/30 |

**Written into structure, it works. Written at the end as a prohibition, it doesn't.**

> 2026-12-22 R3 rerun (coupon n=30 / numeric n=15): B and ACCEPT are both 28/30 and 15/15;
> the old "ACCEPT 9/30 vs B 25/30" did not reproduce. See `docs/R_SERIES_RECHECK.md`.

---

## 2. Output optimisation

### What we did

Forced a three-zone envelope instead of free prose:

```
=== META ===        structured fields (s / conf / next / intent / tokens_used / verify)
=== DELTA ===       what this turn changed
=== NOTE ===        one line of explanation
```

### Measured

| Metric (old `output_ab.py`, n=30/arm, single turn) | Result |
|---|---|
| Output length | **33.5% longer** (tokens_out median 2987 -> 3988) |
| PASS (same batch) | 11/30 -> 10/30 |
| Structural compliance (R1 rerun, n=30/arm) | B parse 28/30, check 28/30; old "3/3" had no raw data |
| Multi-turn intent drift (R1b, 31 model calls) | **0/31**; old "drift 0" had no archived script |

**The cost is explicit**: the envelope makes output a third longer.
The parser is guarded by unit tests, but the multi-turn benefit has not been measured on the
current runner. 2026-12-22 R1 rerun (n=30/arm): tokens_out median A 1544 -> B 1676
(+8.6%, old +33.5% did not reproduce), PASS 13/30 -> 14/30, B parse/check 28/30,
NOTE max 60. See [`docs/R_SERIES_RECHECK.md`](./docs/R_SERIES_RECHECK.md).

---

## 3. Context management

### What we did

Two things: **give the full text when it's needed, and don't when it isn't.**

**Two-stage anchors**: for files over 40 lines, the first `observe` returns structure only
(function names, signatures, line numbers, summaries); the full text comes on demand.

**Observation slimming**: `observe` returns only stat, with the body travelling separately in
`delta`, so two consecutive `observe` calls produce byte-identical user blocks — cache-reusable.

### Measured

| Technique | Effect |
|---|---|
| Two-stage anchors | 6420B → **1870B (-71%)**, still 3/3 |
| Observation slimming | 6906B → **70B** |

### A counter-example (the most valuable line in this file)

`ctx_delta["delta"] = list(expand)` — looks like it's passing the body. `list(dict)` returns the
**keys**.

So the model received `delta = ['src/coupon.py']` — a path name. **It never saw the source**, and
was guessing branch names from memory.

Fixed to `[expand[k] for k in expand]`: **g12 went from 0/3 (9–16 turns) to 3/3 (3–4 turns)**.

> Context management isn't "send less to save tokens" — it's **not dropping a single byte that was needed**.

---

## 4. Tool pruning

### What we did

Only two conditions have archived raw JSON: all 12 tools, and the "selected" condition that
kept only `act` (it also removed `observe`/`verify`). The two intermediate rows have no data.

### Measured (early negative result; caveat below)

| Condition | PASS (n=30) |
|---|---|
| 12 | **30/30** |
| act + verify | 29/30 (no raw JSON/script) |
| act + observe | 27/30 (no raw JSON/script) |
| act only | **26/30** |

**On the two conditions with raw data, 12 -> 1 lost 4/30.** The missing middle rows and the
removed capability boundary (observe/verify) mean this is not a monotonic dose-response result.

The 2026-12-21 re-check (6 tasks x 5 runs x 3 conditions, n=30 each) got full/core/selected =
30/30, with selected == core on these coupon tasks; it supports "remove unrelated tools while
keeping core capabilities", not "intelligent selection outside core". See
[`docs/TOOL_PRUNING_RECHECK.md`](./docs/TOOL_PRUNING_RECHECK.md).
2026-12-22 R2-ext (n=15/condition): three tasks carried sql_query/notify/git_commit triggers;
selected really picked core+1 non-core tool, but full/core/selected = 14/15, 15/15, 13/15.
No benefit evidence in this text-only tool-table setting; still not a real tool-call harness.

### What you can prune

You can prune **the size of observational data** (if it stays expandable). You cannot prune
**capability boundaries** (the tool list itself).

| Approach | Result |
|---|---|
| Prune the tool list (including observe/verify) | 30/30 -> 26/30 ❌ (early two-condition run) |
| Prune observation volume (two-stage kept) | works ✅ |
| Contract-preserving prune (922B → 656B) | PASS 29/30 ✅ |

**Semantic contracts** (units, rounding, order, bounds) **must never be pruned** — prune them and
the model starts inventing its own rules.

---

## 5. Cache hit rate

### What we did

First worked out how caching actually counts.

### The key facts

- Cache block size is **128 tokens**; **only whole blocks hit**
- Hit counts are always multiples of 128
- Hit-rate ceiling = `(blocks-1) / blocks` — **the first block can never hit**

So "is 0.5 hit rate bad?" can't be answered without computing the ceiling first.

### Measured

| Slot | system bytes | Hit rate | Structural ceiling |
|---|---|---|---|
| v_lean (default) | 686B | — | — |
| v_project | 1943B | 0.674 | 0.667 |
| v_rich | 3761B | 0.834 | 0.830 |

Every slot runs **at its ceiling**. There's nothing left to optimise.

### Conclusions

| Question | Answer |
|---|---|
| Use a huge system for a high hit rate? | **No.** v_lean: 6-turn cost 0.001003 CNY, v_rich 0.001232 — but quality 3/3 vs 0/3 |
| Does `prompt_cache_retention` help? | **No such field.** D18 closed `no_such_param`: 0.658 is the 384/584 structural ceiling, not a window issue; off by default |
| Can total hit rate stand in for quality? | **No.** It's an arithmetic ratio `system/(system+user)`, unrelated to quality |

**The only valid metric is "system-block hit rate ≥ 98% of the structural ceiling."**
2026-12-22 R7 rerun (6 hops/slot + tiny-user probes) reproduced v_lean hit 0 and
v_project/v_rich 384/896 with old system-segment rates 0.674/0.834; old 0.93 still not reproduced.

### Hard constraint

Not a single byte of `build_system()` output may change — one byte and the whole block misses,
doubling cost. Guarded by snapshot tests: `python3 tests/snapshot_tool.py --check`

---

## 6. Self-audit

### What we did

The most meta of the six: **make the project able to check whether its own checks work.**

Four self-audits:

| Mechanism | What it checks |
|---|---|
| Golden-set health | Does the base state **already pass**? (then it tests luck, not skill) |
| Mutation testing | Break the code on purpose — do the assertions **go red**? |
| Judge health | Does the judge judge correctly? (0/14 false positives, 0/5 misses) |
| Five-step record | compile/route/assemble/execute/record — missing a line means not passed |

### Why mutation testing

"Golden passes" and "assertions work" are two different things:

- Golden passes → the model **wrote it correctly**
- Mutant killed → the model **writing it wrong would be caught**

Only the first is half the picture.

### Measured

| Item | Result |
|---|---|
| Golden-set health | First run caught **3/20 passing from the start** |
| Mutation (full, 262) | **259/262 = 99%** |
| Mutation (gate sample, 68) | **68/68 = 100%** |

The 3 survivors are all "uncovered mutants" (the golden case only tests the branch its task
touches). By design — **we do not chase 100%**.

### What this audit caught

It caught `assert obs.obs_rounds if False else True` — **a tautology that ran on a file and tested
nothing**.

It had been sitting in the remote repository unnoticed, because **it was green**.

---

## How the six fit together

```
                        ┌─ 1. Prompt ────────→ system cut down to 686B
                        ├─ 2. Output ────────→ three-zone envelope, parseable
   full-flow ───────────┼─ 3. Context ───────→ two-stage anchors, full text on demand
   optimisation         ├─ 4. Tool pruning ──→ prune volume, not capability
                        ├─ 5. Cache ─────────→ byte-freeze protects the hit rate
                        └─ 6. Self-audit ────→ checks whether the checks work
                                              ↑
                                    this one backstops the other five
```

**Without the sixth, the first five run on vibes.**

---

## All measurements

### Golden pass rate

| Point | Result | Basis |
|---|---|---|
| First run | 29/60 = 48% | n=60, 20 cases × 3 runs |
| After retry-reason feedback | 54/60 = 90% | same |
| After three silent defects fixed | **60/60 = 100%** | n=60, 872 s, single model |

**Basis note**: 3 runs per case only shows "this batch held", not "stable 100%".
All 60 are `verify: PASS(1.000)`, not `NOT_RUN`.

### Three silent defects

Three times the model "couldn't" — three times the pipeline had dropped information:

| Defect | Truth |
|---|---|
| `bad_source_retry` didn't feed back the reason | Model guessed; 178 retries into the same wall |
| Wrong function name treated as "add new" | Silently appended to the file, returned `applied: True` |
| `list(expand)` passed keys only | **Model never saw the body of any file over 40 lines** |

---

## Quick start

```bash
# 19 gates (~145 s)
bash run.sh

# Individually
python3 -m pytest tests -q                    # 496 tests
python3 golden/run.py                         # 26 golden cases (deterministic, no model calls)
python3 tools/mutation_check.py --sample 3    # mutation testing

# Against a real model
export PAP_API_KEY=sk-xxx
export PAP_BASE_URL=https://api.deepseek.com/v1
export PAP_OFFLINE=0
python3 pipeline.py --model=deepseek-flash --demo
```

---

## The 19 gates

| # | Check | Guards against |
|---|---|---|
| 1 | `tests/snapshot_tool.py --check` | system byte drift |
| 2 | `pap.pipeline --demo` | broken full chain |
| 3 | `pap.gate_selfcheck` | the judge judging wrong |
| 4 | `experiments/audit_fp.py` | false positives |
| 5 | `tools/check_base_state.py` | golden cases passing from the start |
| 6 | `tools/lint_numbers.py` | conclusions without a denominator / negative conclusions without a sample |
| 7 | `tools/lint_todo.py` | TODO two views inconsistent (same item checked in one, unchecked in the other) |
| 8 | `tools/check_ledger_honesty.py` | ledger shape: tokens only come from `Result` |
| 9 | `tools/check_ledger_tokens.py` | ledger data: modeled kinds must not have all-zero tokens |
| 10 | `tools/check_db_side_effect.py` | running the gate touches the production DB (ERR-024) |
| 11 | `tools/profile_check.py` | tier exceeded or red line crossed |
| 12 | `tools/check_exp_log.py` | experiment logs missing commit/seed, or `commit=unknown` over half |
| 13 | `tools/check_experiments.py` | experiments with criteria not persisted |
| 14 | `experiments/concurrency_check.py` | concurrent write loss / DB unusable after kill -9 |
| 15 | `tools/chain_audit.py` | values lost while the process looks normal |
| 16 | `tools/mutation_check.py` | assertions that test nothing |
| 17 | `tools/lint_golden.py` | golden design rules (structure / determinism / fresh reference solution) |
| 18 | `tools/qfp.py` | review quality: false positives / misses / localization / keeping correct parts |
| 19 | `pytest tests -q` | everything else |

> The gate count is cross-checked against the commands in `run.sh` by
> `tools/lint_numbers.py`; a mismatch fails the gate (ERR-019).

---

## Layout

```
agent-pap/
├── build_system.py       L0  system assembly (byte-frozen)      ← 1, 5
├── envelope.py           L0  three-zone envelope                 ← 2
├── compiler.py           L1  natural language → IR
├── router.py             L1  routing
├── runner.py             L2  executor main loop                  ← 3
├── executor.py           L2  action execution (replace_function)
├── code_anchors.py       L2  code anchors (>40 lines, two-stage) ← 3
├── llm.py                L2  model calls
├── store.py              L3  atomic counters
├── claims.py             L3  evidence ledger (hash change ⇒ STALE)
├── pipeline.py           L5  full-chain orchestration
├── golden/               26 golden cases (6 are ≥150 lines) + repeat measurement     ← 6
├── tools/                gate scripts (lint / mutation / deps)    ← 6
├── tests/                496 tests
├── docs/                 architecture, recording spec, roadmap
├── dsh/                  dsh-go adaptation (since v0.0.2)
└── errors/               v0.9 error archive (moved to error-dataset)
```

---

## Design trade-offs (each one was paid for)

| Decision | Why |
|---|---|
| Byte-freeze the system block | Cache hits on 128-token blocks; one changed byte kills the block |
| Two-stage anchors instead of full text | 71% context saved, and detail is still reachable |
| Never prune the tool list (default) | Early 12->1 run lost 4/30 but also removed observe/verify; R2 re-check only supports removing unrelated tools while keeping core |
| No 100% mutation requirement | Golden cases are targeted; demanding 100% invites filler assertions |
| "Not capable" is a banned phrase | Four times "couldn't", four times the pipeline dropped information |
| Accept 33.5% longer output | Buys a parseable three-zone structure; multi-turn benefit not yet measured on the current runner |

---

## Versions

| Version | Content |
|---|---|
| **v0.0.1** | The original four files |
| **v0.0.2** | First dsh-go adaptation |
| v0.9 | Protocol lab: 24 modules, 162 tests, dependency graph, A-class acceptance |
| v1.0 | 20 golden cases, five-step record, repeat measurement, layer violations 7→0 |
| v1.1 | Observe cap of 2, `unsupported` split into subtypes |
| v1.2 | Three silent defects, baseline 48%→100%, mutation testing |
| v1.3 | Chain audit: catching "value lost but the log looks fine" |
| v1.4 | Graded profiles: conservative / standard + three red lines |
| v1.5 | Parameter sensitivity scan: 4 params, 2 insensitive, 2 unmeasurable |

See [CHANGELOG.md](./CHANGELOG.md).

---

## Related repositories

- [error-dataset](https://github.com/renzehao2011-sys/error-dataset) — error archive (19 ERR + 5 AI-PAT + 3 ADR)
- [AgentCacheBoost](https://github.com/renzehao2011-sys/AgentCacheBoost) — earlier parent repo

## License

MIT, see [LICENSE](./LICENSE).
