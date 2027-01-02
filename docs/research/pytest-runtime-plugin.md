# Pytest runtime contract-check integration (research)

Status: research only (item-2372, issue #68). This document changes no
production code, test or dependency. It records options, evidence and a
recommendation for a later ADR.

Date: 2027-01-02. Base commit: e366bab6d4eaebeebb197b1060ba336b1cacf0cb
(`dev`), worktree `/home/fluffy/workspace/experimental/pyprove-wt-68`.

Question: should pyprove ship a pytest integration that runs its opt-in
runtime contract checker (`pyprove.runtime.check_contracts`) while tests
exercise `@pyprove` targets, and if so under which constraints and packaging?

## Recommendation

Implement it later, behind a new ADR, as a thin opt-in layer outside the core
distribution (a separate `pyprove-pytest` distribution preferred), default
off, selected per test by a marker plus an ini option naming the modules to
instrument. Land a plain wrapper API before the pytest layer, and cache the
extracted clause bundle first: `check_contracts` re-reads and re-parses source
on every call (measured below at 0.79-1.08 ms per call for a two-clause
function, against 0.0007 ms for a direct call).

Never map a runtime observation to `proved`, never write runtime results into
the manifest, report or cache, and keep `pytest` out of `pyproject.toml:9`
(`dependencies = []`).

The runtime checker's scope (function prologue `requires`/`ensures` only; no
methods, classes, attributes or loop clauses) is compatible with such a narrow
hook. The item's stop condition - "runtime checker scope cannot cover a
feasible hook without violating zero-dependency core" - is therefore not
triggered; section 7 records the reasons.

## 1. What the checker does today

`src/pyprove/runtime.py` (804 lines) is opt-in and is not imported by
`import pyprove`: `src/pyprove/__init__.py` (47 lines) exports only contract
and spec helpers.

`check_contracts` (`src/pyprove/runtime.py:757-804`) runs five stages:

1. `extract_contract_bundle(func)` (`runtime.py:667-755`) reads the function
   source with `inspect.getsource` and `ast.parse` (`runtime.py:574-586`),
   parses the prologue `requires`/`ensures` clauses with
   `parse_spec_expression` (`runtime.py:588-633`) and returns a
   `ContractBundle`.
2. binds the arguments with `inspect.signature` (`runtime.py:764-773`).
3. evaluates every `requires` clause (`runtime.py:774-784`).
4. calls the function (`runtime.py:785`).
5. evaluates every `ensures` clause with `result`/`old` bindings
   (`runtime.py:786-804`).

It fails closed with `ContractEvaluationError` (`runtime.py:67`) on methods and
classes (`runtime.py:58`), attribute/heap access (`runtime.py:59`), loop
invariants and variants (`runtime.py:60`), type-domain quantifiers
(`runtime.py:308-311`) and any node or call outside the evaluator allowlist
(`runtime.py:432-498`). A violated clause raises `ContractViolation`, an
`AssertionError` subclass (`runtime.py:63`).

Evaluation is restricted, which matters for the security question:

- Imports are stdlib only: `ast`, `inspect`, `operator`, `textwrap`,
  `collections.abc`, `dataclasses`, `typing`, plus `pyprove.contracts`,
  `pyprove.grammar`, `pyprove.spec` (`runtime.py:5-22`).
- Expressions are parsed with `ast.parse(..., mode="eval")`
  (`runtime.py:512,539,778,797`); that is the parser mode, not the `eval`
  builtin. `grep -n 'eval(\|exec(' src/pyprove/runtime.py` exits 1.
- Dispatch is an allowlist with a raising fallback (`runtime.py:465-498`).
- Calls are limited to specification helpers, five safe builtins
  (`_SAFE_CALLS`, `runtime.py:56`) and pure/predicate callables declared in the
  target's own module globals (`_pure_call_registry`, `runtime.py:635-665`);
  keyword and starred calls are refused (`runtime.py:432-441`).
- Quantifier domains must be finite iterables and `range(...)` is allowed only
  inside a quantifier domain (`runtime.py:308-347`).

Documentation anchors: `docs/contracts.md:26-45`, `docs/grammar.md:73-78`,
`docs/v2-coverage.md:20`, `README.md:23-25`. Existing coverage:
`tests/runtime/test_runtime.py` (14 test functions) and
`tests/runtime/test_contracts.py` (8 test functions), 29 collected tests;
`tests/runtime/test_contracts.py:90` asserts that importing `pyprove` pulls
neither the orchestrator nor the adapters.

### Measured cost

Measured on 2027-01-02 with CPython 3.13.13, 5 timeit batches of 500 calls,
`/tmp/opencode/item2372/bench3.py`:

| invocation | median ms/call | samples (ms/call) |
| --- | --- | --- |
| direct `double(3)` | 0.0007 | 0.0019, 0.0008, 0.0007, 0.0007, 0.0006 |
| `extract_contract_bundle(double)` | 0.5452 | 0.6704, 0.7248, 0.5452, 0.4661, 0.4790 |
| `check_contracts(double, 3)` | 0.9252 | 0.8022, 1.0836, 0.9252, 0.7851, 1.0484 |

The fixture is the two-clause `double` from `bench.py` (one `requires`, one
`ensures`). Extraction is 59% of the steady-state cost and repeats on every
call because `check_contracts` has no bundle cache (`runtime.py:759`). A single
cold batch of 2000 calls measured 3.5266 ms/call in this session, so first-call
effects dominate; plan with the steady-state numbers. A plugin that wraps every
call in a suite multiplies suite time by roughly 1300x for this shape; that is
why caching is a prerequisite.

`evaluate_contract_expression` (`runtime.py:501-545`) is the cheaper primitive
when parsed clauses are already available.

## 2. Runtime checks versus static proof

Statuses are defined in `docs/statuses.md:5-15`; `runtime_only` never satisfies
the strict `proved` gate (`docs/statuses.md:53-59`). Static proof is produced
by `pyprove verify`, which extracts a canonical v2 manifest with CPython's AST
without importing user code and drives out-of-process adapters
(`README.md:26-30`).

| aspect | static `pyprove verify` | runtime `check_contracts` |
| --- | --- | --- |
| artifact | manifest v2 and report statuses | an exception or a return value, nothing persisted |
| coverage | all inputs in the backend fragment | only values passed in this run |
| vocabulary | `proved`, `bounded_proved`, `failed`, ... | no status; a violation is a failure |
| supported shapes | backend capability-gated | function prologue `requires`/`ensures` |
| unsupported shape | `unsupported` status | `ContractEvaluationError` |
| imports user code | no (AST-only extraction) | yes (the module under test) |
| cost | seconds to minutes | ~1 ms per call, no cache |

Rules that follow for any integration:

- Do not persist runtime observations. The manifest v2 schema has no field for
  them, and no status may be promoted to `proved` from a passing run.
- Surface violations as test failures (`ContractViolation` is already an
  `AssertionError`) and evaluation failures as visible errors; never skip.
- Do not label a function `runtime_only` from one call. A single call says
  nothing about other inputs; if a report ever consumes runtime evidence it
  needs a separate, explicitly labelled result.

Unlike `deal`, which documents that `python -O` disables contracts, the checker
has no `__debug__` guard (`grep -n '__debug__' src/pyprove/runtime.py` exits 1).
A plugin inherits that and must not claim that `-O` disables pyprove checks.

## 3. Integration options

### O1 - marker-gated `pytest_pyfunc_call`

Mechanism: implement `pytest_pyfunc_call(pyfuncitem)` and, for items carrying
`@pytest.mark.pyprove_runtime`, call
`check_contracts(pyfuncitem.obj, **pyfuncitem.funcargs)`, then return `True`.
The hook is `firstresult`, so the plugin owns the call (pytest reference
documentation). The marker must be registered because the project already runs
with `--strict-markers` (`pyproject.toml:96-98`).

Value: checks contracts attached to the test function itself. Test functions
are rarely `@pyprove` targets, so the value is small.

Risk: the plugin re-implements the default call protocol (fixtures, async,
parametrization), so a mistake changes every marked test; async test functions
would break because `check_contracts` is synchronous.

Verdict: not worth shipping alone.

### O2 - opt-in wrapping of selected modules (autouse fixture or `pytest_runtest_call`)

Mechanism: an ini option such as `pyprove_runtime_modules = ["pkg.mod"]` plus a
marker; while a marked test runs, resolve each module with `importlib`, wrap
every module-level function whose `get_pyprove_target` (`src/pyprove/spec.py:196-199`)
is present and enabled, and restore the original attributes afterwards.
pytest's `monkeypatch` fixture undoes attribute changes after the requesting
test, including after a failure (pytest monkeypatch documentation); the plugin
may also save and restore explicitly inside a `pytest_runtest_call` hook.

Value: the only option that exercises the contracts of the code under test with
the values the tests already pass. It covers the large set of typed functions
that no prover handles today, which is the gap runtime checking exists to
fill.

Risks to state in the ADR:

- identity: inside the test `module.f is not original_f`; references captured
  at import time, aliases in other modules and default arguments keep the
  unwrapped callable.
- subset: methods, classes, attributes, loop clauses and type-domain
  quantifiers raise `ContractEvaluationError`; the plugin must skip
  non-function targets and async/generator functions rather than turn them
  into errors.
- cost: about 1 ms per wrapped call plus extraction; a suite that calls a
  wrapped function thousands of times becomes seconds slower.
- concurrency: module attributes are process-global; `pytest-xdist` workers are
  safe (separate processes), threads are not.
- double wrapping: re-entrant fixtures or nested plugins must detect an
  existing wrapper and not stack checks.
- introspection: `functools.wraps` copies `__dict__`, so the
  `__pyprove_target__` attribute survives (`src/pyprove/spec.py:12,121`); the
  wrapper must close over the original function, otherwise
  `inspect.getsource` reads the plugin's source instead of the target's.

Verdict: the only design with useful value; implement behind an ADR, with a
cached bundle and per-module opt-in.

### O3 - import hook in the typeguard style

Mechanism: instrument the import of named packages and expose a
`--pyprove-runtime-packages` option, as typeguard's pytest plugin does with
`--typeguard-packages` plus ini configuration.

Value: automatic coverage of imported targets.

Risk: the largest blast radius (import machinery, editable installs, reloads,
coverage tools) and new code in the import path, contradicting "import pyprove
is inert" (`tests/runtime/test_contracts.py:90`).

Verdict: reject.

### O4 - plain wrapper, no pytest

Mechanism: a public wrapper helper (for example `pyprove.runtime.wrap_contracts`)
that returns a callable forwarding to `check_contracts`; users opt in in
application code, a fixture or their own test bootstrap.

Value: most of O2's value without a plugin or packaging surface; it works with
unittest, hypothesis and any runner, and leaves the zero-dependency core
untouched.

Risk: public API addition and the same identity/subset caveats. A
`@pyprove(runtime=True)` option instead would change `PyproveTarget`
(`src/pyprove/spec.py:19-30`), the manifest v2 target records and the schema,
so a separate helper is preferable.

Verdict: recommended first increment.

### O5 - CLI test runner

Mechanism: `pyprove verify --run-tests` imports and runs tests. Value: none
that the other options miss. Risk: it breaks the AST-only, no-user-import
extraction boundary and the CLI exit-code contract (`docs/cli.md`). Verdict:
reject.

## 4. Security: no eval/exec regression

The integration needs no new evaluation or execution primitive. It can only
call `check_contracts` (or a cached variant of it) on callables the test
process has already imported and trusts. Evidence run on 2027-01-02 in the
worktree (exit codes in section 8):

- `grep -n 'eval(\|exec(' src/pyprove/runtime.py`: exit 1, no such call.
- `grep -rn '^import pytest\|^from pytest' src/pyprove`: exit 1. The six
  "pytest" matches under `src/` are report-format names, docstrings and a skip
  directory, not an import.
- `grep -n 'subprocess\|socket\|urllib\|http\|requests\|open('
  src/pyprove/runtime.py`: exit 1, no I/O or network.
- The wrapper layer adds `functools.wraps` and a closure; it adds no parser,
  dispatcher or subprocess.

What changes for a user who opts in:

- Contract expressions come from the source under test, so they have the trust
  level of the code the test imports; the plugin crosses no trust boundary and
  is not a sandbox.
- `check_contracts` executes declared pure/predicate callables from the target
  module's globals (`runtime.py:635-665,453-460`); that is user code by design
  and the ADR must state it.
- `inspect.getsource` needs readable source and fails closed with
  `ContractEvaluationError` when it is missing (`runtime.py:574-580`); it never
  falls back to `eval`.
- The plugin must not introduce `importlib.reload`, `runpy`, `subprocess`,
  `socket` or file writes; a future test can assert that by scanning the plugin
  module text. It must not import `pyprove.cli`, `pyprove.cache` or
  `pyprove.adapters`.

Residual risk: a plugin that silently swallowed `ContractEvaluationError`
would hide unsupported contracts; the ADR should make fail-closed visibility a
test property.

## 5. Dependency and entry-point setup

Core invariants today:

- `pyproject.toml:9`: `dependencies = []`.
- `docs/backends.md:5-7,24-26`: zero runtime dependencies; `Requires-Dist`
  absent from production wheels.
- `docs/ci.md:120-122`: release verification asserts an empty runtime
  `requires_dist`.
- `tests/runtime/test_contracts.py:90`: import isolation.

pytest discovery facts:

- pytest loads third-party plugins from the `pytest11` entry point group, in
  the documented form `[project.entry-points.pytest11] name = "module"`
  (pytest writing-plugins documentation). The plugin is imported once per run,
  can be audited with `pytest --trace-config` and disabled with `-p no:name`
  (pytest plugin documentation).
- PEP 621 declares entry points once per distribution in
  `[project.entry-points]`, with one level of sub-tables per entry point group;
  `optional-dependencies` has no entry point mechanism. An extra therefore
  cannot add a pytest entry point to the core wheel.

Packaging designs:

| design | metadata | effect on core | verdict |
| --- | --- | --- | --- |
| separate `pyprove-pytest` distribution | own `Requires-Dist: pyprove`, `pytest`; `[project.entry-points.pytest11]` | core wheel untouched; zero-dependency core and empty `requires_dist` preserved | recommended |
| `pytest11` entry point in the core wheel | no new `Requires-Dist`, but the plugin module ships in the core | the plugin is imported by every pytest run wherever pyprove is installed; needs the `Framework :: Pytest` classifier; escape hatch is `-p no:<name>` | only with explicit owner approval |
| documented conftest snippet | none | none | fallback for one project, not a feature |

Notes for either design:

- The plugin module imports `pytest` and `pyprove.runtime` only; it must not
  import the CLI, cache, protocol or adapters.
- Take the supported pytest range from what the project tests (the dev group
  pins `pytest==9.2.0` in `pyproject.toml`) and re-check hook names against the
  pytest reference before the ADR is accepted.
- Register the marker in `pytest_configure` or through the `markers` ini
  option, because `--strict-markers` is enabled (`pyproject.toml:96-98`).
- Keep runtime checking out of `pyprove.manifest.v2`; a test-only plugin needs
  no schema change.

## 6. Recommended future item and ADR scope

Recommended order:

1. ADR: opt-in only; wrapper helper first; separate distribution; marker and
   ini names; function-only subset; failure mapping; no status, manifest or
   cache writes; async, generator and method exclusion; supported pytest
   range.
2. Checker prerequisite: cache the clause bundle (or expose a wrapper that
   extracts once) with a benchmark of the per-call cost, because extraction is
   59% of the measured cost.
3. `pyprove.runtime.wrap_contracts` (or the ADR's chosen name) and its tests.
4. `pyprove-pytest` plugin and tests: an unmarked test stays untouched; only
   enabled module-level functions are wrapped; a violation becomes a test
   failure; an evaluation error stays visible; attributes are restored after a
   failure; `pytest` is absent from core `dependencies`; `requires_dist` stays
   empty; import isolation is preserved.
5. How-to documentation and a limitations page stating that a passing runtime
   check is not proof and never satisfies the strict gate.

Non-goals: import hook, auto-wrapping every function, automatic statuses,
report integration, backends or network use.

Rejection triggers to record in the ADR:

- If scope grows to methods, attributes or loop clauses, the checker must grow
  first; keep the plugin out until it does.
- If wrapping cannot stay opt-in per module, the identity and cost risks are
  unbounded; reject.
- If the plugin needs pytest in the core `Requires-Dist` or in `src/pyprove`,
  reject (zero-dependency boundary, `docs/backends.md:5-7`).

## 7. Stop-condition assessment

The item says: "stop and report if runtime checker scope cannot cover a
feasible hook without violating zero-dependency core; say so explicitly."

Not triggered. The checker's restrictions limit which clauses a hook can
evaluate, not how the hook is packaged. A marker-gated wrapper (O2) or a plain
wrapper (O4) needs:

- no new evaluator and no new dependency in the core;
- no change to `pyproject.toml:9` if it ships as a separate distribution;
- no change to the AST-only extraction path or the manifest schema.

The restrictions do constrain value: methods, classes, attributes and loop
clauses cannot be checked, async and generator functions must be excluded, and
the per-call cost is real. Those limits are documented above and belong in the
ADR; none of them forces pytest into the core.

## 8. Local evidence and commands

Run in `/home/fluffy/workspace/experimental/pyprove-wt-68` on 2027-01-02:

| command | exit | result |
| --- | --- | --- |
| `grep -n 'eval(\|exec(' src/pyprove/runtime.py` | 1 | no matches |
| `grep -rn '^import pytest\|^from pytest' src/pyprove` | 1 | no matches |
| `grep -n 'subprocess\|socket\|urllib\|http\|requests\|open(' src/pyprove/runtime.py` | 1 | no matches |
| `grep -n '__debug__' src/pyprove/runtime.py` | 1 | no matches |
| `uv run --frozen pytest tests/runtime -q` | 0 | 29 passed in 0.92s |
| `PYTHONPATH=src uv run --frozen python /tmp/opencode/item2372/bench3.py` | 0 | numbers in section 1 |

The item's acceptance command is
`test -f docs/research/pytest-runtime-plugin.md && grep -q 'accessed'
docs/research/pytest-runtime-plugin.md`; it exits 0 for this document.

## 9. Sources

pytest documentation below is the "stable" channel as served on the access
date; the repository pins pytest 9.2.0 in the development group. All URLs were
accessed on 2027-01-02; the `accessed` column is the `accessed_at` value the
item requires.

| # | Source | URL | accessed | Supports |
| --- | --- | --- | --- | --- |
| 1 | pytest API reference, hooks | https://docs.pytest.org/en/stable/reference/reference.html | 2027-01-02 | `pytest_pyfunc_call` is `firstresult`; `pytest_runtest_call`; `pytest_addoption`; `pytest.hookimpl` |
| 2 | pytest: writing plugins | https://docs.pytest.org/en/stable/how-to/writing_plugins.html | 2027-01-02 | `pytest11` entry point form; `Framework :: Pytest`; conftest usage |
| 3 | pytest: how to use plugins | https://docs.pytest.org/en/stable/how-to/plugins.html | 2027-01-02 | `-p no:NAME` deactivation; `--trace-config` plugin listing |
| 4 | pytest: how to mark test functions | https://docs.pytest.org/en/stable/how-to/mark.html | 2027-01-02 | `--strict-markers` and the `markers` ini option |
| 5 | pytest: fixtures | https://docs.pytest.org/en/stable/how-to/fixtures.html | 2027-01-02 | autouse fixtures as the plugin activation mechanism |
| 6 | pytest: monkeypatch | https://docs.pytest.org/en/stable/how-to/monkeypatch.html | 2027-01-02 | attribute changes are undone after the requesting test |
| 7 | pytest: writing hook functions | https://docs.pytest.org/en/stable/how-to/writing_hook_functions.html | 2027-01-02 | `firstresult` semantics; `tryfirst`/`trylast` ordering |
| 8 | Typeguard 4.8.0 user guide | https://typeguard.readthedocs.io/en/stable/userguide.html | 2027-01-02 | opt-in pytest plugin with `--typeguard-packages` and ini configuration (prior art) |
| 9 | Typeguard repository pyproject.toml | https://raw.githubusercontent.com/agronholm/typeguard/master/pyproject.toml | 2027-01-02 | `pytest11` entry point precedent |
| 10 | icontract 2.7.3 documentation | https://icontract.readthedocs.io/en/latest/ | 2027-01-02 | runtime checking is decorator-based; the inspected pages name no pytest integration |
| 11 | icontract repository setup.py | https://raw.githubusercontent.com/Parquery/icontract/master/setup.py | 2027-01-02 | no `pytest11` entry point declared |
| 12 | Deal: Runtime | https://deal.readthedocs.io/basic/runtime.html | 2027-01-02 | runtime contract checking semantics; `-O` disables deal contracts |
| 13 | PEP 621, entry points | https://peps.python.org/pep-0621/ | 2027-01-02 | `[project.entry-points]` is per distribution, one level of sub-tables |
| 14 | pyproject.toml specification | https://packaging.python.org/en/latest/specifications/pyproject-toml/ | 2027-01-02 | canonical `[project]` key list, including `entry-points` and `optional-dependencies` |
| 15 | Python: inspect | https://docs.python.org/3/library/inspect.html | 2027-01-02 | `inspect.getsource` returns source text or raises `OSError`/`TypeError` |
| 16 | Python: ast | https://docs.python.org/3/library/ast.html | 2027-01-02 | `ast.parse(source, mode="eval")` parses to an AST node |
