# Contracts

See the [tutorial](tutorial.md), [how-to guides](how-to.md) and
[documentation reference](reference.md) for starting paths.

## v2 specification grammar

The v2 surface is a clean break from v0.1 string decorators. Only
`@pyprove` (or `@pyprove(options...)`) opts a function, method or class into
verification. Contract clauses are literal no-op calls in the body; every
clause argument is a lazy lambda, so normal CPython execution never evaluates
the specification expression.

See [grammar.md](grammar.md) for the complete EBNF, type grammar, placement and
scope rules, typed literals/results, quantifiers, invariants, variants,
diagnostics, versions and backend capability requirements.

```python
from pyprove import ensures, pyprove, requires, result


@pyprove
def double(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    return 2 * x
```

## Runtime surface

- `requires(lambda: EXPR)`, `ensures(lambda: EXPR)`,
  `invariant(lambda: EXPR)` and `variant(lambda: MEASURE)` are no-op
  wrappers. Ordinary calls create closures but never evaluate the expression.
- `forall`, `exists`, `implies`, `iff`, `let`, `old`, `result` and
  `typed` are specification-only helpers. Evaluating them outside a deferred
  specification fails closed with `SpecificationUsageError`.
- The decorator validates options and attaches only immutable target metadata;
  it returns the exact original function or class and does not import the CLI,
  cache or adapters. Target selection accepts either `backend="id"` or an
  ordered `backends=("a", "b")` list; both in one decorator are rejected,
  entries must be unique non-empty strings, and method options override class
  defaults.
- `pyprove.runtime.check_contracts` is opt-in and extracts v2 clauses from
  the callable's source AST. It evaluates finite bounded quantifiers, typed
  built-in/container literals, declared pure/predicate calls, `old`/`result`
  and safe builtins with a restricted AST interpreter (no `eval` and no
  arbitrary calls). It fails closed on type domains, attributes/heap state,
  methods/classes and loop invariants/variants.

## Clean break and migration

v0.1 string decorators (`@requires("...")`, `@ensures("...")`) are rejected
at definition time by the runtime helpers and by extraction with
`PYPROVE-MIGRATION-V1`. v1 manifests (`pyprove.manifest.v1`) are rejected by
the manifest diff loader with the same migration code. There is no dual
syntax path: rewrite contracts as `@pyprove` targets with lazy body calls and
regenerate manifests.

## Supported v2 subset

- Top-level synchronous functions, instance methods and class targets, plus
  `@pyprove(pure=True)` / `@pyprove(predicate=True)` declarations callable
  from contracts.
- Plain positional parameters without defaults. Parameters must be annotated;
  `self` and `cls` are allowed unannotated on methods. Return annotations are
  required except for `__init__` (treated as `None`).
- Types: scalar built-ins, `list`, `tuple`, `dict`, `set`, `Optional`,
  unions with `|`, qualified user types and generic user types; struct/dataclass
  fields come from class annotations and `self` assignments.
- Function/method bodies: assignments, branches, returns, `while`/`for`
  loops with loop-head invariants and variants, and supported expressions.
  Unsupported constructs (async, generators, comprehensions, `with`, `try`,
  `raise`, `assert`, imports, nested functions/classes, dynamic calls) mark
  the target `supported: false` or raise a structured diagnostic.
- Classes: `@pyprove` activates the class invariant and verifies `__init__`
  plus public instance methods defined directly in the class body; method
  `@pyprove` overrides class options; `enabled=False` opts out. Private,
  static and class methods need an explicit method decorator. Nested classes
  and class inheritance fail closed.
- Loop/recursion termination: every loop needs an `invariant(...)`; `while`
  and non-finite `for` loops need a `variant(...)`; recursive functions need
  a prologue `variant(...)`. Measures are non-negative integer expressions or
  lexicographic tuples, never boolean formulas or quantifiers.
- `result()` / `result(Type)` and `old(EXPR)` are allowed only in
  `ensures`. `old` is lowered with a snapshot (CrossHair) or `Old` (Nagini)
  where supported; adapters that only support parameter snapshots return
  `unsupported` for non-parameter `old(EXPR)`.

## Core support versus backend-limited proof

Extraction and the canonical manifest accept the full v2 surface described
above. That is separate from proof capability: each adapter declares
`v2_features` and the core gate turns missing features into `unsupported`
evidence before invocation. Quantifiers, loop invariants, variants/recursion,
methods/classes/class invariants, field access, struct returns and
pure-contract calls are core grammar features whose proof support depends on
the selected backend's measured scope. The mock adapter advertises all feature
names only as a conformance fixture and is not a proof engine; mock-only
features are listed explicitly in [backends.md](backends.md) and
[v2-coverage.md](v2-coverage.md). See [grammar.md](grammar.md) for the
supported-versus-backend-limited split and
[research/typed-kernel-probe.md](research/typed-kernel-probe.md) for probe
evidence.

## Canonical manifest v2

`pyprove manifest` emits `pyprove.manifest.v2` with
`contract_version: pyprove.contract.v2` and
`canonical_version: pyprove.canonical.v2` from CPython's AST without importing
user code. The manifest contains `functions`, `classes`, `diagnostics`,
closure/declaration digests and `static_closed`.

Each function and class target records `backend` (single-backend shorthand)
and an ordered `backends` list of candidate backend ids, plus timeout,
preflight, options, pure, predicate and enabled flags. Function ids are
`module.qualname` (methods such as `app.Counter.add`);
contract ids are `module.qualname:requires:0`,
`:ensures:0`, `:invariant:0`, `:variant:0` or
`:class_invariant:0`; the bundle id is `module.qualname:contract`.
Class invariants attached to a method carry the same canonical expression
under the method's contract id. Canonical predicates use `ast.unparse` and
SHA-256 over canonical JSON; loop invariants/variants record their loop
ordinal.

Extraction fails closed with a non-zero exit on parse errors, v0.1 string
contracts, malformed clauses, invalid placement, unknown names/types/fields,
shadowing binders and missing invariants/variants where required. A target
outside the supported v2 subset is marked `supported: false` with an explicit
reason and becomes `unsupported` evidence; it never becomes `proved`.

## Backend capability gate

Each adapter descriptor declares `v2_features` (the extraction feature and
clause-kind names it supports). Before invoking an adapter, the core compares
each obligation's required features with that list. A missing feature produces
`unsupported` evidence with `PYPROVE-UNSUPPORTED-CAPABILITY`; unsupported
features can never be upgraded to `proved`. See
[adapter-protocol.md](adapter-protocol.md) and [backends.md](backends.md).

## Diagnostics and evidence

Diagnostics carry a stable code, message, severity and optional source
location (`path`, `line`, `column`, `function_id`, `obligation_id`).
When an adapter omits location fields, the core fills them from the extracted
obligation record. Diagnostics may also carry optional structured `witness`
and `details` objects; they are preserved in JSON, validated by the report
schema, rendered in human output, and never required for `proved`. Older
payloads without those fields remain valid. Default `human` output renders
diagnostics inside pytest-like `FAILURES`/`RULES`/`PREFLIGHT`/`EXTRACTION`
sections; `--format detailed` renders the full detailed obligation blocks.
Evidence stays fail-closed and strict-gate semantics are unchanged.

## Typed preflight

Before a backend is invoked, `pyprove` generates typed shadow predicate modules
for supported contracts and runs `ty check` and `ruff check` on the project and
on the generated modules. Predicates for methods/struct types or unsupported
annotations are skipped to stay standalone and type-checkable. A preflight
failure exits 2 and is never reported as `proved`. `ty` and `ruff` are gates
and extraction constraints, not proof engines.
