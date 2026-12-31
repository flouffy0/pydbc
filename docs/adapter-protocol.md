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

`contract_features`, `item_kinds`, `proof_strength` (`{"contract": ...}`),
`reports_assumptions`, `reports_trusted_items`, `modular_callee_contracts`,
`translation_id`, and `supports_fresh`. Missing or ill-typed fields are protocol
errors. Unknown capability fields are ignored.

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
        "signature": {"params": [{"name": "x", "ty": "int"}], "return_type": "int"},
        "source": {"file": "app.py", "line": 5, "column": 1},
        "contracts": [{"contract_id": "app.f:requires:0", "kind": "requires", "ordinal": 0, "canonical": "x >= 0", "digest": "sha256:..."}]
      }
    ],
    "project_root": "/abs/project",
    "options": {},
    "fresh": true,
    "run_dir": "/abs/cache/run"
  }
}
```

The final result carries `results`, exactly one per requested obligation,
echoing obligation id, contract ids and contract digest. Fields per result:

- `status`: one of the nine closed status tokens;
- `guarantee_scope`: object or null; complete scope is required for `proved`;
- `bounds`: object or null;
- `assumptions` and `trusted_items`: lists of strings;
- `diagnostics`: list of `{"code", "message", "severity"?, "path"?, "line"?, "column"?}`;
- `translation_id`.

The core validates frame ids, duplicate/missing obligations, digest and contract
id echoes, status tokens, bounds, scope and capability consistency. A stray
stdout line, malformed frame, timeout, crash or non-zero exit fails the run with
`error` evidence. Core protocol/transport/error evidence is never cached.
