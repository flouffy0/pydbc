# Contracts

## v2 specification grammar

The v2 target grammar replaces string decorators with an opt-in @pyprove
decorator and lazy Nagini-style specification calls in function, method, loop
and class bodies. See [grammar.md](grammar.md) for the complete EBNF, typed
literals, quantifiers, invariants, variants, placement rules and diagnostics.
The v2 surface is a clean break: v0.1 string decorators are legacy and are
rejected during v2 migration.

## Legacy v0.1 string decorators

`pyprove` v0.1 uses string decorators:

```python
from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= x")
def double(x: int) -> int:
    return 2 * x
```

Decorators only attach immutable metadata (`__pyprove__`) and return the
exact original function. They never evaluate the contract strings, import the
CLI, touch the cache or start a backend.

## Portable expression subset

The v0 grammar supports literals (`bool`, `int`, `float`, `str`, `None`),
parameter names, `result` in `ensures`, `old(param)` in `ensures`,
parentheses, unary `+`/`-`/`not`/`~`, binary arithmetic and bitwise
operators, boolean `and`/`or`, comparisons, and direct calls to `abs`,
`min` and `max`. Attribute access, subscripts, lambdas, comprehensions,
keyword arguments, starred arguments and unknown calls are rejected fail-closed.

## v0 function subset

Only top-level synchronous functions with plain positional parameters and
simple scalar annotations (`int`, `float`, `bool`, `str`, `None`) are
supported. Defaults, varargs, keyword-only parameters, non-pyprove decorators,
loops, comprehensions, `try`, `with`, `raise`, `assert`, attribute/subscript
access and dynamic calls such as `eval`, `exec`, `getattr` make the function
`unsupported`; contracts are still extracted and reported.

`result` and `old` are reserved parameter names. `old(param)` snapshots a
parameter for postconditions.

## Canonical manifest

`pyprove manifest` emits `pyprove.manifest.v1` (canonical version
`pyprove.canonical.v1`) from CPython's AST without importing user code. Function
ids are `module.qualname`; contract ids are
`module.qualname:requires:ordinal` or `:ensures:ordinal`; the bundle id is
`module.qualname:contract`. Contract predicates are canonicalized with
`ast.unparse` and digested with SHA-256 over canonical JSON.

Extraction fails closed with a non-zero exit on syntax errors, malformed
contract decorators, unknown contract names and async/unsupported declarations
that carry contracts. A function outside the v0 subset is marked `supported:
false` with an explicit reason; it becomes `unsupported` evidence and never
`proved`.

## Typed preflight

Before a backend is invoked, `pyprove` generates typed shadow predicate modules
for supported contracts and runs `ty check` and `ruff check` on the project and
on the generated modules. A preflight failure exits 2 and is never reported as
`proved`. `ty` and `ruff` are gates and extraction constraints, not proof
engines.
