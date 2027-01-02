# ADR pyprove/0034: Use pyprove v2 as the only contract frontend; drop icontract and deal integration

---
id: pyprove/0034
title: Use pyprove v2 as the only contract frontend; drop icontract and deal integration
status: accepted
date: 2027-01-02
decided_by: owner (conversation 2027-01-02, icontract and deal excluded)
---

## Problem
ADR pyprove/0026 accepted icontract and deal AST frontends and item-2310 merged partial icontract extraction (PR #78). The owner decided icontract and deal must not be used at all in pyprove: both are runtime design-by-contract libraries with the same role as pyprove v2, and neither provides loop invariants or termination variants; mixing them with v2 creates ambiguity without value.

## Criteria
1. No icontract or deal integration or dependency in code, examples, quickstart or pilots.
2. Keep pyprove v2 frontend behavior unchanged.
3. Remove merged icontract code and stale docs/issues safely.
4. Unknown decorators stay ignored/fail-closed as before without special handling.

## Options
- A: The only approved frontend is pyprove v2; remove icontract extraction/tests/code, cancel deal items, exclude both from docs, examples and pilot research. Chosen.
- B: Keep icontract/deal extraction dormant. Rejected: owner explicitly excludes both; dormant code/tests/docs still claim support.
- C: Keep deal only. Rejected: deal is runtime DbC like icontract and adds no loop/variant capability.

## Decision
A.

## Rules
- must not: integrate, import, extract, advertise or use icontract or deal in pyprove code, examples, quickstarts, setup, tests or pilot research.
- must: item-2407 removes icontract extraction code and tests merged by PR #78 and proves external decorators are not extracted; item-2408 supersedes ADR-0026 in docs/adr; item-2410 revises adoption research.
- must: pyprove v2 frontend behavior and tests stay unchanged.
- must not: add icontract or deal as dependencies or special-case their decorators.

## Check
git grep -i icontract -- src tests examples and git grep -i deal -- src tests examples are empty; docs mention icontract/deal only as historical ADR/research context explicitly marked out of scope; no icontract/deal pilot candidates remain.

## Consequences
PR #78 extraction code is reverted; ADR-0026 is historical; deal items 2313-2316 are cancelled; adoption pilots target pyprove v2/CrossHair/assert projects; quickstart and examples use pyprove v2 only.

## Revisit when
never unless the owner explicitly reverses this decision in a new ADR.
