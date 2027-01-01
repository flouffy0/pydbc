# Security policy

## Supported versions

Security fixes are provided for the current published 0.1.x line. The package
has no runtime dependencies.

## Reporting a vulnerability

Do not open a public issue for a security vulnerability. Use GitHub private
vulnerability reporting:

https://github.com/flouffy0/pyprove/security/advisories/new

Include a minimal reproduction, affected version, impact and any suggested
fix. Confirmed findings are fixed through a pull request to `dev` and released
through a dedicated `dev -> main` release pull request.

## Security model and trust boundaries

- `@pyprove` only stores target metadata and returns the original object.
  Contract clauses are lazy lambda no-ops; normal execution never evaluates
  contract expressions and never runs proofs. String contract decorators and
  v1 manifests are rejected.
- Opt-in `pyprove.runtime.check_contracts` extracts v2 clauses from source,
  validates them with the restricted grammar and evaluates them with a safe
  AST interpreter. It does not use Python `eval`; only bound parameters,
  finite bounded quantifier domains, typed built-in/container literals,
  `result`/`old`, safe builtins (`abs`, `min`, `max`, `len`) and
  callables explicitly declared `@pyprove(pure=True)` or
  `@pyprove(predicate=True)` and resolved from the function globals are
  callable. Type domains, attributes/heap state, methods/classes and loop
  clauses fail closed.
- `pyprove verify` runs preflight commands and proof adapters configured in the
  project's `pyproject.toml`. Treat an untrusted repository configuration as
  untrusted code: run verification in an isolated environment or container.
  `--no-preflight` disables ty/ruff preflight but does not make adapter
  commands untrusted-safe.
- The cache is a local optimization, not a portable proof certificate. Protect
  the cache directory from untrusted writers.
- GitHub Actions are pinned to full commit SHAs. Dependabot monitors `uv`
  dependencies and GitHub Actions on `dev`; secret scanning, push protection
  and private vulnerability reporting are enabled.
- PyPI publication uses OIDC Trusted Publishing in the `pypi` environment;
  no PyPI token is stored in the repository.
