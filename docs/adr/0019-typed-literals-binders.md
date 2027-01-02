# ADR pyprove/0019: Optional typed literals, typed binders and typed result/struct grammar

---
id: pyprove/0019
title: Optional typed literals, typed binders and typed result/struct grammar
status: accepted
date: 2027-01-01
decided_by: owner (2027-01-01)
source: ~/.opencode/plan/plan-2027-01-01-pyprove-grammar-readme.md
---

Historical record migrated in item-2302 from the source plan. Only the
recorded historical content is preserved; missing standard sections are marked
not recorded rather than reconstructed.

## Problem
Context: Scalar inference is ambiguous for empty collections, None, generic
containers, type-domain quantifiers and struct/dataclass return values. Nagini
exposes ResultT(type), Let(expr, type, lambda), Forall(type, lambda) and
Exists(type, lambda); Dafny/ACSL/SPARK type binders and result values in their
grammars.

## Criteria
Not recorded in the historical source.

## Options
Not recorded in the historical source.

## Decision
Add optional type ascriptions and typed binder domains to the v2 grammar while
keeping untyped scalar expressions valid: typed(value, Type) for
literals/expressions (typed(0, int), typed([], list[Node]), typed(None, Node |
None), typed(result(), Model)); typed quantifier domains forall(Type, lambda x:
...)/exists(Type, lambda x: ...) in addition to finite domains
forall(range(...), lambda x: ...); let(value, Type, lambda x: ...); result type
is inferred from the function return annotation and may be overridden with
result(Type) or typed(result(), Type); result()/result(Type) is only allowed in
ensures. Supported Type grammar starts with int, float, bool, str, None,
list[T], tuple[T, ...], dict[K, V], set[T], Optional[T]/T | None, qualified
class/struct names and generic user types; struct/dataclass fields may be read
in contracts once the type resolves; unknown or cyclic unresolved types fail
closed. Unbounded type quantifiers and heap/struct contracts are backend
capability-gated; safe runtime evaluation supports bounded finite domains and
typed literals only and fails closed for infinite/type domains and heap/struct
forms initially.

## Rules
No separate Rules section exists in the historical source; the Decision is
binding as written.

## Check
Historical evidence is recorded in the source plan; no separate Check section
exists in the source.

## Consequences
Extract/resolve types from annotations and imports without importing user code;
manifest v2 records canonical types and ascriptions; adapters must advertise
support and may return unsupported; tests cover ambiguity, typed literals,
typed quantifiers, result structs, and fail-closed unknown types.

Affected paths/packages/APIs/data: Not recorded in the historical source.

## Revisit when
Not recorded in the historical source.
