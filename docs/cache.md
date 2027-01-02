# Incremental cache

The cache is a local iteration optimization, never a portable proof
certificate. It stores full evidence records, never bare booleans.
`--fresh` bypasses cache reads and re-proves all selected obligations, while
still writing fresh valid evidence; `--no-cache` disables reads and writes.
CI proof gates must use `--fresh` or independently rechecked certificates.

## Layout and schemas

- Default directory: `.pyprove/cache`, overridden by `--cache-dir`,
  `PYPROVE_CACHE_DIR`, or `[tool.pyprove].cache_dir`.
- Entries: `entries/<first-two-hex>/<hex>.json`, schema
  `pyprove.cache-entry.v1`, key schema `pyprove.cache-key.v1`.
- Adapter descriptors: `adapters/<fingerprint>.json`, schema
  `pyprove.adapter-descriptor.v1`, keyed by the expanded adapter command and the
  content hashes of local adapter files.
- Writes use a same-directory temporary file and atomic rename.
- Corrupt, partial, unreadable, mismatched, legacy or wrong-schema entries are
  misses.

## Key inputs

Each key is SHA-256 over canonical JSON containing:

- obligation: obligation id, contract ids, bundle digest, item path, signature
  and item kind;
- implementation: function AST digest excluding pyprove decorators, plus either
  the conservative closure digest (all scanned project Python files plus
  `pyproject.toml` and `uv.lock`) or, when the adapter declares
  `modular_callee_contracts: true` and extraction proved the project is
  statically closed, the modular environment digest over other function
  contracts and declarations;
- Python: implementation, full version, platform and machine;
- tools: adapter id/version, adapter command fingerprint, backend id/version,
  proof strength, solver, translation id, relevant capabilities, effective
  options and `ty` version (or `disabled`);
- environment: `PYTHONHASHSEED`, `TZ`, `LC_ALL`, `LANG`, `SOURCE_DATE_EPOCH`
  when present.

Missing components are never reused under an incomplete key. Modular mode
requires an explicit adapter capability and a statically closed scan (no
`eval`, `exec`, dynamic calls or `importlib`/`runpy`); the default is the
conservative closure.

## Reuse rule

Only a cached `proved` entry with matching obligation id and digest, a complete
`guarantee_scope`, no bounds, no assumptions and no trusted items may skip
adapter execution. Cached non-`proved` evidence is re-executed (it may remain
stored for history), and `error` evidence is never stored. Cache hits keep
provenance `cache`; fresh results use `fresh`. Rules and baseline gates are
evaluated against the current policy after cache lookup.

In multi-backend runs every candidate has its own cache key (backend id,
options, descriptor capabilities and effective timeout/options) and its own
adapter context. A cached proved attempt is reused, but all other candidates
still run so conflicting verdicts are detected. Aggregated evidence keeps the
ordered per-candidate `attempts` and reports provenance `cache` only when
every attempt came from cache; otherwise it is `fresh`.

## Deterministic counters

Reports expose deterministic cache and spawn counters without wall-clock
values, in JSON under `summary` and in the human `cache:` line:

- `cache_hits`: number of candidate attempts reused from cache (per leaf
  attempt in multi-backend runs);
- `fresh_obligations`: number of obligations whose aggregate provenance is
  `fresh` (at least one attempt ran fresh);
- `adapter_spawns`: number of adapter processes started, including descriptor
  queries and verify batches.

A cold run of a single-backend project therefore has `cache_hits=0`,
`fresh_obligations=N` and `adapter_spawns` equal to the number of adapter
invocations, while a warm proved rerun has `cache_hits=N`,
`fresh_obligations=0` and `adapter_spawns=0`. Wall-clock timings are never
stored in these deterministic fields; measured examples record external shell
time separately with host, date and backend version context.

`--fresh` bypasses cache reads but still writes fresh valid entries;
`--no-cache` disables reads and writes. `pyprove verify` checks all
contracted targets under the configured paths (or exact `--function`
filters) and never generates or updates tests.

`examples/incremental` demonstrates a cold fresh Nagini proof and a warm
cached rerun with `cache_hits=2`, `fresh_obligations=0` and
`adapter_spawns=0`; its recorded measured output and host-dependent wall
times live in `artifacts/verification/incremental-timing.json` and are
reproduced by `scripts/run_incremental_timing.py`.

## Clearing the cache

`pyprove cache clear [PATH]` (default `PATH` `.`) loads the project
configuration, resolves `cache_dir`, removes the directory tree when present
and prints the removed path and file count; it exits `0` even when the cache
is absent and never starts a backend or uses the network. `--format json`
emits deterministic `{"cache_dir", "removed_files", "existed"}` fields.

Although `cache_dir` can be configured or overridden with a path outside the
project root, `cache clear` refuses to delete it: a cache directory that
resolves outside the project root, resolves to the project root, contains a
symbolic link or is not a directory fails closed with exit `2` and code
`PYPROVE-CACHE-SAFE`, leaving all files untouched.

A local user who can write the cache can forge results. Never use cache hits to
satisfy a merge or release gate.
