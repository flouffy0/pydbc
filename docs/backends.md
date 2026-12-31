# Backends

The core is backend-agnostic. Adapters are external executables declared in
`pyproject.toml`; no solver or backend is bundled.

| Adapter | Proof strength | `proved` | Notes |
| --- | --- | --- | --- |
| mock (`adapters/mock`) | unbounded (fixture) | Test only | Exercises statuses, downgrades, faults and cache behavior; never a real proof |
| crosshair (`adapters/crosshair`) | none | Never | Falsification only: exit 0 becomes `unknown`; counterexample becomes `failed` |
| esbmc (`adapters/esbmc`) | bounded | Never | Wrapper for an external ESBMC command; success becomes `bounded_proved` with explicit `bounds.unwind` |
| proved | unbounded | Only after bake-off | No proved adapter was accepted in this environment; see `docs/research/backend-bakeoff.md` |

## CrossHair adapter

```toml
[tool.pydbc.backends.crosshair]
command = ["{python}", "adapters/crosshair/pydbc_adapter_crosshair.py"]
[tool.pydbc.backends.crosshair.options]
crosshair_command = ["crosshair", "check"]
```

CrossHair's absence of a counterexample is not a proof; the adapter always
reports `unknown` on a clean exit and never `proved`.

## ESBMC adapter

```toml
[tool.pydbc.backends.esbmc]
command = ["{python}", "adapters/esbmc/pydbc_adapter_esbmc.py"]
[tool.pydbc.backends.esbmc.options]
esbmc_command = ["esbmc"]
unwind = 4
```

The adapter invokes `<esbmc_command> <file> --function NAME --enforce-contract
NAME --unwind N --multi-property`, maps `VERIFICATION SUCCESSFUL` to
`bounded_proved` with `bounds={"unwind": N}` and a deliberately incomplete
scope (64-bit integers, unknown termination), and maps violations to `failed`.
It never reports unbounded `proved`. Source translation for the current
decorator string syntax remains an external responsibility and is the main
reason this adapter is experimental.

## Proved backend decision

The backend bake-off is recorded in `docs/research/backend-bakeoff.md`.
No Nagini, Touchstone, ESBMC, Z3 or CrossHair binaries were available in the
implementation environment, so no real `proved` adapter was accepted. The
fallback is explicit: v0 ships no proved backend and never upgrades bounded or
falsified evidence to `proved`.
