# pyprove repository facts

- Python 3.12+ package managed by uv; primary interpreter 3.13.
- Layout: `src/pyprove/` (runtime, CLI, orchestration).
- Distribution: PyPI `pyprove`; Python import package `pyprove`.
- Runtime contract surface: `pyprove.contracts` (`requires`, `ensures`); zero third-party dependencies.
- CLI: `uv run pyprove manifest`, `uv run pyprove verify`; tests: `uv run pytest`.
- Gates: `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`.
- GitHub: public `flouffy0/pyprove`; `dev` integration/default, `main` release-only via PR from `dev`; rulesets in `.github/rulesets/`.
- Plans live in `~/.opencode/plan/`; current approved plan is the pyprove rename plan.
- Status tokens: proved, bounded_proved, runtime_only, trusted, uncontracted, failed, unknown, unsupported, error.
- Adapters are external executables speaking `pyprove-adapter/1` JSON Lines; core does not bundle a prover.
- Source and docs are English ASCII; user replies are French.
