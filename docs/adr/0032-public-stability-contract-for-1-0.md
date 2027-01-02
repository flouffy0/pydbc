# ADR pyprove/0032: Public stability contract for 1.0

---
id: pyprove/0032
title: Define and compatibility-test a stable public contract for 1.0 covering manifest/canonical v2, adapter protocol 1, CLI exit codes and Python 3.12-3.14
status: accepted
date: 2027-01-02
decided_by: owner (conversation 2027-01-02)
---

## Problem
pyprove had a clean break v0.1->v0.2 within two days, no repository ADRs, no
compatibility fixtures, no documented API surface and changing ad-hoc errors.
A community tool needs predictable upgrades and deprecation.

## Criteria
1. Existing manifests/adapters/scripts keep working across minors. 2. Clear
public vs experimental boundary. 3. Tested on supported Python/OS matrix.
4. Deprecations are warned before removal.

## Options
- A: Freeze manifest v2/canonical v2/adapter protocol 1 and CLI command/exit
  code contract; semver with deprecation warnings one minor before removal;
  compatibility fixtures and API inventory tests; experimental features marked
  in docs; support Python 3.12-3.14 and Linux/macOS/Windows. Chosen.
- B: No formal stability guarantee until after 1.0. Rejected: blocks community
  investment/adapters.
- C: Freeze all internal Python modules. Rejected: prevents refactoring.

## Decision
A.

## Rules
- must: released manifest/canonical fixtures parse with identical digests under
  new versions.
- must: CLI commands/exit codes (0 pass, 1 gate fail, 2 usage/config/infra) and
  adapter protocol 1 remain backward compatible across minor releases;
  removals require deprecation warning in a prior minor and a new ADR.
- must: public API inventory test fails on unintended export/CLI removal.
- must not: claim 1.0 while compatibility tests or Python/OS CI matrix fail.

## Check
tests/compat fixtures, tests/test_public_api.py, CI matrix, docs/stability.md.

## Consequences
Internal modules remain refactorable; new experimental additions must be
clearly marked; v0.3.0 is 1.0-rc track.

## Revisit when
a 1.0 major or breaking manifest/protocol v3 is needed.
