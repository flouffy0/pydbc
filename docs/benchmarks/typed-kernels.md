# Typed kernel cold/warm benchmark

This document and `artifacts/benchmarks/typed-kernels-timings.json` record
single-run wall-clock measurements for selected typed kernels on one host.
Wall-clock timings are host-dependent and non-deterministic; do not use them
as cross-machine thresholds. Deterministic report artifacts never include
timing values.

## Recorded environment

- date: 2027-01-02
- host: archlinux-fluffy-fix (Linux-7.3.11-arch1-2-x86_64-with-glibc2.44, x86_64)
- Python: 3.13.13
- pyprove: 0.3.0
- touchstone-prover: 1.62.0
- nagini: 1.3.1
- fixed env: COLUMNS=80, LC_ALL=C.UTF-8, NO_COLOR=1, PYTHONDONTWRITEBYTECODE=1, PYTHONHASHSEED=0, TZ=UTC

## Commands

Reproduce the recorded run:

```sh
scripts/install-dev-backends.sh --check && uv run python scripts/run_perf_benchmark.py --output artifacts/benchmarks/typed-kernels-timings.json
```

Per-run commands executed in an isolated temporary project per kernel and backend:

```sh
<python> -m pyprove verify <project> --backend <backend> --fresh --all --format json
<python> -m pyprove verify <project> --backend <backend> --all --format json
```

## Per-obligation results

| Kernel | Backend | Obligation | Status | Cold wall (s) | Warm wall (s) | Cold hits/fresh/spawns | Warm hits/fresh/spawns |
| --- | --- | --- | --- | ---: | ---: | --- | --- |
| corpus-positive-double | touchstone | app.double:contract | proved | 0.466 | 0.144 | 0/1/2 | 1/0/0 |
| corpus-positive-double | nagini | app.double:contract | proved | 16.227 | 0.111 | 0/1/2 | 1/0/0 |
| typed-kernel-clamp-bounds | touchstone | app.clamp_bounds:contract | proved | 0.460 | 0.115 | 0/1/2 | 1/0/0 |
| typed-kernel-clamp-bounds | nagini | app.clamp_bounds:contract | proved | 22.334 | 0.144 | 0/1/2 | 1/0/0 |
| typed-kernel-accumulate-loop | nagini | app.accumulate:contract | proved | 22.222 | 0.313 | 0/1/2 | 1/0/0 |
| typed-kernel-optional-default | nagini | app.unwrap_or_zero:contract | proved | 34.463 | 0.218 | 0/1/2 | 1/0/0 |
| example-incremental-sum-first | nagini | app.sum_first:contract | proved | 43.012 | 0.221 | 0/1/2 | 1/0/0 |
| example-incremental-increment | nagini | app.increment:contract | proved | 41.345 | 0.394 | 0/1/2 | 1/0/0 |

Cold runs use `--fresh` and bypass cache reads; warm runs reuse cached
proved obligations and spawn no adapter process. Timing values come from
`time.perf_counter()` around the CLI subprocess on the recorded host.
