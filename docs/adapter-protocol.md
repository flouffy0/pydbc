# Adapter protocol `pyprove-adapter/1`

Adapters are external executables speaking UTF-8 JSON Lines on stdin/stdout.
stdout carries protocol frames only; logs go to stderr. Adapters are stateless
across invocations and are part of the trusted computing base for their own
evidence.

## describe

```json
{"protocol":"pyprove-adapter/1","id":1,"method":"describe","params":{}}
```

The result must contain `adapter` (`id`, `version`), a non-empty `backends`
list (`id`, `version`, `proof_strength` in `unbounded|bounded|runtime|none`,
optional `solver`), and mandatory `capabilities`:

`contract_features`, `item_kinds`, `v2_features`,
`proof_strength` (`{"contract": ...}`), `reports_assumptions`,
`reports_trusted_items`, `modular_callee_contracts`, `translation_id`,
and `supports_fresh`. All list fields are lists of strings; missing or
ill-typed required fields are protocol errors. Unknown capability fields are
ignored.

`v2_features` is the fail-closed capability list checked by the core
against each obligation's required clause kinds and feature flags
(`requires`, `ensures`, `result`, `old`, `typed_literals`,
`let`, `connectives`, `quantifiers`, `type_domain_quantifiers`,
`loops`, `loop_invariants`, `variants`, `recursion`, `methods`,
`classes`, `class_invariant`, `field_access`, `structs`,
`pure_calls` and similar names). When an obligation requires a feature not
listed in `v2_features`, the core emits `unsupported` evidence with
`PYPROVE-UNSUPPORTED-CAPABILITY` and does not invoke the adapter's verify
method. Adapters repeat the gate before invoking their external tool so a
declared-unsupported feature can never become `proved`.

## Checking an adapter

Adapter authors can validate a `describe` exchange without a pyprove project:

```console
pyprove adapter check COMMAND [ARGS...]
```

The command spawns COMMAND with the describe frame above, reads one JSON Lines
response, and validates the protocol id, adapter id and version, the non-empty
backend list with proof strengths, and every required capability field. It
never runs verification.

A valid adapter prints `adapter ok: <id> <version>` and exits 0. Put
`--format json` before COMMAND for a deterministic `pyprove.adapter-check.v1`
document. A missing executable, malformed frame, protocol violation or invalid
descriptor prints a `PYPROVE-ADAPTER-CHECK` diagnostic and exits 1. The check
uses a 30-second timeout.

## verify

```json
{
  "protocol": "pyprove-adapter/1",
  "id": 2,
  "method": "verify",
  "params": {
    "obligations": [
      {
        "obligation_id": "app.f:contract",
        "contract_id": "app.f:contract",
        "contract_ids": ["app.f:requires:0", "app.f:ensures:0"],
        "contract_digest": "sha256:...",
        "module": "app",
        "item_path": "app.f",
        "item_kind": "function",
        "class_name": null,
        "method_kind": null,
        "signature": {"params": [{"name": "x", "ty": "int"}], "return_type": "int"},
        "source": {"file": "app.py", "line": 5, "column": 1},
        "contracts": [
          {
            "contract_id": "app.f:requires:0",
            "kind": "requires",
            "ordinal": 0,
            "canonical": "x >= 0",
            "digest": "sha256:...",
            "loop": null
          }
        ],
        "target": {
          "backend": null,
          "backends": [],
          "timeout_ms": null,
          "preflight": null,
          "options": {},
          "pure": false,
          "predicate": false,
          "enabled": true
        },
        "features": ["requires", "ensures", "result"]
      }
    ],
    "project_root": "/abs/project",
    "options": {},
    "fresh": true,
    "run_dir": "/abs/cache/run"
  }
}
```

Obligation contract kinds are `requires`, `ensures`, `invariant`,
`variant` and `class_invariant`. Loop invariants and variants carry
an integer `loop` ordinal. Methods carry `item_kind: "method"`,
`class_name` and `method_kind` (`instance`, `static` or
`class`); class invariants are attached to each instance method obligation.
`features` lists the v2 feature flags required by the obligation.

The final result carries `results`, exactly one per requested obligation,
echoing obligation id, contract ids and contract digest. Fields per result:

- `status`: one of the nine closed status tokens;
- `guarantee_scope`: object or null; complete scope is required for `proved`;
- `bounds`: object or null;
- `assumptions` and `trusted_items`: lists of strings;
- `diagnostics`: list of `{"code", "message", "severity"?, "path"?, "line"?, "column"?}`;
- `translation_id`.

The core validates frame ids, duplicate/missing obligations, digest and contract
id echoes, status tokens, bounds, scope, capability declarations and
capability consistency. A stray stdout line, malformed frame, timeout, crash
or non-zero exit fails the run with `error` evidence. Core
protocol/transport/error evidence is never cached. Target `@pyprove(...)`
options are merged per obligation and routed to a matching backend/context.
For an ordered multi-backend selection, the core drives one independent
adapter context per candidate, applies the `v2_features` capability gate before
each `verify` call, keeps per-candidate spawn and cache state, and
aggregates ordered attempts fail-closed without changing the adapter protocol
or the strict `proved` gate.
