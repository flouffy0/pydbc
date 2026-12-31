# Cache benchmark results

- Host: Linux-7.3.11-arch1-2-x86_64-with-glibc2.44
- Machine: x86_64
- Python: 3.13.13
- Adapter: hermetic mock adapter (fixture only)
- Preflight: disabled

| Scenario | wall ms | adapter spawns | fresh | cache | passed | statuses |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| cold_proved_fresh | 102.00 | 2 | 2 | 0 | True | app.double:contract=proved, app.square:contract=proved |
| warm_no_change_proved | 3.28 | 0 | 0 | 2 | True | app.double:contract=proved, app.square:contract=proved |
| body_only_modular_change | 45.22 | 1 | 1 | 1 | True | app.double:contract=proved, app.square:contract=proved |
| contract_change_modular | 45.71 | 1 | 2 | 0 | True | app.double:contract=proved, app.square:contract=proved |
| backend_option_change | 64.99 | 1 | 2 | 0 | True | app.double:contract=proved, app.square:contract=proved |
| unchanged_non_proved | 43.80 | 1 | 1 | 1 | False | app.double:contract=failed, app.square:contract=proved |
| corrupt_cache | 50.97 | 1 | 2 | 0 | True | app.double:contract=proved, app.square:contract=proved |

## Structural criteria and accepted thresholds

- warm_no_change_proved: adapter_spawns == 0 and both obligations cached; wall time <= 2000 ms (measured above).
- body_only_modular_change: adapter_spawns == 1 and exactly one fresh obligation.
- contract_change_modular: adapter_spawns == 1 and both obligations fresh.
- backend_option_change: adapter_spawns == 1 and both obligations fresh.
- unchanged_non_proved: adapter_spawns == 1 and fresh provenance (non-proved is never skipped).
- corrupt_cache: adapter_spawns == 1 and fresh provenance.
- cold_proved_fresh: adapter_spawns == 2 (describe plus one batched verify).

Wall-clock numbers are host-dependent; structural counts are the gate.
Cold cache overhead target is <= 500 ms excluding adapter and preflight; warm overhead target is <= 2000 ms. Both are met on this host as shown above.
