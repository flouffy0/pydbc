"""Load and validate [tool.pyprove] configuration from pyproject.toml and the environment."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pyprove.errors import ConfigError

if TYPE_CHECKING:
    from collections.abc import Mapping

SEVERITIES = frozenset({"ignore", "warn", "error"})
_ALLOWED_TOP_LEVEL_KEYS = frozenset(
    {
        "approvals",
        "backend",
        "backends",
        "baseline",
        "cache_dir",
        "max_parallel",
        "options",
        "overrides",
        "paths",
        "preflight",
        "rules",
        "ruff_command",
        "timeout_ms",
        "ty_command",
    }
)
_ALLOWED_BACKEND_KEYS = frozenset({"command", "options", "timeout_ms"})
_DEFAULT_TIMEOUT_MS = 300_000
_MAX_TIMEOUT_MS = 86_400_000
_MAX_PARALLEL = 256


@dataclass(frozen=True, slots=True)
class BackendConfig:
    """Configuration of one named proof backend."""

    id: str
    command: tuple[str, ...]
    options: dict[str, Any] = field(default_factory=dict)
    timeout_ms: int | None = None


@dataclass(frozen=True, slots=True)
class OverrideConfig:
    """Rule override scoped to matching file paths."""

    include: tuple[str, ...]
    exclude: tuple[str, ...]
    rules: dict[str, str]


@dataclass(frozen=True, slots=True)
class Config:
    """Resolved pyprove configuration for one project root."""

    root: Path
    backend: str | None
    cache_dir: Path
    timeout_ms: int
    paths: tuple[str, ...]
    preflight: bool
    ty_command: tuple[str, ...]
    ruff_command: tuple[str, ...]
    backends: dict[str, BackendConfig]
    options: dict[str, Any]
    rules: dict[str, str]
    overrides: tuple[OverrideConfig, ...]
    baseline: str | None = None
    approvals: str | None = None
    backend_candidates: tuple[str, ...] = ()
    max_parallel: int = 4

    def candidate_backend_ids(self) -> tuple[str, ...]:
        """Return configured ordered backend candidates (legacy single included)."""
        if self.backend_candidates:
            return self.backend_candidates
        if self.backend is not None and self.backend != "":
            return (self.backend,)
        return ()

    def backend_config(self, backend_id: str | None = None) -> BackendConfig:
        """Return the selected backend configuration or raise ConfigError."""
        selected = backend_id or self.backend
        if selected is None or selected == "":
            msg = "no backend configured; set [tool.pyprove].backend (name or ordered list) or pass --backend"
            raise ConfigError(msg, code="PYPROVE-CONFIG-002")
        try:
            return self.backends[selected]
        except KeyError as exc:
            available = ", ".join(sorted(self.backends)) or "(none)"
            msg = f"unknown backend {selected!r}; configured backends: {available}"
            raise ConfigError(
                msg,
                code="PYPROVE-CONFIG-003",
            ) from exc

    def effective_options(
        self, backend_id: str | None = None, cli_options: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Merge global, backend and CLI options for the selected backend."""
        backend = self.backend_config(backend_id)
        merged: dict[str, Any] = dict(self.options)
        merged.update(backend.options)
        if cli_options is not None:
            merged.update(cli_options)
        return merged

    def effective_timeout(self, backend_id: str | None = None, cli_timeout_ms: int | None = None) -> int:
        """Resolve the effective timeout from CLI, backend or global settings."""
        if cli_timeout_ms is not None:
            return cli_timeout_ms
        backend = self.backend_config(backend_id)
        if backend.timeout_ms is not None:
            return backend.timeout_ms
        return self.timeout_ms


def _as_str_list(raw: object, field_name: str) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or any(not isinstance(item, str) for item in raw):
        msg = f"{field_name} must be a list of strings"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return tuple(item for item in raw if isinstance(item, str))


def _as_options(raw: object, field_name: str) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        msg = f"{field_name} must be a table"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    for key, value in raw.items():
        if not isinstance(key, str):
            msg = f"{field_name} keys must be strings"
            raise ConfigError(msg, code="PYPROVE-CONFIG-004")
        if isinstance(value, (dict, list, int, float, bool, str)) or value is None:
            continue
        msg = f"{field_name}.{key} has unsupported value type"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return dict(raw)


def _parse_rules(raw: object) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        msg = "rules must be a table"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    rules: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not isinstance(value, str) or value not in SEVERITIES:
            msg = f"invalid rule {key!r}: expected ignore, warn or error"
            raise ConfigError(msg, code="PYPROVE-CONFIG-004")
        rules[key] = value
    return rules


def _parse_timeout(raw: object, field_name: str) -> int:
    if not isinstance(raw, int) or isinstance(raw, bool) or not 1 <= raw <= _MAX_TIMEOUT_MS:
        msg = f"{field_name} must be an integer in 1..{_MAX_TIMEOUT_MS}"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return raw


def _load_raw_config(source: Path) -> dict[str, Any]:
    if not source.is_file():
        return {}
    try:
        loaded = tomllib.loads(source.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        msg = f"cannot parse {source}: {exc}"
        raise ConfigError(msg, code="PYPROVE-CONFIG-005") from exc
    tool = loaded.get("tool", {})
    if not isinstance(tool, dict):
        return {}
    section = tool.get("pyprove", {})
    if section is None:
        return {}
    if not isinstance(section, dict):
        msg = "[tool.pyprove] must be a table"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return section


def _reject_unknown_keys(section: str, raw: dict[str, Any], allowed: frozenset[str]) -> None:
    unknown = sorted(key for key in raw if key not in allowed)
    if not unknown:
        return
    names = ", ".join(repr(key) for key in unknown)
    msg = f"unknown key {names} in [{section}]"
    raise ConfigError(msg, code="PYPROVE-CONFIG-UNKNOWN")


def _parse_backend(backend_id: str, backend_raw: object) -> BackendConfig:
    if not isinstance(backend_id, str) or not isinstance(backend_raw, dict):
        msg = "each backend must be a named table"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    _reject_unknown_keys(f"tool.pyprove.backends.{backend_id}", backend_raw, _ALLOWED_BACKEND_KEYS)
    command = _as_str_list(backend_raw.get("command"), f"backends.{backend_id}.command")
    if not command:
        msg = f"backends.{backend_id}.command must be a non-empty list"
        raise ConfigError(msg, code="PYPROVE-CONFIG-006")
    options = _as_options(backend_raw.get("options"), f"backends.{backend_id}.options")
    timeout = (
        None
        if "timeout_ms" not in backend_raw
        else _parse_timeout(backend_raw["timeout_ms"], f"backends.{backend_id}.timeout_ms")
    )
    return BackendConfig(id=backend_id, command=command, options=options, timeout_ms=timeout)


def _parse_backends(raw: dict[str, Any]) -> dict[str, BackendConfig]:
    raw_backends = raw.get("backends", {})
    if not isinstance(raw_backends, dict):
        msg = "[tool.pyprove.backends] must be a table"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return {backend_id: _parse_backend(backend_id, backend_raw) for backend_id, backend_raw in raw_backends.items()}


def _parse_override(index: int, entry: object) -> OverrideConfig:
    if not isinstance(entry, dict):
        msg = f"overrides[{index}] must be a table"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    include = _as_str_list(entry.get("include"), f"overrides[{index}].include")
    exclude = _as_str_list(entry.get("exclude"), f"overrides[{index}].exclude")
    return OverrideConfig(include=include, exclude=exclude, rules=_parse_rules(entry.get("rules")))


def _parse_overrides(raw: dict[str, Any]) -> tuple[OverrideConfig, ...]:
    raw_overrides = raw.get("overrides", [])
    if not isinstance(raw_overrides, list):
        msg = "[tool.pyprove.overrides] must be an array of tables"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return tuple(_parse_override(index, entry) for index, entry in enumerate(raw_overrides))


def _validate_backend_ids(raw: object, field_name: str) -> tuple[str, ...]:
    if not isinstance(raw, (list, tuple)) or not raw:
        msg = f"{field_name} must be a non-empty ordered list of backend names"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    values: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item:
            msg = f"{field_name} entries must be non-empty strings"
            raise ConfigError(msg, code="PYPROVE-CONFIG-004")
        values.append(item)
    if len(set(values)) != len(values):
        msg = f"{field_name} must not contain duplicate backend names"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return tuple(values)


def _resolve_backend_candidates(
    raw: dict[str, Any],
    cli_backend: str | None,
    cli_backends: tuple[str, ...],
    environment: Mapping[str, str],
) -> tuple[str, ...]:
    raw_backend = raw.get("backend")
    if raw_backend is None:
        candidates: tuple[str, ...] = ()
    elif isinstance(raw_backend, str):
        if not raw_backend:
            msg = "backend must not be empty"
            raise ConfigError(msg, code="PYPROVE-CONFIG-004")
        candidates = (raw_backend,)
    elif isinstance(raw_backend, list):
        candidates = _validate_backend_ids(raw_backend, "backend")
    else:
        msg = "backend must be a string or an ordered list of backend names"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    env_backend = environment.get("PYPROVE_BACKEND")
    if env_backend is not None and env_backend != "":
        candidates = (env_backend,)
    if cli_backends and cli_backend is not None:
        msg = "pass either a single --backend or repeated --backend options, not both"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    if cli_backends:
        candidates = _validate_backend_ids(cli_backends, "--backend")
    elif cli_backend is not None:
        if not cli_backend:
            msg = "--backend must not be empty"
            raise ConfigError(msg, code="PYPROVE-CONFIG-004")
        candidates = (cli_backend,)
    return candidates


def _resolve_max_parallel(raw: dict[str, Any], cli_max_parallel: int | None) -> int:
    value = raw.get("max_parallel", 4)
    if cli_max_parallel is not None:
        value = cli_max_parallel
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= _MAX_PARALLEL:
        msg = f"max_parallel must be an integer in 1..{_MAX_PARALLEL}"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return value


def _resolve_cache_dir(
    raw: dict[str, Any], cli_cache_dir: str | Path | None, environment: Mapping[str, str]
) -> str | Path:
    raw_cache_dir = raw.get("cache_dir", ".pyprove/cache")
    if not isinstance(raw_cache_dir, str):
        msg = "cache_dir must be a string"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    if cli_cache_dir is not None:
        return cli_cache_dir
    override = environment.get("PYPROVE_CACHE_DIR")
    return raw_cache_dir if override is None else override


def _resolve_timeout(
    raw: dict[str, Any],
    cli_timeout_ms: int | None,
    environment: Mapping[str, str],
) -> tuple[int, bool]:
    timeout_ms = _parse_timeout(raw.get("timeout_ms", _DEFAULT_TIMEOUT_MS), "timeout_ms")
    env_timeout = environment.get("PYPROVE_TIMEOUT_MS")
    env_override = env_timeout is not None and env_timeout != ""
    if env_override:
        if not env_timeout.isdigit():
            msg = "PYPROVE_TIMEOUT_MS must be an integer"
            raise ConfigError(msg, code="PYPROVE-CONFIG-004")
        timeout_ms = _parse_timeout(int(env_timeout), "PYPROVE_TIMEOUT_MS")
    if cli_timeout_ms is not None:
        timeout_ms = _parse_timeout(cli_timeout_ms, "--timeout-ms")
    return timeout_ms, cli_timeout_ms is not None or env_override


def _resolve_options(raw: dict[str, Any], cli_options: dict[str, Any] | None) -> dict[str, Any]:
    options = _as_options(raw.get("options"), "options")
    if cli_options is not None:
        options.update(cli_options)
    return options


def _parse_preflight(raw: dict[str, Any]) -> bool:
    raw_preflight = raw.get("preflight", True)
    if not isinstance(raw_preflight, bool):
        msg = "preflight must be a boolean"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return raw_preflight


def _parse_commands(raw: dict[str, Any]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    ty_command = _as_str_list(raw.get("ty_command", ["ty", "check"]), "ty_command")
    ruff_command = _as_str_list(raw.get("ruff_command", ["ruff", "check"]), "ruff_command")
    if not ty_command or not ruff_command:
        msg = "ty_command and ruff_command must be non-empty lists"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return ty_command, ruff_command


def _optional_string(raw: dict[str, Any], key: str) -> str | None:
    value = raw.get(key)
    if value is not None and not isinstance(value, str):
        msg = f"{key} must be a string"
        raise ConfigError(msg, code="PYPROVE-CONFIG-004")
    return value if isinstance(value, str) else None


def load_config(  # noqa: PLR0913 - CLI and environment override inputs are explicit keyword API
    root: str | Path,
    *,
    cli_backend: str | None = None,
    cli_backends: tuple[str, ...] = (),
    cli_cache_dir: str | Path | None = None,
    cli_timeout_ms: int | None = None,
    cli_options: dict[str, Any] | None = None,
    cli_max_parallel: int | None = None,
    env: dict[str, str] | None = None,
    config_file: str | Path | None = None,
) -> Config:
    """Load configuration for root with CLI overrides and environment defaults."""
    root_path = Path(root).resolve()
    source = Path(config_file).resolve() if config_file is not None else root_path / "pyproject.toml"
    raw = _load_raw_config(source)
    _reject_unknown_keys("tool.pyprove", raw, _ALLOWED_TOP_LEVEL_KEYS)
    environment = os.environ if env is None else env
    backends = _parse_backends(raw)
    overrides = _parse_overrides(raw)
    backend_candidates = _resolve_backend_candidates(raw, cli_backend, cli_backends, environment)
    backend = backend_candidates[0] if backend_candidates else None
    cache_dir = _resolve_cache_dir(raw, cli_cache_dir, environment)
    timeout_ms, timeout_override = _resolve_timeout(raw, cli_timeout_ms, environment)
    if timeout_override:
        backends = {key: replace(value, timeout_ms=None) for key, value in backends.items()}
    options = _resolve_options(raw, cli_options)
    paths = _as_str_list(raw.get("paths", ["."]), "paths") or (".",)
    preflight = _parse_preflight(raw)
    ty_command, ruff_command = _parse_commands(raw)
    baseline = _optional_string(raw, "baseline")
    approvals = _optional_string(raw, "approvals")
    max_parallel = _resolve_max_parallel(raw, cli_max_parallel)
    return Config(
        root=root_path,
        backend=backend,
        cache_dir=(root_path / cache_dir).resolve(),
        timeout_ms=timeout_ms,
        paths=paths,
        preflight=preflight,
        ty_command=ty_command,
        ruff_command=ruff_command,
        backends=backends,
        options=options,
        rules=_parse_rules(raw.get("rules")),
        overrides=overrides,
        baseline=baseline,
        approvals=approvals,
        backend_candidates=backend_candidates,
        max_parallel=max_parallel,
    )
