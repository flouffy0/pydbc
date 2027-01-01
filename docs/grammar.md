# pyprove v2 specification grammar

This document is the complete target grammar for the pyprove v2 specification
surface. It is written in English ASCII. The v2 surface is a clean break from
the v0.1 string decorators: v2 rejects @requires("..."), @ensures("...") and
v1 manifest files with an explicit migration diagnostic.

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
  `result(Type)` ascribes its type when the return annotation is absent
  or too generic.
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
method `pyprove`. Nested classes and inherited invariants are not covered
automatically in the initial v2 implementation and fail closed when present.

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
    literal     ::= bool | int | float | str | "None"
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

Grammar version: pyprove.contract.v2. Canonical version:
pyprove.canonical.v2. Manifest schema: pyprove.manifest.v2 only (clean break).
Diagnostic families: invalid placement, missing clause, invalid type,
unresolved type/field, non-pure or dynamic expression, capture/rebinding,
unsupported control flow, unsupported backend capability, v1 migration.

## Backend capability requirements

Each adapter advertises which v2 features it can encode: typed literals,
bounded quantifiers, type-domain quantifiers, loops, invariants, variants,
recursive measures, methods, classes and structs/dataclass fields. If a
feature is not advertised, verification returns unsupported with a diagnostic
and never upgrades the obligation to proved. The strict proved gate continues
to require complete unbounded proved evidence with no assumptions or trusted
items.
