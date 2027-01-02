# Alternative and expanded proof backends (research)

Status: research note for item-2357 (parent epic E35). No implementation, no
production code, no tests and no dependency change. This note is decision
input, not an advertised capability claim.

Access date: all web sources were retrieved on 2027-01-02 (UTC) with web search
and direct HTTP requests (GitHub API, raw repository files, PyPI JSON, ETH
pages). The Sources table at the end records each URL and its `accessed_at`
date. Local evidence comes from the checked-in repository files and the pinned
probe artifacts cited inline.

## Decision summary

Recommendation: keep Touchstone and Nagini as the proved pair and extend their
existing adapters first (C1), under the evidence-first rules of ADR-0028.
Do not add a new backend or build an in-house SMT/VC frontend now.

- C1 needs no new backend or trust model: it adds lowerings and capability
  gates inside the current adapters, with positive and negative corpus
  evidence, and reuses the existing adapter protocol.
- A new external adapter for Strata-Python (C2) or VeriPy (C3) is not
  justified yet; both are legitimate candidates for a later time-boxed probe,
  and a new backend requires a new ADR before implementation.
- A direct ViperServer path (C5) is an acceleration option for Nagini, not a
  new proof engine, and should be considered only if the performance benchmark
  in item-2355 shows JVM/process overhead is material.
- An in-house SMT/VC frontend (C4) is rejected for the 1.0 line, matching
  ADR-0028 option C and the current plan non-goal. It would require a new ADR,
  a new trust base and a much larger soundness-evidence programme.

## 1. Current baseline and measured gaps

The core has zero runtime dependencies and invokes external backend
executables that speak `pyprove-adapter/1` JSON Lines; importing `pyprove`
loads no adapter module (`docs/backends.md`, `src/pyprove/adapters/`). The four
real adapters are:

| Adapter | Proof strength | Current documented scope | License/maintenance of upstream |
| --- | --- | --- | --- |
| CrossHair | none (falsifier) | scalar clauses; clean exit is not proof | active; existing adapter |
| ESBMC | bounded | scalar clauses, never `proved` | active; existing adapter |
| Touchstone | unbounded in narrow scope | loop-free, non-recursive closed scalar functions, int/bool/float, exact div/mod, parameter `old`; strings/imports excluded | MIT, pinned 1.62.0 [S12][S13][S14] |
| Nagini | unbounded in narrow scope | statically typed scalar subset, quantifiers, `let`, `typed`, finite loops; guarded variable divisors; classes/structs gated | MPL-2.0, pinned 1.3.1 [S1][S4] |

The pinned probe in `docs/research/typed-kernel-probe.md` (2027-01-02,
13 kernels x 2 backends x 2 runs, stable) shows the next gains are often in
the adapter layer rather than a missing solver class:

- Touchstone proved `list_len_positive` (`list[int]` length) at
  `backend_result`; Nagini proved `optional_default` (`int | None`) at
  `backend_result`.
- `finite_for_sum` was blocked at `core_gate` for Touchstone; `list_sum_loop`
  and `dataclass_result` were blocked at `core_gate` for both backends;
  `string_len_compare` was rejected by both adapter prechecks.
- `list_first_len` reached Touchstone translation and came back `unknown`;
  Nagini failed because the harness did not establish the `len` permission
  precondition.

Upstream capability also moved beyond the adapter scopes:

- Touchstone's README reports `PROVED` over a modeled subset including loops
  with synthesized invariants, lists/strings and multiple solvers, with every
  proved result corroborated by Z3 and cvc5 and a trust base machine-checked
  in Rocq [S12]. These are upstream claims; pyprove still requires its own
  positive and negative corpus evidence and complete `guarantee_scope` before
  widening a gate.
- Nagini 1.3.0 added Python 3.12-3.14 support, `match`, `@dataclass`,
  comprehensions, `range` with step, shifts and `int.bit_length`; 1.3.1 added
  MCP/LSP servers and a ViperServer backend [S3]. The Nagini frontend is a
  translation into Viper, with Silicon (symbolic execution) or Carbon (VCG) as
  verifiers [S2][S6][S10][S11].
- Nagini issue #327 reports that Nagini 1.3.1 uses Euclidean semantics for
  `//` and `%` with negative divisors, which is unsound with respect to
  CPython; it was created 2026-12-20 and closed 2026-12-23 [S5]. The pinned
  1.3.1 release predates that closure, so the existing fail-closed divisor
  guards stay required until a newer pinned release is tested.

## 2. Candidate approaches

### C1. Strengthen existing Touchstone and Nagini lowerings

Add translations and capability-gate changes inside the two shipped adapters
for shapes the pinned tools can already prove, starting from the probe list:
list length/index preconditions and permission facts for Nagini, optional and
dataclass/record shapes, simple methods/classes, bounded loops with invariants,
and string operations where the backend's model is complete. Each change needs
a positive proved case, a negative refuted case, corpus matrix regeneration and
the existing forbidden-`proved` checks (ADR-0028).

- Proof strength: unbounded within the encoded fragment, with the current
  trust model: Touchstone's Rocq-checked core plus dual Z3/cvc5 corroboration
  [S12]; Nagini via Viper's Silicon/Carbon verifiers [S2][S10][S11], with known
  semantic gaps such as #327 guarded fail-closed [S5].
- Python coverage: grows incrementally from the measured typed-kernel subset;
  no new whole-language claim. Upstream Nagini already models substantial
  typed Python (PEP 484 subset, concurrency, dataclasses in 1.3.0)
  [S3][S6], and upstream Touchstone claims loops/lists/strings [S12], but each
  pyprove widening is a separate evidence-backed scope decision.
- Maintenance/licensing: Touchstone MIT [S14], Nagini MPL-2.0 [S4][S30],
  Viper components MPL-2.0 [S9][S10][S11], Z3 MIT [S27], cvc5 modified BSD
  [S28].
  Both repositories are active: Nagini last push 2026-12-28 [S1], Touchstone
  last push 2026-11-26 [S14]. Touchstone is a small, young project (8 stars,
  created 2026-06-16) [S14], so pinning and corpus tests matter.
- Integration cost: low to medium. The adapter protocol, cache, report and
  capability schema already exist; work is in
  `src/pyprove/adapters/{touchstone,nagini}.py` and the shared
  `_harness.py`, plus fixtures/corpus/docs. No new toolchain or runtime
  dependency.

### C2. Add an external adapter for Strata-Python (Lean 4)

Strata-Python translates Python into Strata's Core/Laurel intermediate
representations for formal verification and reads PySpec declarations for
modeled APIs [S15]. The parent Strata platform is Lean 4 based and uses cvc5
and Z3 as SMT solvers [S20].

- Proof strength: potentially strong and unbounded, built on Lean 4 and a
  formalized Strata pipeline [S15][S20]. However, modeled PySpec
  postconditions use explicit `@admit` assumptions (an `@ensures` on a
  bodyless model is rejected) [S15], so guard/assumption accounting is
  required. No independent pyprove corpus measurement exists.
- Python coverage: the frontend targets functions, classes, closures, control
  flow, exceptions, `with` and comprehensions; generators, `async` and
  `match` are rejected per its translation design [S32]. PySpec models cover
  library APIs rather than arbitrary dynamic Python.
- Maintenance/licensing: Apache-2.0 [S18][S19], parent Strata Apache-2.0
  [S21]. Strata-Python is version 0.1.0 requiring Lean
  `leanprover/lean4:v4.35.0` and parent Strata at `main` [S16][S17]; the
  parent README warns that Strata is under active development with possible
  breaking changes [S20]. The Python repository is young (created 2026-06-01,
  7 stars, 8 open issues, last push 2026-12-30) [S19], while the parent has
  343 stars [S21].
- Integration cost: high. A pyprove adapter would need a Lean/Lake build or
  packaged `strataPy` executable, translation of pyprove v2 clauses into
  Strata/PySpec form, wrapper frames for the adapter protocol, and parsing
  that respects the upstream warning that diagnostic strings are not a stable
  interface (only exit code and `RESULT:`/`DETAIL:` lines are documented)
  [S15].

### C3. Add an external adapter for VeriPy (Dafny or Lean)

VeriPy is a source-preserving research toolchain for typed Python: contracts,
loop invariants and proof hooks are written in Python `#@` comments;
admitted bodies are encoded to Dafny or Lean; checked sidecar proof files
(`.proofs.dfy` or `.proofs.lean`) supply auxiliary proofs [S22][S23][S25].
It also provides relational compatibility checking between component versions
and uses CrossHair for complementary falsification [S22].

- Proof strength: depends on the selected backend: Dafny (Boogie/Z3 path) by
  default, or Lean [S22][S25]. Its assurance document states explicitly that
  the Python-to-encoded-model correspondence is not mechanized end to end and
  that a backend acceptance is conditional on admission, initialization,
  execution, specification and proof-authority obligations [S24]. The paper
  presents the workflow and explicit assumptions [S29].
- Python coverage: selected fragments: integer/boolean arithmetic, branches
  and loops; owned lists and indexing; selected strings/slices/split; tuples,
  generators, reversed, stepped slices and sum/divmod; helper calls; modeled
  exceptions; frozen record snapshots; regex/Unicode extensions (scoped);
  not arbitrary higher-order Python or arbitrary mutable graphs [S23].
- Maintenance/licensing: MIT [S22][S26][S34]. It is labelled a research prototype
  (9 stars, 4 open issues, created 2026-07-22, last push 2026-10-05) [S26],
  with a research environment around Python 3.12.2, Dafny 4.11.0 and Lean
  4.33.1 [S22][S25], plus a basedpyright typing gate [S22].
- Integration cost: high. pyprove v2 uses decorators/lazy body clauses, while
  VeriPy uses `#@` comment annotations and sidecar proof files, so an adapter
  would need source transformation or a new frontend, plus a Dafny/.NET or
  Lean toolchain, sidecar management and conformance tests. The prototype
  status and unmechanized correspondence add maintenance and trust costs.

### C4. Build an in-house SMT/VC frontend for the typed subset

Implement a typed-Python subset parser/precondition and VC generator inside
pyprove and emit SMT-LIB to Z3 or cvc5. This is the option already rejected
by ADR-0028 option C, and it remains outside the current plan non-goals.

- Proof strength: controlled by our own semantics and VC generator; it only
  becomes unbounded proof once the semantics and VC rules are validated. There
  is no machine-checked trust base or independent corroborating solver unless
  we build one. Z3 (MIT) [S27] and cvc5 (modified BSD) [S28] are only the
  solvers underneath.
- Python coverage: whatever subset we implement; all modeling, division/modulo
  semantics, aliasing, exceptions and loop invariants would be our work.
- Maintenance/licensing: highest own maintenance burden, no upstream frontend
  to track, but full responsibility for soundness bugs and counterexample
  replay. Own code remains MIT/Apache-2.0; solver licenses are permissive.
- Integration cost: very high. It can use the existing adapter/evidence
  pipeline, but needs new code for translation, VC generation, counterexample
  decoding, capabilities, conformance, positive/negative corpus and formal
  soundness evidence before it may report `proved`. Requires a new ADR.

### C5. Drive ViperServer/Viper IL directly (Viper acceleration, not new semantics)

ViperServer exposes an HTTP API over the Viper tool stack with Carbon and
Silicon as backends, caching, and a persistent JVM that avoids startup delays
[S8]. Nagini 1.3.1 already bundles ViperServer and can run through an
in-process ViperServer backend with result caching, cancellation and
concurrent requests [S3]. The Viper platform itself provides the
permission-based intermediate language and front-end architecture behind
Nagini [S7][S31]. ViperServer is MPL-2.0 with public-domain/Apache/EPL
exceptions for specific files [S9].

- Proof strength: same as the Viper backends used (Carbon/Silicon), no new
  proof capability by itself [S8][S10][S11].
- Python coverage: none of its own; a Python-to-Viper translation is still
  needed. Reusing Nagini's translation is the realistic path; writing another
  translation duplicates Nagini's frontend.
- Maintenance/licensing: MPL-2.0 [S9], Scala/JVM stack [S8]; active, last
  push 2026-12-20 [S33].
- Integration cost: medium. The adapter would manage a server process or
  use Nagini's existing server mode; it is only worth doing if item-2355
  shows JVM/spawn overhead dominates Nagini costs. It does not address the
  current scope gaps that C1 addresses.

## 3. Comparison matrix

| Criterion | C1 strengthen current adapters | C2 Strata-Python adapter | C3 VeriPy adapter | C4 in-house SMT/VC | C5 ViperServer direct |
| --- | --- | --- | --- | --- | --- |
| Primary proof strength | Unbounded in validated fragment; existing Touchstone/Nagini trust models [S12][S2][S10][S11] | Potentially unbounded Lean/SMT pipeline; modeled assumptions via `@admit` [S15][S20] | Backend-dependent (Dafny/Boogie/Z3 or Lean); conditional on unmechanized correspondence [S22][S24][S25] | Only as sound as our new VC generator; no independent trust base | Same as Nagini's Viper backends; no new strength [S8][S10][S11] |
| Python semantics coverage | Incremental typed-kernel shapes; measured corpus required; current probe gaps are mostly adapter/core gates | Wide frontend design (classes, closures, exceptions, with, comprehensions); generators/async/match rejected [S32] | Selected fragments (scalars/loops, owned lists, selected strings, tuples, modeled exceptions, records) [S23] | Whatever we implement and validate | Same as Nagini [S2] |
| Maintenance and licensing | MIT Touchstone, MPL-2.0 Nagini/Viper, Z3 MIT, cvc5 BSD; active repos [S13][S14][S4][S9][S27][S28] | Apache-2.0; young 0.1.0 repo, Lean 4.35, parent Strata warns of breaking changes [S16][S17][S18][S19][S20] | MIT; research prototype; Dafny 4.11.0/Lean 4.33.1/basedpyright toolchains [S22][S25][S26] | Highest own maintenance and soundness burden; permissive solver licenses [S27][S28] | MPL-2.0 Scala/JVM server [S8][S9]; active [S33] |
| Integration cost | Low-medium: existing adapter harness/gates/corpus, no new dependency | High: Lean/Lake build, PySpec mapping, unstable diagnostics [S15][S16] | High: `#@` annotation/sidecar format mismatch, Dafny/Lean toolchains, prototype API [S22][S23][S25] | Very high: parser, modeling, VC generation, counterexample decoding, soundness evidence | Medium: server lifecycle/HTTP; still needs Nagini translation |
| Fit with pyprove constraints | Best: preserves zero runtime deps and ADR-0028 evidence-first process | Needs new ADR and a probe; external tool only | Needs new ADR and a probe; external tool only | Needs new ADR; rejected by ADR-0028 and current non-goals | Needs new ADR if it becomes a new adapter; better as Nagini transport optimization |

## 4. Recommendation and follow-up

1. Choose C1 now: extend the existing Touchstone and Nagini adapters from the
   item-2350 probe results. For each lowering, add a positive proved corpus
   case and a negative refuted case, regenerate matrix artifacts, and keep all
   fail-closed guards (especially Nagini negative-divisor guards until a
   newer release containing the #327 fix is pinned and tested)
   [S5][S12][S3]. ADR-0028 already authorizes this method; no new ADR is
   needed for lowering changes that stay inside its rules.
2. Do not implement C2 or C3 in this release line. If the probe or a future
   review wants a new backend, write a new ADR and run a time-boxed probe with
   positive/negative fixtures first. Strata-Python is the more interesting
   long-term probe because of its Lean 4 formalized pipeline [S15][S20], but
   it is 0.1.0 with an active breaking-change warning [S16][S20]. VeriPy is a
   research prototype with a different annotation model and an explicit
   unmechanized source-to-model correspondence [S22][S24][S26].
3. Do not start C4. It contradicts ADR-0028 option C and the current plan
   non-goal ("writing an in-house SMT/VC verifier ... a new backend requires
   a new ADR"). Revisit only under ADR-0028's revisit condition if no sound
   maintained backend remains.
4. For C5, revisit only after item-2355 (performance benchmark): if Nagini
   process/JVM overhead dominates and the existing adapter cannot cache across
   runs, evaluate exposing Nagini's ViperServer mode or a ViperServer adapter
   under a new ADR. It does not improve proof semantics.
5. Record any future new-backend decision as a separate ADR before setting a
   non-identity `proof_strength` or advertising scope; until then all new
   candidates stay research probes, never `proved` [ADR-0028, docs/statuses.md].

## 5. Sources

All URLs were fetched on 2027-01-02 (UTC). Local files cited above are the
checked-in repository paths, not web sources.

| ID | URL | accessed_at | Used for |
| --- | --- | --- | --- |
| S1 | https://api.github.com/repos/viperproject/nagini | 2027-01-02 | Nagini repository metadata: MPL-2.0, 327 stars, 41 open issues, last push 2026-12-28 |
| S2 | https://raw.githubusercontent.com/viperproject/nagini/master/README.rst | 2027-01-02 | Nagini is Viper-based; Python 3.12-3.14; Java 11+; Silicon/Carbon backends; Z3 4.8.7 note |
| S3 | https://raw.githubusercontent.com/viperproject/nagini/master/CHANGELOG.md | 2027-01-02 | Nagini 1.3.0 Python 3.12-3.14, match, dataclass, range step, comprehensions, shifts, bit_length; 1.3.1 MCP/LSP and ViperServer backend |
| S4 | https://raw.githubusercontent.com/viperproject/nagini/master/pyproject.toml | 2027-01-02 | Nagini 1.3.1, MPL-2.0, Python >=3.12, dependency pins |
| S5 | https://github.com/viperproject/nagini/issues/327 | 2027-01-02 | Negative-divisor // and % unsoundness report against 1.3.1; created 2026-12-20, closed 2026-12-23 |
| S6 | https://www.pm.inf.ethz.ch/research/nagini.html | 2027-01-02 | ETH description: automated modular verifier for statically typed concurrent Python 3, PEP 484 subset, functional and security properties |
| S7 | https://www.pm.inf.ethz.ch/research/viper.html | 2027-01-02 | Viper architecture and frontends, including Nagini |
| S8 | https://raw.githubusercontent.com/viperproject/viperserver/master/README.md | 2027-01-02 | ViperServer HTTP API, Carbon/Silicon backends, persistent JVM/caching, Python reference client |
| S9 | https://raw.githubusercontent.com/viperproject/viperserver/master/LICENSE | 2027-01-02 | ViperServer MPL-2.0 with public-domain/Apache-2.0/EPL-2.0 exceptions |
| S10 | https://api.github.com/repos/viperproject/silicon | 2027-01-02 | Silicon MPL-2.0 symbolic-execution verifier metadata |
| S11 | https://api.github.com/repos/viperproject/carbon | 2027-01-02 | Carbon MPL-2.0 verification-condition-generation verifier metadata |
| S12 | https://raw.githubusercontent.com/CharlesCNorton/touchstone/main/README.md | 2027-01-02 | Touchstone SMT subset, Z3+cvc5 corroboration, Rocq trust base, loop/list/string claims, self-reported 12/12 peer benchmark, MIT license |
| S13 | https://pypi.org/pypi/touchstone-prover/json | 2027-01-02 | touchstone-prover 1.62.0, MIT, Python >=3.11 |
| S14 | https://api.github.com/repos/CharlesCNorton/touchstone | 2027-01-02 | Touchstone MIT, 8 stars, created 2026-06-16, last push 2026-11-26, tag v1.62.0 |
| S15 | https://raw.githubusercontent.com/strata-org/Strata-Python/main/README.md | 2027-01-02 | Strata-Python Python-to-Laurel/Core translation, PySpec, @admit vs @ensures, diagnostics not stable (exit code/result lines), Lean build, Strata dependencies |
| S16 | https://raw.githubusercontent.com/strata-org/Strata-Python/main/lakefile.toml | 2027-01-02 | StrataPython 0.1.0, Lean build, dependency on Strata at main |
| S17 | https://raw.githubusercontent.com/strata-org/Strata-Python/main/lean-toolchain | 2027-01-02 | Lean toolchain v4.35.0 |
| S18 | https://raw.githubusercontent.com/strata-org/Strata-Python/main/LICENSE | 2027-01-02 | Strata-Python Apache-2.0 license text |
| S19 | https://api.github.com/repos/strata-org/Strata-Python | 2027-01-02 | Strata-Python Apache-2.0, 7 stars, 8 open issues, created 2026-06-01, last push 2026-12-30 |
| S20 | https://raw.githubusercontent.com/strata-org/Strata/main/README.md | 2027-01-02 | Strata Lean 4, cvc5 and Z3 solvers, active-development breaking-change warning |
| S21 | https://api.github.com/repos/strata-org/Strata | 2027-01-02 | Strata Apache-2.0, 343 stars, active metadata |
| S22 | https://raw.githubusercontent.com/astrio-labs/veripy/main/README.md | 2027-01-02 | VeriPy research tool, #@ comments, Dafny/Lean backends, sidecar proofs, CrossHair, Dafny 4.11.0, Python 3.11+, compatibility checking |
| S23 | https://raw.githubusercontent.com/astrio-labs/veripy/main/docs/SUPPORTED-FRAGMENTS.md | 2027-01-02 | VeriPy supported fragments and restrictions (scalars/loops, owned lists, strings, tuples, exceptions, records) |
| S24 | https://raw.githubusercontent.com/astrio-labs/veripy/main/docs/ASSURANCE-ARGUMENT.md | 2027-01-02 | VeriPy correspondence obligations and unmechanized assurance argument |
| S25 | https://raw.githubusercontent.com/astrio-labs/veripy/main/docs/DAFNY.md | 2027-01-02 | VeriPy Dafny 4.11.0 / .NET setup and basedpyright typing gate; research environment |
| S26 | https://api.github.com/repos/astrio-labs/veripy | 2027-01-02 | VeriPy MIT research prototype, 9 stars, 4 open issues, created 2026-07-22, last push 2026-10-05 |
| S27 | https://raw.githubusercontent.com/Z3Prover/z3/master/LICENSE.txt | 2027-01-02 | Z3 MIT license |
| S28 | https://raw.githubusercontent.com/cvc5/cvc5/main/COPYING | 2027-01-02 | cvc5 modified BSD license |
| S29 | https://arxiv.org/abs/2610.02814 | 2027-01-02 | VeriPy paper abstract: source comments, Dafny/Lean encoders, assumptions, compatibility checking |
| S30 | https://raw.githubusercontent.com/viperproject/nagini/master/LICENSE.txt | 2027-01-02 | Nagini MPL-2.0 license text |
| S31 | https://raw.githubusercontent.com/viperproject/silver/master/README.md | 2027-01-02 | Viper intermediate verification language and Silver metadata context |
| S32 | https://raw.githubusercontent.com/strata-org/Strata-Python/main/docs/PythonToDyn.md | 2027-01-02 | Strata-Python frontend scope: functions, classes, closures, control flow, exceptions, with, comprehensions; generators/async/match rejected |
| S33 | https://api.github.com/repos/viperproject/viperserver | 2027-01-02 | ViperServer active metadata: last push 2026-12-20, Scala repository |
| S34 | https://raw.githubusercontent.com/astrio-labs/veripy/main/LICENSE | 2027-01-02 | VeriPy MIT license text (Copyright 2026 Astrio, Inc.) |
