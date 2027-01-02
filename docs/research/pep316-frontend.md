# PEP 316 docstring contracts: frontend feasibility

Status: research note for item-2317 (parent epic E31). No implementation.
Decision: do not add a PEP 316 frontend to the 1.0 line; see "Recommendation".

Method: read the PEP text and metadata, the pinned backend's documentation and
tagged source, the Python standard library documentation, and the release
metadata of every candidate library; then ran the pinned CrossHair binary on
twelve small docstring-contract probes in this worktree.

Access date: every HTTP source was retrieved on 2027-01-02 (UTC). The source
table in "Sources" records the URL and `accessed_at` for each id. Probe
evidence is local and reproducible with the commands in section 3.

## 1. What PEP 316 specifies

### 1.1 Status

PEP 316 "Programming by Contract for Python" (Terence Way, Standards Track,
created 02-May-2003) is Deferred, with no resolution, no Python-Version, no
superseding PEP, no Post-History entries and no discussion record [S1][S2].
PEP 1 defines Deferred as the status an author or editor assigns "when no
progress is being made on the PEP", and a PEP editor may later reassign it to
draft [S3]. Deferred is therefore dormant, not rejected, but nothing in the
record commits CPython to contract syntax [S2][S3].

### 1.2 Syntax constraints

| Rule | PEP 316 statement |
| --- | --- |
| Placement | Module and class docstrings carry `inv`; function and method docstrings carry `pre` and `post` [S1] |
| Header | Keyword, then a colon, then either one expression on the same line or a block of expressions indented past the keyword; leading whitespace and whitespace around the colon are ignored [S1] |
| reST variant | `::` is accepted instead of `:`, so `pre: X` and `pre:: X` are the same contract [S1] |
| Count | Any number of invariant contracts may appear in one docstring [S1] |
| Continuation | Normal Python implicit and explicit line-continuation rules apply to a contract expression [S1] |
| post variables | `post` may be followed by a bracketed variable list; the list names the variables the function may modify [S1] |
| Old state | `__old__` holds shallow copies of the variables declared after `post` [S1] |
| Return value | `__return__` is bound to the return value in post-conditions [S1] |
| Scope | Pre and post expressions see the module namespace and the function arguments, but not closure variables [S1] |
| Quantifiers | The PEP defines `forall(a, fn=bool)` and `exists(a, fn=bool)` for contract scope [S1] |
| Connectives | `implies(a, b)` is two-argument implication; `implies(a, b, c)` is a three-argument conditional expression [S1] |
| Failures | Failed contracts raise subclasses of `ContractViolationError`, itself a subclass of `AssertionError`; a strengthened precondition raises `InvalidPreconditionError` [S1] |
| Inheritance | Class invariants are ANDed across superclasses in method-resolution order; overridden post-conditions are ANDed with the overriding ones; preconditions may only be weakened [S1] |
| Public names | A name is public unless it starts with an underscore, except dunder names [S1] |
| Loop invariants | Eiffel-style loop invariants are explicitly unsupported [S1] |

Two constraints of the design matter for a verifier frontend:

- The PEP has no type syntax. Types come only from annotations the author
  happened to write, and the PEP never requires any [S1].
- Contract expressions are assumed side-effect free; that assumption is what
  lets `forall`, `exists` and `implies` be ordinary eager functions rather
  than language operators [S1].

### 1.3 What the PEP does not define

- No canonical form: formatting, line splitting and expression text are free,
  and the PEP says nothing about digests or stable ordering [S1].
- No diagnostic codes, no machine-readable output, no tooling protocol [S1].
- No story for stale contracts, caching, or a manifest [S1].
- The docstring conventions in PEP 257 describe prose only; contract keywords
  are not part of any standard docstring grammar, so every consumer, editor
  and linter treats `pre:` lines as text [S22].
- No runtime API beyond the reference implementation, which rewrites the
  class or module namespace in place [S1]; the reference package
  `contract-1.4` is dated August 2007 and is Python 2 only [S12][S26].

## 2. Upstream support status

### 2.1 CrossHair 0.0.119 (the pinned falsifier)

CrossHair lists four contract kinds: `asserts`, `PEP 316`, `icontract` and
`deal` [S4]. Its documentation calls PEP 316 "an abandoned PEP for
design-by-contract in Python" and still ships it as a first-class kind [S5].
The default analysis set is exactly `PEP316`, `icontract`, `deal`; `asserts`
must be requested explicitly [S9][S25].

What the PEP 316 parser implements, per the tagged 0.0.119 source and docs:

- `pre:`, `post:`, `post[names]:` and class-docstring `inv:` sections [S5][S8].
- An optional leading colon, so Sphinx field style `:pre: X` parses [S8].
- Single or double colon after the keyword [S8].
- Brackets only after `post`; a bracket list on `pre` or `inv` is a syntax
  message [S8].
- Only the first dotted segment of a `post[...]` entry becomes the mutable
  argument name, so `post[self.g, self.len]` marks `self` mutable [S8].
- `__return__` plus a single-underscore `_` shorthand that the PEP does not
  define [S5][S10].
- `raises:` sections and Sphinx-style `:raises X:` lines [S5][S8].
- Mutation checking by deep-copying arguments before the call and comparing
  with `==` after it [S5].
- Unwrapping of `functools.wraps` and other `__wrapped__` decorators before
  checking, added in 0.0.117 [S5][S7].

### 2.2 What CrossHair does not implement

- The PEP's `forall` and `exists` helpers are not injected into contract scope;
  a docstring that calls `forall(...)` fails with `NameError` [S8][S25].
- Only two-argument `implies`. The three-argument form that the PEP defines
  raises `implies() must have exactly two arguments` [S1][S8][S25].
- Explicit backslash continuation. Each indented line becomes its own
  expression, so the PEP's multi-line `circbuf` style example fails to
  compile with `unexpected character after line continuation character`
  [S8][S25].
- Module invariants. Only `get_class_invariants` reads `inv` sections, so a
  module docstring containing `inv: 1 == 0` is ignored [S8][S25].
- Runtime enforcement. CrossHair checks contracts during analysis with
  `crosshair check`; it does not raise `ContractViolationError` inside a
  normal program run [S4][S6].
- Any notion of proof. Its own limitation page states that "the absence of a
  counterexample does not guarantee that the property holds" [S6].

CrossHair's PEP 316 mode is therefore a partial dialect: a subset of the
PEP syntax plus the `_` extension, with falsification semantics only
[S5][S6][S8].

### 2.3 Other implementations

| Project | Status | Contract syntax | Source |
| --- | --- | --- | --- |
| PEP reference `contract` 1.4 | Last release August 2007, Python 2 only, rewrites namespaces | PEP 316 | [S12][S26] |
| PyDBC | Python 2.2 metaclass, unmaintained | Metaclass rewriting, not PEP 316 | [S19] |
| PyContracts 1.8.12 | Released 2019-02-05, unmaintained | Own docstring `:type:` / `:rtype:` tags, not PEP 316 | [S13] |
| dpcontracts 0.6.0 | Released 2018-09-09 | Decorators | [S14] |
| deal 4.24.6 | Released 2025-11-30, active | Decorators | [S15][S4] |
| icontract 2.7.3 | Released 2026-01-29, active | Decorators | [S16][S4] |
| design-by-contract 0.3.1 | Released 2022-07-22 | Decorators | [S17] |
| PyPI project `pep316` | Does not exist (JSON API 404) | None | [S18] |

No actively maintained PEP 316 runtime library was found on 2027-01-02. The
only live PEP 316 consumer located is CrossHair's checker, whose own
documentation calls the PEP abandoned [S5]. Projects that do read docstrings,
such as PyContracts, use their own tag syntax instead [S13], and the two
actively maintained contract libraries use decorators [S15][S16].

## 3. Local probe evidence

Probe directory: `/tmp/opencode/pep316-probe`. Every run used:

```text
cd /home/fluffy/workspace/experimental/pyprove-wt-65
.venv/bin/crosshair check --analysis_kind=PEP316 /tmp/opencode/pep316-probe/<file>.py
```

The interpreter is the worktree venv, crosshair-tool 0.0.119 published
2026-12-28 [S11][S25].

| Probe | Contract shape | Observed output | Exit |
| --- | --- | --- | --- |
| `good.py` | `pre:` + `post:` on an untyped `average(numbers)` | `TypeError: when calling average('\x01')` | 1 |
| `good2.py` | Same with `numbers: List[float]` and `-> float` | Silent | 0 |
| `bad.py` | `post: __return__ > x` on `return -x` | `false when calling double_neg(0) (which returns 0)` | 1 |
| `shorthand.py` | `post: _ == -x` | Silent | 0 |
| `forall.py` | `post: forall([...])` | `NameError: name 'forall' is not defined` | 1 |
| `cont.py` | Backslash continuation inside `post:` | `unexpected character after line continuation character` | 1 |
| `three_implies.py` | `implies(flag, a, b)` | `implies() must have exactly two arguments` | 1 |
| `inv.py` | Class `inv:` plus `post[self]::` and `__old__.self.x` | Silent | 0 |
| `invbad.py` | Class `inv: self.x >= 0`, method decrements | `"inv: self.x >= 0" yields false when calling unbump(Counter())` | 1 |
| `raises.py` | `raises: ValueError` with a raised `ValueError` | Silent | 0 |
| `modinv.py` | Module docstring `inv: 1 == 1` | Silent | 0 |
| `modinv_false.py` | Module docstring `inv: 1 == 0` | Silent (invariant never read) | 0 |

What the probes establish:

- An unannotated parameter defeats the docstring contract: CrossHair explores
  arbitrary objects, and a contract that never mentions types accepts a
  `str` where the author meant numbers. `List[float]` fixes it [S25].
- The PEP's own convenience functions are absent, and the three-argument
  `implies` is rejected, so PEP-conforming docstrings can fail to parse or
  evaluate under CrossHair [S1][S25].
- The dialect is not the PEP: continuation is rejected, the `_` shorthand is
  added, module invariants are ignored [S1][S5][S25].
- Class invariants and `post[...]` mutation lists do work, including
  `__old__.self.attr` [S25].
- Every failure is a counterexample or a parsing error; a clean exit is not
  evidence of proof [S6].

## 4. Mapping to the pyprove v2 model (implementation sketch)

The extraction pipeline is decorator-driven today: `extract_project` walks
modules and `_parse_target_decorators` decides which nodes are targets
(src/pyprove/extract.py:305, 1649). Clause text is validated and canonicalized
by `parse_expression` / `parse_spec_expression` (src/pyprove/grammar.py:204,
881), and adapters synthesize asserts from the canonical text
(src/pyprove/adapters/_harness.py:856 for requires, :37 for ensures), with the
CrossHair adapter forcing `--analysis_kind=asserts`
(src/pyprove/adapters/crosshair.py:122) [S23].

A PEP 316 frontend would be an extraction source, not an adapter:

1. Opt-in target selection. Add `docstrings=True` to `@pyprove` (or one
   config key), default off, so no existing project changes its manifest.
2. Docstring section parse. Read the docstring with
   `ast.get_docstring(node, clean=False)` to keep raw indentation
   [S20], then split headers per PEP rules: optional leading colon, keyword,
   optional brackets only for `post`, one or two colons, inline expression or
   indented block [S1][S8]. Continuation lines must be joined with Python
   tokenizer rules; CrossHair's line-by-line split is not PEP-conforming
   [S1][S25].
3. Expression rewrite. `__return__` becomes `result()`; `__old__.name`
   becomes `old(name)` for parameter names only; the PEP helpers keep their
   spelling when their shape matches. Everything else is a diagnostic.
4. Clause construction. `pre` becomes `requires`, `post` becomes `ensures`,
   class `inv` becomes `class_invariant`, with ordinals in source order and
   line/column taken from the docstring line [S1].
5. Fail closed. New `PYPROVE-PEP316-*` diagnostics; a construct that does not
   map marks the target `supported: false` and yields `unsupported` evidence,
   never `proved`.

| PEP 316 construct | pyprove v2 equivalent | Verdict |
| --- | --- | --- |
| `pre: EXPR` | `requires(lambda: EXPR)` | Direct |
| `post: EXPR` | `ensures(lambda: EXPR)` | Direct |
| `__return__` | `result()` | Direct |
| `post[name]: EXPR` | `ensures` with `old(name)` | Partial: the modification list has no pyprove meaning |
| `__old__.name` for a parameter | `old(name)` | Direct |
| `__old__.self.attr` | None | Reject: `old` accepts a bare parameter name (grammar.py:160) |
| `forall(seq, lambda e: P)` | `forall(seq, lambda e: P)` | Direct for iterable domains |
| `exists(seq, lambda e: P)` | `exists(seq, lambda e: P)` | Direct for iterable domains |
| Comprehension inside a contract | None | Reject: the expression validator has no comprehension nodes (grammar.py:881) |
| `implies(a, b)` | `implies(a, b)` | Direct |
| `implies(a, b, c)` | None | Lower or reject: pyprove defines two arguments only (src/pyprove/spec.py:250) |
| `_` return shorthand | None | Reject: CrossHair extension, not PEP 316 [S5] |
| Class `inv: EXPR` | `class invariant(lambda self: EXPR)` | Needs class opt-in and field types |
| Module `inv` | None | Reject: pyprove has no module targets |
| `raises: E` | None | Reject: no clause kind or status |
| Precondition weakening / post ANDing | None | Reject: pyprove fails closed on inheritance |

## 5. Risks

1. Prose false positives. Any docstring line that starts with `pre:` or
   `post:` becomes a contract, including natural language. Mitigation: the
   opt-in flag plus a hard diagnostic instead of silent skipping.
2. Docstring rewrites. Formatters, translators and doc generators change
   indentation, and section splitting depends on it [S1][S8]. The expression
   canonical form already ignores formatting (ast.unparse), so the risk is
   section boundaries. Mitigation: fixtures with reflowed docstrings.
3. Missing types. The PEP carries no type syntax, while the proved fragment
   requires annotated parameters and returns (docs/contracts.md). The untyped
   probe accepts a `str` and then fails with `TypeError`, the annotated one
   passes [S25]. Mitigation: unannotated parameters are an `unsupported`
   diagnostic, never an inferred type.
4. Old-state mismatch. The PEP stores shallow copies of declared variables and
   allows `__old__.self.attr` [S1]; pyprove accepts `old` of a bare parameter
   only (grammar.py:160) and lowers it per backend. Mitigation: reject
   attribute old state.
5. Quantifier mismatch. PEP examples use comprehensions and the optional
   `fn=bool` default [S1]; pyprove requires two positional arguments, and its
   validator rejects comprehensions (grammar.py:881). Mitigation: accept only
   the shared iterable shape.
6. Exception clauses. Ignoring `raises:` would turn "may raise" into "must not
   raise" and change what `failed` means. Mitigation: hard error.
7. Scope of invariants. The PEP applies class invariants to every public
   method, inherited ones included, and defines module invariants [S1];
   pyprove activates classes explicitly and fails closed on inheritance.
   Mitigation: same-class methods only.
8. Public contract stability. `pyprove.canonical.v2` and manifest v2 are a
   declared stability surface (docs/contracts.md, plan ADR-0032), so accepting
   docstrings changes manifests for unchanged source. Mitigation: default-off
   opt-in, a canonical note, and compatibility fixtures before release.
9. Decorator transparency. CrossHair unwraps `__wrapped__` [S5][S7]; pyprove
   targets only allowlisted decorators (src/pyprove/extract.py:65). A
   wrapper can hide the body from AST extraction. Mitigation: state the policy
   in the ADR and test a wrapped target.
10. Optimized mode. `python -OO` discards docstrings at runtime [S21], so any
    check that reads `__doc__` breaks there. pyprove already reads the source
    AST (src/pyprove/runtime.py:667) [S23], so the frontend must stay
    source-based [S20].
11. Overlap with the existing falsification path. CrossHair already checks PEP
    316 by default [S9], while pyprove's adapter emits asserts and forces
    `--analysis_kind=asserts` [S23]. A docstring frontend would feed the same
    falsification tier that CrossHair already serves, without adding proved
    evidence.
12. Cost without demand. A frontend needs new grammar, diagnostics, corpus
    cases, docs and compatibility fixtures, while no maintained PEP 316
    runtime library or PyPI distribution exists [S12][S18].

## 6. Recommendation

Do not add a PEP 316 frontend to the 1.0 line. Record it as a deferred
experimental candidate in a new ADR, with the conditions below, and revisit
only when evidence of demand appears.

Reasons, in order of weight:

- No maintained PEP 316 library exists; the reference package is from 2007,
  PyContracts uses a different docstring grammar, and the PyPI name is free
  [S12][S13][S18].
- The only live consumer is CrossHair, which pyprove already drives for
  falsification through an assert harness [S4][S6][S23]. A docstring frontend
  would not add a capability that the falsification gate lacks.
- PEP 316 carries no types [S1], while pyprove's differentiator is proved or
  bounded evidence for typed kernels (docs/contracts.md). The untyped probe
  shows how quickly a typeless contract stops meaning what its author meant
  [S25].
- Accepting docstrings would enlarge the public stability surface
  (canonical v2, manifest v2) for a use case with no measured demand
  [S24].

If it is revisited, the only defensible shape is:

- explicit opt-in (`docstrings=True` on `@pyprove`, default off);
- AST-only extraction from source, never an import, compatible with
  `python -OO` [S21];
- accept only PEP constructs that map one-to-one (pre, post, `__return__`,
  parameter `__old__`, two-argument `implies`, iterable `forall`/`exists`,
  class `inv`);
- reject with named diagnostics everything else (`raises:`, module `inv`,
  attribute old state, three-argument `implies`, comprehensions, unannotated
  parameters, `_`);
- one corpus case per accepted construct and one negative test per rejected
  construct, plus a frontend equivalence test for the shared subset;
- a compatibility fixture proving manifests are unchanged without the
  opt-in.

Triggers to revisit: an external pilot that already carries PEP 316
docstrings; a maintained PEP 316 runtime library appearing; or icontract and
deal frontends shipping and still leaving docstring-only projects unserved.

Interim handling: keep `--analysis_kind=asserts` so docstring text never
silently changes a verdict [S23], and point users who want docstring checking
at CrossHair directly, outside pyprove's status model [S4].

## 7. Sources

Each row records the URL and the access date. Repository paths refer to this
worktree at commit e366bab.

| Id | Source | accessed_at |
| --- | --- | --- |
| S1 | https://peps.python.org/pep-0316/ | 2027-01-02 |
| S2 | https://peps.python.org/api/peps.json | 2027-01-02 |
| S3 | https://peps.python.org/pep-0001/ | 2027-01-02 |
| S4 | https://crosshair.readthedocs.io/en/latest/contracts.html | 2027-01-02 |
| S5 | https://crosshair.readthedocs.io/en/latest/kinds_of_contracts.html | 2027-01-02 |
| S6 | https://crosshair.readthedocs.io/en/latest/limitations.html | 2027-01-02 |
| S7 | https://crosshair.readthedocs.io/en/latest/changelog.html | 2027-01-02 |
| S8 | https://github.com/pschanely/CrossHair/blob/v0.0.119/crosshair/condition_parser.py | 2027-01-02 |
| S9 | https://github.com/pschanely/CrossHair/blob/v0.0.119/crosshair/options.py | 2027-01-02 |
| S10 | https://github.com/pschanely/CrossHair/blob/v0.0.119/crosshair/core.py | 2027-01-02 |
| S11 | https://pypi.org/pypi/crosshair-tool/json | 2027-01-02 |
| S12 | https://www.wayforward.net/pycontract/ | 2027-01-02 |
| S13 | https://pypi.org/project/PyContracts/ | 2027-01-02 |
| S14 | https://pypi.org/project/dpcontracts/ | 2027-01-02 |
| S15 | https://pypi.org/project/deal/ | 2027-01-02 |
| S16 | https://pypi.org/project/icontract/ | 2027-01-02 |
| S17 | https://pypi.org/project/design-by-contract/ | 2027-01-02 |
| S18 | https://pypi.org/pypi/pep316/json | 2027-01-02 |
| S19 | https://www.nongnu.org/pydbc/ | 2027-01-02 |
| S20 | https://docs.python.org/3/library/ast.html#ast.get_docstring | 2027-01-02 |
| S21 | https://docs.python.org/3/using/cmdline.html#cmdoption-OO | 2027-01-02 |
| S22 | https://peps.python.org/pep-0257/ | 2027-01-02 |
| S23 | Repository paths: src/pyprove/extract.py:65,305,1649; src/pyprove/grammar.py:160,204,881; src/pyprove/spec.py:250; src/pyprove/adapters/_harness.py:37,856; src/pyprove/adapters/crosshair.py:122; src/pyprove/runtime.py:667 | 2027-01-02 |
| S24 | Repository paths: docs/contracts.md; ~/.opencode/plan/plan-2027-01-02-pyprove-10-of-10.md (ADR-0032) | 2027-01-02 |
| S25 | Local probe: worktree pyprove-wt-65, .venv/bin/crosshair 0.0.119 from PyPI, commands in section 3, probe files under /tmp/opencode/pep316-probe | 2027-01-02 |
| S26 | https://www.wayforward.net/pycontract/contract.py | 2027-01-02 |

Notes on source limits:

- S8, S9 and S10 are the tagged 0.0.119 sources, matching the installed
  `crosshair-tool 0.0.119` wheel (S11); line numbers in this note were checked
  against the installed package and the tag.
- S18 is a 404 by design: the PyPI JSON API returns 404 for a name that does
  not exist, which is the only usable negative evidence for that claim.
- S25 is a local experiment, not an upstream publication; its outputs are
  quoted verbatim in section 3.
- S26 is the reference implementation linked from S12; it uses Python 2
  only constructs (`dict.has_key` and the `exec ... in` statement), so it
  cannot run on the supported Python 3.12 to 3.14 range.
