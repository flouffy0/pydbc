# ADR pyprove/0029: Keep core zero-dependency and add one-command isolated real-backend setup

---
id: pyprove/0029
title: Keep the base wheel dependency-free while adding an explicit one-command setup that installs a pinned real backend in isolation
status: accepted
date: 2027-01-02
decided_by: owner (conversation 2027-01-02)
---

## Problem
pip install pyprove installs no prover; quickstart uses mock; backend installs
are manual with conflicting z3 pins and Java for Nagini (docs/backends.md:
3-7,105-124; README.md:397).

## Criteria
1. One documented command reaches real proved verdict. 2. Zero-dep base and
lazy adapter import. 3. Pinned conflict-free isolated install. 4. Explicit
consent, no auto-install.

## Options
- A: Base dependencies = []; explicit setup installs pinned backend into
  isolated uv tool env, verifies version, writes config. Chosen.
- B: Optional extras in user venv. Rejected: z3 conflict remains.
- C: Bundle backend. Rejected: breaks zero-dep trust.

## Decision
A.

## Rules
- must: base wheel dependencies = [] and import pyprove loads no adapters.
- must: setup installs only pinned versions isolated, verifies version, never
  auto-installs on import/verify.
- must: clean-machine quickstart uses real backend reporting name/version and
  proved verdict.
- must not: add solver/prover to project dependencies.

## Check
Setup CLI tests, production install check, clean-env smoke.

## Consequences
Setup command maintained; docs explain opt-in network/binary install.

## Revisit when
single-wheel backend exists or policy forbids tool installers.
