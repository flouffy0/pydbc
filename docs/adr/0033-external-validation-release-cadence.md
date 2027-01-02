# ADR pyprove/0033: External validation, release cadence and shared maintenance

---
id: pyprove/0033
title: Adopt external pilot validation, regular releases and shared maintenance as explicit roadmap work before any 1.0 claim
status: accepted
date: 2027-01-02
decided_by: owner (conversation 2027-01-02)
---

## Problem
The repository has 0 stars/forks/open external issues and one human contributor
(GitHub API 2027-01-02); the previous owner answer kept scope code-and-
evidence-only. A 10/10 community outcome is social: without external users,
feedback, case studies and a second maintainer, the project stays a solo
prototype regardless of code quality.

## Criteria
1. Evidence of real external use. 2. Feedback loop changes product. 3. Bus
factor > 1. 4. Sustainable release/communication rhythm.

## Options
- A: Make external validation explicit work: pilot candidate research,
  reproducible public benchmark, issue/PR/case-study templates, regular minor
  releases with notes, seek 5 pilot projects and at least one second
  maintainer; 1.0 gate requires recorded evidence. Chosen.
- B: Keep code/evidence only. Rejected: caps community score ~5-6/10.
- C: Big-bang launch only at 1.0 with no pilots. Rejected: high risk, no
  feedback.

## Decision
A.

## Rules
- must: 1.0 readiness requires recorded external pilot evidence (at least 5
  contacts/usages) or an explicit owner-written blocker; no fabricated usage.
- must: every release has CHANGELOG entry, reproducible gate evidence and
  published notes on explicit owner publish action.
- must not: count stars as the primary success metric; use user reports, CI
  usage, issues and PRs.

## Check
Plan Evidence section with pilot/case-study/release records and maintainer
entry; user-review item 2444.

## Consequences
Requires owner time for outreach/releases and accepting external contributions;
may surface product changes that override internal preferences.

## Revisit when
sustained external usage and a second maintainer exist; then 1.0 gate applies.
