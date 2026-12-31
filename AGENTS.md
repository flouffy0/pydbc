# pydbc repository facts

- Python 3.12+ package managed by uv; primary interpreter 3.13.
- Layout: `src/pydbc/` (runtime, CLI, orchestration) and `src/pydbc/mcp_server.py`.
- Runtime contract surface: `pydbc.contracts` (`requires`, `ensures`); zero third-party dependencies.
- CLI: `uv run pydbc manifest`, `uv run pydbc verify`; tests: `uv run pytest`.
- Gates: `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`.
- Plans live in `~/.opencode/plan/`; approved plan is `plan-2026-12-31-pydbc.md`.
- Status tokens: proved, bounded_proved, runtime_only, trusted, uncontracted, failed, unknown, unsupported, error.
- Adapters are external executables speaking `pydbc-adapter/1` JSON Lines; core does not bundle a prover.
- Source and docs are English ASCII; user replies are French.
