# v2 grammar coverage brief (2027-01-01)

## Scope decision (ADR-018, ADR-019)

pyprove v2 replaces v0.1 string decorators with the opt-in `@pyprove`
target decorator, lazy body clause calls and typed specification helpers. The
clean break rejects v0.1 string decorators and v1 manifests with explicit
migration diagnostics. Extraction, manifest v2, safe runtime checking,
preflight predicates, adapter capability gates and harness lowerings share the
same restricted AST grammar.

| Area | Implemented scope | Evidence |
| --- | --- | --- |
| Target surface | `@pyprove` and `@pyprove(options...)` on functions, methods and classes; options merge and backend/timeout/options routing | tests/extract, tests/adapters/test_target_options.py |
| Clauses | `requires`, `ensures`, `invariant`, `variant` in function/method prologues, loop heads and class body head | tests/extract, tests/grammar |
| Expressions | lazy clauses, bounded and type-domain quantifiers, `implies`/`iff`, `let`, `typed`, `old(EXPR)`, `result()`/`result(Type)`, containers, field access validated against resolved struct types | tests/grammar, tests/runtime |
| Loop/recursion rules | loop invariants and variants, finite `for range` rules, recursive prologue variants, missing/duplicate/placement diagnostics | tests/extract, tests/adapters |
| Classes/structs | class invariant extraction, `__init__` and public instance methods, private/static/class explicit rules, dataclass field typing, fail-closed inheritance/nested classes | tests/extract, tests/adapters |
| Manifest v2 | `pyprove.manifest.v2`, `pyprove.contract.v2`, `pyprove.canonical.v2`, classes/targets/features/loop records, strict v1 rejection | tests/extract, tests/rules, tests/docs, schemas/manifest.schema.json |
| Runtime | opt-in source-AST checking with finite quantifiers, typed builtin/container literals, declared pure/predicate calls, old/result; fails closed on type domains, heap/struct, methods and loop clauses | tests/runtime |
| Adapter capabilities | required `v2_features` descriptor list, core pre-invocation capability gate, adapter-level gates, complete scope/status semantics preserved | tests/adapters, tests/protocol, tests/e2e |

## Reference adapter capability matrix

| Feature | CrossHair | ESBMC | Touchstone | Nagini | Mock fixture |
| --- | --- | --- | --- | --- | --- |
| `requires`/`ensures`/`result`/`old`/`typed_literals`/`let`/`connectives` | yes | yes | yes | yes | yes |
| non-parameter `old(EXPR)` | yes (snapshot) | unsupported | unsupported | yes (`Old(EXPR)`) | yes |
| quantifiers / type-domain quantifiers | unsupported | unsupported | unsupported | yes | yes |
| finite `for` loop invariants | unsupported | unsupported | unsupported | yes | yes |
| while/for variants, recursive variants | unsupported | unsupported | unsupported | unsupported | yes |
| methods/classes/class invariants/field access | unsupported | unsupported | unsupported | unsupported | yes |
| struct/dataclass returns and field contracts | unsupported | unsupported | unsupported | unsupported | yes |
| pure-contract calls | unsupported | unsupported | unsupported | unsupported | yes |

The mock adapter is a conformance fixture and never a real proof engine. All
real capability mismatches return `unsupported` with diagnostics and never
`proved`.

## Deterministic stub evidence

Command: `uv run python scripts/run_backend_corpus.py --stub --output artifacts/backend-corpus/stub-matrix.json`.

- Corpus: 37 cases x 4 backends x 1 run = 148 observations.
- Result: 0 classification mismatches, 0 forbidden `proved`, 0 invalid
  witness replays, 0 invalid diagnostic replays, 0 unstable statuses; stub
  matrix passed and is deterministic.
- Artifact: `artifacts/backend-corpus/stub-matrix.json`.
- New v2 cases: `v2_typed_result`, `v2_forall_implies`,
  `v2_loop_invariant`, `v2_class_method`, `v2_struct_return`,
  `v2_negative_bad`, `v2_while_variant`, `v2_recursive_variant`.

## Real backend evidence

Command: `uv run python scripts/run_backend_corpus.py --real` with fixed
`PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8` and isolated `TMPDIR`
outside `/tmp` (the shell environment does not force `PYTHONWARNINGS=error` on
external tools, which emit Python 3.13 deprecation warnings).

- Corpus: 37 cases x 4 backends x 2 runs =
  296 observations; pinned backends: crosshair 0.0.119, esbmc 9.0.2, nagini 1.3.1, touchstone 1.62.0.
- Result: 0 classification mismatches,
  0 forbidden `proved`, 0 invalid witness replays,
  0 invalid diagnostic replays, 0 unstable statuses,
  0 unstable observations; `matrix_stable: true`;
  `passed: true`.
- Run wall times: 574.55 s, 677.40 s (both <= 900 s; total 1251.95 s;
  `within_wall_threshold: true`).
- Manifest CPython witnesses checked: 10.
- Environment: Python 3.13.13, Linux-7.3.11-arch1-2-x86_64-with-glibc2.44.

New v2 case verdicts (identical across both runs):

| Case | crosshair | esbmc | touchstone | nagini |
| --- | --- | --- | --- | --- |
| `v2_class_method` | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `v2_forall_implies` | `unsupported` | `unsupported` | `unsupported` | `proved` |
| `v2_loop_invariant` | `unsupported` | `unsupported` | `unsupported` | `proved` |
| `v2_negative_bad` | `failed` | `failed` | `failed` | `failed` |
| `v2_recursive_variant` | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `v2_struct_return` | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `v2_typed_result` | `unknown` | `bounded_proved` | `proved` | `proved` |
| `v2_while_variant` | `unsupported` | `unsupported` | `unsupported` | `unsupported` |

The 29 pre-existing fixtures were migrated to v2 lazy clause syntax and
retain their documented proved/failed/unsupported classification; the full
measured table is in `docs/research/backend-corpus-matrix-v2.md`.

## Limits

Evidence covers only the declared narrow corpus and pinned development
backends; it is not an external-tool soundness claim. Variants, methods/classes
and struct contracts are grammar-level features with fail-closed backend
capability gates. Hermetic tests remain authoritative for the strict gate,
cache, docs and production-isolation behavior.
