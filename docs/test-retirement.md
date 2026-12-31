# Test-retirement workflow

`pyprove` never deletes tests and provides no command that does. A test can be
retired only after an owner-approved `pyprove.retirement.v1` record is stored and
validated:

```json
{
  "schema": "pyprove.retirement.v1",
  "test_nodeid": "tests/test_app.py::test_double",
  "obligation_ids": ["app.double:contract"],
  "proof_evidence": ["artifacts/verification/verify-cold.json"],
  "vacuity_evidence": ["report-with-vacuity-pass"],
  "mutation_evidence": ["mutant-returning-x-was-rejected"],
  "owner": "owner-name",
  "approved": true
}
```

`pyprove retirement validate FILE` rejects missing obligation ids, proof,
vacuity evidence, mutation evidence, owner or approval with
`PYPROVE-RETIREMENT-*` diagnostics (exit 1). Tests covering integration, error
messages, side effects, native/GPU behavior, mocks, state and unsupported
features remain. A proof may replace a test only when the contract captures the
test's property, the contract is non-vacuous, a mutation shows the spec rejects
a plausible wrong implementation, and the model's guarantee scope covers the
behavior.
