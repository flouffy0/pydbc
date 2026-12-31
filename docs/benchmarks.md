# Benchmarks

`benchmarks/run_benchmark.py` measures the cache and incremental flow with a
hermetic mock adapter on a fixed two-function fixture. Structural assertions are
the gate; wall-clock numbers are host-dependent and recorded with host and tool
versions.

Run:

```sh
uv run python benchmarks/run_benchmark.py
uv run pytest benchmarks/test_benchmark_contract.py -q
```

Scenarios:

1. cold proved run (`--fresh`);
2. warm no-change proved run;
3. body-only edit with a modular adapter;
4. contract change with a modular adapter;
5. backend option change;
6. unchanged non-`proved` obligation.

Structural criteria: warm unchanged proved obligations spawn zero adapter
processes; non-`proved` obligations re-run; a body-only modular edit re-runs
exactly one obligation; contract/option changes re-run affected obligations.
The measured report is stored at `benchmarks/results/cache-benchmark.md`.
