# ADR pyprove/0018: @pyprove opt-in decorator plus lazy Nagini-style literal specification calls

---
id: pyprove/0018
title: "@pyprove opt-in decorator plus lazy Nagini-style literal specification calls"
status: accepted
date: 2027-01-01
decided_by: owner (2027-01-01)
source: ~/.opencode/plan/plan-2027-01-01-pyprove-grammar-readme.md
---

Historical record migrated in item-2302 from the source plan. Only the
recorded historical content is preserved; missing standard sections are marked
not recorded rather than reconstructed.

## Problem
Context: Existing pyprove contracts are string decorators (@requires("..."),
@ensures("...")). String contracts are valid Python but mix a text DSL with
Python and leave no place for loop/class annotations without comments or
decorators. Nagini shows that ordinary Python calls inside bodies are readable
and valid Python, but direct arguments would evaluate expressions at runtime
and can raise or execute contracts, violating pyprove's metadata-only/
no-runtime-eval guarantee. Python cannot add new keywords without breaking
valid Python source.

## Criteria
Not recorded in the historical source.

## Options
Not recorded in the historical source.

## Decision
Owner accepted lazy lambdas, variant naming and clean break. Add @pyprove(opts...)
as the single opt-in target/configuration decorator for functions, methods and
classes. All contract clauses in the new style are literal no-op calls at
defined positions, with lazy lambdas as arguments:
requires(lambda: EXPR), ensures(lambda: EXPR), invariant(lambda: EXPR) in loop
bodies, invariant(lambda self: EXPR) in class bodies, variant(lambda: MEASURE)
uniformly at the head of loop bodies and in the prologue of recursive functions
(Eiffel/Why3-style single well-founded measure, integer or tuple; no separate
decreases keyword; boolean quantifiers are not measures). Quantifiers/helpers
are literal calls: forall(domain_or_type, lambda x: EXPR), exists(...),
implies(a, b), iff(a, b), old(EXPR), result() untyped or result(Type) typed
result placeholder usable only in ensures, typed(value, Type),
let(value, Type, lambda x: EXPR). No strings, no comment annotations, no
per-clause decorators. The new grammar is opt-in via target decorator; unmarked
functions/methods are not obligations. Vanilla CPython execution performs only
no-op calls/lambda creation and never evaluates contract expressions. Clean
break: v0.1 string decorators and v1 manifests are rejected by v2 with an
explicit migration diagnostic; no legacy compatibility path.

## Rules
No separate Rules section exists in the historical source; the Decision is
binding as written.

## Check
Historical evidence is recorded in the source plan; no separate Check section
exists in the source.

## Consequences
Extractor/runtime/preflight read lambda AST from source; runtime check_contracts
must resolve/validate source AST rather than arbitrary lambda execution;
docs/README must distinguish v1 and v2; adapters lower v2 calls to backend
syntax. If owner prefers direct Nagini expressions without lambdas, an ADR-018
alternative must define a source-transformation/import-hook or accept runtime
evaluation; not recommended.

Affected paths/packages/APIs/data: Not recorded in the historical source.

## Revisit when
Not recorded in the historical source.
