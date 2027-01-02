# Public API inventory

This page lists the public surface covered by [stability.md](stability.md) and
ADR pyprove/0032. Everything not listed here is internal or experimental.

## Python package

`import pyprove` exports exactly the names in `pyprove.__all__`:

| Export | Kind |
| --- | --- |
| `CONTRACT_ATTR` | Metadata attribute name holding extracted contracts. |
| `PYPROVE_TARGET_ATTR` | Metadata attribute name holding target options. |
| `ContractBundle` | Extracted contract bundle type. |
| `ContractClause` | Extracted contract clause type. |
| `PyproveTarget` | Immutable target option record. |
| `SpecificationUsageError` | Specification helper evaluated outside a contract. |
| `ensures` | Postcondition helper. |
| `exists` | Existential quantifier helper. |
| `forall` | Universal quantifier helper. |
| `get_contracts` | Read the contract bundle attached to an item. |
| `get_pyprove_target` | Read the target options attached to an item. |
| `iff` | Logical equivalence helper. |
| `implies` | Logical implication helper. |
| `invariant` | Loop or class invariant helper. |
| `let` | Local binder helper. |
| `old` | Pre-state expression helper for postconditions. |
| `pyprove` | Target decorator. |
| `requires` | Precondition helper. |
| `result` | Return-value helper for postconditions. |
| `typed` | Typed literal helper. |
| `variant` | Termination measure helper. |

`pyprove.__version__` is the installed package version.

Experimental runtime helper: `pyprove.runtime.check_contracts` is opt-in and
documented in [contracts.md](contracts.md), but is not part of `__all__`
and remains experimental.

## CLI commands

Entry point: `pyprove` (`pyprove.cli:main_entry`). Options are documented
in [cli.md](cli.md); exit codes `0`/`1`/`2` are defined in
[stability.md](stability.md).

- `pyprove manifest [PATH] [--format json|human] [--output FILE] [--config FILE]`
- `pyprove verify [PATH] [OPTIONS]`
- `pyprove diff [PATH] --base MANIFEST [--approvals FILE] [--format json|human] [--output FILE]`
- `pyprove retirement validate FILE [--format json|human] [--output FILE]`
- `pyprove setup [PATH] [--backend ID | --profile NAME] [--check]`
- `pyprove init [PATH]`
- `pyprove doctor [PATH] [--format json|human]`
- `pyprove cache clear [PATH] [--format human|json]`

Bare `pyprove [PATH] [VERIFY OPTIONS]` defaults to `pyprove verify . --all`.

## Adapter entry points

All adapters speak [adapter protocol 1](adapter-protocol.md)
(`pyprove-adapter/1`):

- `pyprove-adapter-mock` -> `pyprove.adapters.mock:main`
- `pyprove-adapter-crosshair` -> `pyprove.adapters.crosshair:main`
- `pyprove-adapter-esbmc` -> `pyprove.adapters.esbmc:main`
- `pyprove-adapter-touchstone` -> `pyprove.adapters.touchstone:main`
- `pyprove-adapter-nagini` -> `pyprove.adapters.nagini:main`

External adapters are executables that speak the same JSON Lines protocol on
stdin/stdout; see [adapter-protocol.md](adapter-protocol.md).

## Schema files

- `schemas/manifest.schema.json`: `pyprove.manifest.v2`
- `schemas/baseline.schema.json`: `pyprove.baseline.v1`
- `schemas/cache-entry.schema.json`: `pyprove.cache-entry.v1`
- `schemas/report.schema.json`: `pyprove.report.v1`
- `schemas/retirement.schema.json`: `pyprove.retirement.v1`

All schemas use JSON Schema draft 2020-12.
