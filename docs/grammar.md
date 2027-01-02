# pyprove v2 specification grammar

This document is the complete target grammar for the pyprove v2 specification
surface. It is written in English ASCII. The v2 surface is a clean break from
the v0.1 string decorators: v2 rejects @requires("..."), @ensures("...") and
v1 manifest files with an explicit migration diagnostic.

See the [tutorial](tutorial.md), [how-to guides](how-to.md) and
[documentation reference](reference.md) for starting paths.

## Supported core grammar versus backend-limited features

The grammar has two distinct layers; do not assume that syntax accepted by the
core is provable by every backend.

- **Core grammar (extraction and manifest)**: the complete v2 surface below is
  parsed, validated and serialized by CPython's AST without importing user code.
  Required feature names are attached to each obligation for capability gating.
- **Runtime checking subset**: `pyprove.runtime.check_contracts` is narrower
  than extraction: it supports finite bounded quantifiers, typed built-in and
  container literals, declared pure/predicate calls, `old`/`result` and safe
  builtins, and fails closed on type domains, attributes/heap state,
  methods/classes and loop invariants/variants.
- **Backend-limited proof surface**: adapters advertise `v2_features` and gate
  every obligation before invoking their tool. Missing features become
  `unsupported` with `PYPROVE-UNSUPPORTED-CAPABILITY` and can never become
  `proved`. Quantifiers (especially type-domain quantifiers), loop invariants,
  variants/recursion, methods/classes/class invariants, field access, struct
  returns and pure-contract calls are accepted by the core but are supported
  only where a real backend advertises them in its measured scope.
- **Conformance-only features**: the mock adapter advertises all v2 feature
  names for pipeline tests and is not a proof engine. Features that only the
  mock fixture advertises (variants/recursion, methods/classes/class
  invariants, field access, struct returns and pure-contract calls) are not
  real backend capabilities. See [backends.md](backends.md) and
  [v2-coverage.md](v2-coverage.md) for the measured matrix and probe evidence.

## Surface model

Only one decorator opts a Python object into verification:

`@pyprove` or `@pyprove(options...)`

It may decorate a top-level function, an instance method, or a class. An
unmarked function or method is not an obligation. Contract clauses are literal
no-op calls placed in the body; they are not decorators and not comments. Every
clause argument is a lazy lambda so ordinary CPython execution creates a
closure or no-op call without evaluating the specification expression.

The package exposes the literal helpers `requires`, `ensures`,
`invariant`, `variant`, `forall`, `exists`,
`implies`, `iff`, `let`, `old`, `result` and
`typed`. Expression helpers are specification-only: calling them outside
a deferred specification lambda fails closed.

Targets declared with `@pyprove(pure=True)` or `@pyprove(predicate=True)`
are specification callables: contracts may call them by name, and the opt-in
runtime checker resolves only such declared callables from the function
globals. Adapters that cannot encode pure calls report them as unsupported.

## Placement

- Function or method prologue, before executable statements:
  `requires(lambda: EXPR)`, `ensures(lambda: EXPR)` and, for a
  recursive function, `variant(lambda: MEASURE)`.
- Loop body head, before executable statements:
  `invariant(lambda: EXPR)` and `variant(lambda: MEASURE)`.
- Class body head: `invariant(lambda self: EXPR)`.
- Multiple invariant/requires/ensures clauses are conjoined in source order.
- `old(EXPR)` and `result()` / `result(Type)` are allowed
  only in `ensures` clauses. `result` denotes the return value;
  `result(Type)` overrides the return type inferred from the function
  annotation, for example for struct/dataclass field access.
- Binder names of `forall`, `exists` and `let` are local to
  their lambda. They must not capture or rebind outer names. No arbitrary
  attribute writes, dynamic calls, imports, eval/exec, or mutation are allowed
  in specification expressions.

## @pyprove options

`@pyprove(backend="nagini", timeout_ms=120_000, preflight=True,
options={...}, pure=False, predicate=False, enabled=True)`

- `backend`: optional backend id override for this target.
- `timeout_ms`: positive integer timeout override.
- `preflight`: optional boolean preflight override.
- `options`: optional mapping of adapter options.
- `pure`: declares a specification/pure function callable from contracts.
- `predicate`: declares a boolean specification predicate.
- `enabled`: false explicitly excludes a target or method.

Class semantics: `@pyprove` on a class activates the class invariant and
verifies `__init__` plus public instance methods defined directly in the
class body. Class options are defaults; a method `@pyprove(...)`
overrides them; `enabled=False` opts out. Private methods (leading
underscore), `staticmethod` and `classmethod` need an explicit
method `@pyprove`; class invariants are not attached to static/class methods.
Nested classes and inherited classes fail closed with explicit diagnostics.
Target options are carried in the manifest and applied per obligation when
verification routes to a backend; preflight is enabled when any selected
target requires it.

Runtime checking: `check_contracts` extracts clauses from source, checks
requires before the call and ensures after it. It supports bounded finite
quantifiers, typed built-in/container literals, declared pure/predicate calls,
`old(EXPR)`/result semantics over immutable parameter values and safe builtins.
It fails closed on type-domain quantifiers, attributes/heap state,
methods/classes and loop invariants/variants.

## Complete EBNF

Types:

    type        ::= "int" | "float" | "bool" | "str" | "None"
                  | "list" "[" type "]"
                  | "tuple" "[" type ("," type)* "]"
                  | "dict" "[" type "," type "]"
                  | "set" "[" type "]"
                  | "Optional" "[" type "]"
                  | type "|" type
                  | qualified_name ( "[" type ("," type)* "]" )?

Typed literals and typed result placeholders:

    typed_call  ::= "typed" "(" expr "," type ")"
    result_expr ::= "result" "(" ")" | "result" "(" type ")"
    old_expr    ::= "old" "(" expr ")"
    let_expr    ::= "let" "(" expr "," type "," "lambda" binder ":" expr ")"

Quantifiers and connectives:

    quantifier  ::= "forall" "(" domain "," "lambda" binder ":" expr ")"
                  | "exists" "(" domain "," "lambda" binder ":" expr ")"
    domain      ::= expr | type
    implies     ::= "implies" "(" expr "," expr ")"
    iff         ::= "iff" "(" expr "," expr ")"

Expressions:

    expr        ::= literal | name | typed_call | result_expr | old_expr
                  | let_expr | quantifier | implies | iff
                  | unary | binary | compare | bool | pure_call
                  | attribute | subscript
                  | list_literal | tuple_literal | dict_literal | set_literal
    literal     ::= bool | int | float | str | "None"
                  | list_literal | tuple_literal | dict_literal | set_literal
    unary       ::= ("+" | "-" | "not" | "~") expr
    binary      ::= expr ("+" | "-" | "*" | "/" | "//" | "%" | "**"
                         | "&" | "|" | "^" | "<<" | ">>") expr
    compare     ::= expr ("==" | "!=" | "<" | "<=" | ">" | ">="
                         | "is" | "is not" | "in" | "not in") expr
    bool        ::= expr ("and" | "or") expr
    pure_call   ::= ("abs" | "min" | "max" | "len" | pure_name)
                    "(" [expr ("," expr)*] ")"
    attribute   ::= expr "." name
    subscript   ::= expr "[" index (":" index?)? "]"

Clause placements:

    function_spec ::= "requires" "(" "lambda" ":" expr ")"
                    | "ensures" "(" "lambda" ":" expr ")"
                    | "variant" "(" "lambda" ":" measure ")"
    loop_spec     ::= "invariant" "(" "lambda" ":" expr ")"
                    | "variant" "(" "lambda" ":" measure ")"
    class_spec    ::= "invariant" "(" "lambda" "self" ":" expr ")"
    measure       ::= integer_expr | tuple_measure
    tuple_measure ::= "(" measure ("," measure)+ ")"

Semantic rules:

- Quantifier domains are either finite iterable expressions (range, list,
  slice) or explicit types. Type-domain quantifiers (forall(int, lambda ...),
  exists(Model, lambda ...)) range over all values of the type and are
  backend capability-gated; safe runtime evaluation supports finite domains
  only and fails closed on type domains.
- Empty domains use standard logic: forall is true, exists is false.
- A variant is a well-founded integer expression or a lexicographic tuple of
  integer expressions. It must be non-negative and strictly decrease on each
  iteration or recursive call. Variants are never boolean quantifier formulas.
- `let(value, Type, lambda x: body)` binds x with type Type in body.
- `typed(value, Type)` ascribes a type to a literal or expression, for
  example typed(0, int), typed([], list[Node]), typed(None, Node | None), or
  typed(result(), Model).
- `result(Type)` ascribes the return value type; when omitted, the
  function return annotation is used. Struct/dataclass fields may be read on
  typed values: result(Summary).total. Unknown fields or unresolved types fail
  closed.
- Pure/specification calls must name a target declared with `@pyprove(pure=True)`
  or `@pyprove(predicate=True)`; arbitrary calls, dynamic calls, lambda escape,
  comprehension and attribute writes fail closed.
- Collection literals (lists, tuples, dicts, sets) may appear in
  specifications, for example `typed([], list[Node])` and `let((1, 2), tuple[int, int], ...)`.
- Runtime checking supports finite bounded domains, builtin/container type
  ascriptions, declared pure/predicate calls, `old`/`result` and safe builtins.
  Type-domain quantifiers, attribute/heap access, methods/classes and loop
  clauses are rejected by the runtime checker; adapters may still verify them
  when advertised in `v2_features`.
- All specification expressions must be pure and total for the safe runtime
  evaluator; unsupported operations fail closed. Proof backends may prove
  richer total expressions once advertised in their capability descriptor.

## Example (target v2 syntax)

    from dataclasses import dataclass
    from pyprove import ensures, forall, implies, invariant, let, pyprove
    from pyprove import requires, result, typed, variant


    @dataclass(frozen=True)
    class Summary:
        total: int
        count: int


    @pyprove(backend="nagini", timeout_ms=120_000)
    def summarize(values: list[int], n: int) -> Summary:
        requires(lambda: n >= 0 and n <= len(values))
        requires(lambda: forall(int, lambda i: implies(0 <= i and i < n, values[i] >= 0)))
        ensures(lambda: result(Summary).count == n)
        ensures(lambda: result(Summary).total >= typed(0, int))
        ensures(lambda: let(n, int, lambda count: result(Summary).count == count))
        total = 0
        i = 0
        while i < n:
            invariant(lambda: 0 <= i <= n)
            invariant(lambda: total >= 0)
            invariant(lambda: forall(range(i), lambda j: values[j] >= 0))
            variant(lambda: n - i)
            total += values[i]
            i += 1
        return Summary(total, i)

## Diagnostics and versions

Grammar version: `pyprove.contract.v2` (manifest field `contract_version`).
Canonical version: `pyprove.canonical.v2`. Manifest schema:
`pyprove.manifest.v2` only (clean break), with `functions`, `classes`,
`diagnostics`, closure/declaration digests and `static_closed`.

Stable diagnostic codes include:

- `PYPROVE-MIGRATION-V1`: v0.1 string decorators or v1 manifest rejected.
- `PYPROVE-EXTRACT-001`..`004`: parse, async/unsupported declaration, missing
  annotation and extraction failures.
- `PYPROVE-CONTRACT-OPTION`, `PYPROVE-CONTRACT-LAMBDA`: invalid `@pyprove`
  options or non-lambda clause arguments.
- `PYPROVE-CONTRACT-PLACEMENT`, `...-RESULT`, `...-OLD`: clause or helper
  used outside its permitted position/context.
- `PYPROVE-CONTRACT-UNKNOWN-NAME`, `...-UNKNOWN-TYPE`, `...-UNKNOWN-FIELD`,
  `...-ATTRIBUTE`: unresolved names, types, fields or non-struct attributes.
- `PYPROVE-CONTRACT-SHADOW`: quantifier/let binder shadows an outer name.
- `PYPROVE-CONTRACT-MISSING-INVARIANT`, `...-MISSING-VARIANT`,
  `...-DUPLICATE-VARIANT`, `...-VARIANT-PLACEMENT`, `...-MEASURE`: loop and
  recursion termination requirements.
- `PYPROVE-CONTRACT-CALL`, `...-OPERATOR`, `...-LITERAL`, `...-TYPE`,
  `...-UNSUPPORTED`: expression purity, operator, literal, type or construct
  rejection.
- `PYPROVE-UNSUPPORTED-CAPABILITY`: core gate for features missing from the
  adapter's `v2_features` descriptor list.

## Backend capability requirements

Each adapter descriptor advertises `v2_features` (and `item_kinds` /
`contract_features`) covering clause kinds and v2 feature names such as
`requires`, `ensures`, `result`, `old`, `typed_literals`, `let`,
`connectives`, `quantifiers`, `type_domain_quantifiers`, `loops`,
`loop_invariants`, `variants`, `recursion`, `methods`, `classes`,
`class_invariant`, `field_access`, `structs` and `pure_calls`. The core
refuses to send an obligation with a missing feature and records
`unsupported` with `PYPROVE-UNSUPPORTED-CAPABILITY`; adapters also gate
before invoking their tool. A feature is never upgraded to `proved` when it
is unsupported. The strict proved gate continues to require complete
unbounded proved evidence with no assumptions or trusted items.

Current reference capability profiles (measured scope and evidence are in
[backends.md](backends.md), [v2-coverage.md](v2-coverage.md) and
[research/typed-kernel-probe.md](research/typed-kernel-probe.md)):

- CrossHair, ESBMC and Touchstone: base scalar clauses
  (`requires`, `ensures`, `result`, `old`, `typed_literals`, `let`,
  `connectives`); CrossHair handles arbitrary `old(EXPR)` snapshots while
  ESBMC/Touchstone accept only parameter `old(param)`. Quantifiers, loops,
  methods/classes, structs, field access and pure calls are unsupported.
- Nagini: base clauses plus quantifiers (finite and type-domain) and finite
  `for` loop invariants (`Invariant`). Termination variants/recursive variants,
  methods/classes, class invariants, field access, struct returns and pure
  calls are unsupported.
- Mock (conformance fixture only): advertises all v2 feature names for
  pipeline/status tests and is not a proof engine.
