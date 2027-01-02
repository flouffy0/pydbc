# ADR pyprove/0027: Target honest CI contracts for pure typed kernels and advertise only measured scope

---
id: pyprove/0027
title: Target pure typed Python kernels in CI and make measured real-backend capability the limit of advertised features
status: accepted
date: 2027-01-02
decided_by: owner (conversation 2027-01-02)
---

## Problem
README shows classes/struct returns/variants/quantifiers unsupported by all
real backends, and quickstart uses mock (README.md:32-44,76-119;
docs/v2-coverage.md:23-38,72-82). Overselling burns trust.

## Criteria
1. Concrete true verdict fast. 2. Headline claims backed by real corpus case.
3. Effort ships capability. 4. Honest evidence intact.

## Options
- A: CI verification of pure typed kernels with honest verdicts plus
  falsification for the rest; advertise measured scope. Chosen.
- B: Backend-comparison research oracle only. Rejected: tiny audience.
- C: General Python test replacement. Rejected: overpromise.

## Decision
A.

## Rules
- must: README headline/quickstart features are proved/refuted/unsupported by
  a pinned real backend on a checked-in corpus case; mock is conformance only.
- must: quickstart proves with a real backend reporting name/version.
- must not: add grammar/headline features ahead of measured capability or
  weaken fail-closed proved resolution.

## Check
tests/docs capability claims test plus corpus matrix.

## Consequences
README shrinks; mock examples move to conformance docs.

## Revisit when
new backend/lowering adds proved coverage and matrix is updated.
