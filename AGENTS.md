# pyprove repository facts

- Python 3.12+ package managed by uv; primary interpreter 3.13.
- Layout: `src/pyprove/` (runtime, CLI, orchestration).
- Distribution: PyPI `pyprove`; Python import package `pyprove`.
- Runtime contract surface: `pyprove.contracts` (`requires`, `ensures`); zero third-party dependencies.
- CLI: `uv run pyprove manifest`, `uv run pyprove verify`; tests: `uv run pytest`.
- Gates: `uv run --frozen ruff check --no-fix .`, `uv run --frozen ruff format --check .`, `uv run --frozen ty check --error-on-warning .`; ruff 0.17.6 and ty 0.0.110 are exact pins checked by `scripts/check-gates.sh`.
- GitHub: public `flouffy0/pyprove`; `dev` integration/default, `main` release-only via PR from `dev`; rulesets in `.github/rulesets/`.
- Plans live in `~/.opencode/plan/`; current approved plan is the pyprove rename plan.
- Python lint policy: ruff `select = ["ALL"]` with documented policy ignores and scoped exceptions in `pyproject.toml`; ty `[rules] all = "error"`; warnings are errors.
- Status tokens: proved, bounded_proved, runtime_only, trusted, uncontracted, failed, unknown, unsupported, error.
- Adapters are external executables speaking `pyprove-adapter/1` JSON Lines; core does not bundle a prover.
- Source and docs are English ASCII; user replies are French.
