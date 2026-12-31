from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from pyprove.errors import ConfigError

SEVERITIES = frozenset({"ignore", "warn", "error"})
_DEFAULT_TIMEOUT_MS = 300_000
_MAX_TIMEOUT_MS = 86_400_000


@dataclass(frozen=True, slots=True)
class BackendConfig:
    id: str
    command: tuple[str, ...]
    options: dict[str, Any] = field(default_factory=dict)
    timeout_ms: int | None = None


@dataclass(frozen=True, slots=True)
class OverrideConfig:
    include: tuple[str, ...]
    exclude: tuple[str, ...]
    rules: dict[str, str]


@dataclass(frozen=True, slots=True)
class Config:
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

    def backend_config(self, backend_id: str | None = None) -> BackendConfig:
        selected = backend_id or self.backend
        if not selected:
            raise ConfigError(
                "no backend configured; set [tool.pyprove].backend or pass --backend", code="PYPROVE-CONFIG-002"
            )
        try:
            return self.backends[selected]
        except KeyError as exc:
            available = ", ".join(sorted(self.backends)) or "(none)"
            raise ConfigError(
                f"unknown backend {selected!r}; configured backends: {available}",
                code="PYPROVE-CONFIG-003",
            ) from exc

    def effective_options(
        self, backend_id: str | None = None, cli_options: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        backend = self.backend_config(backend_id)
        merged: dict[str, Any] = dict(self.options)
        merged.update(backend.options)
        if cli_options:
            merged.update(cli_options)
        return merged

    def effective_timeout(self, backend_id: str | None = None, cli_timeout_ms: int | None = None) -> int:
        if cli_timeout_ms is not None:
            return cli_timeout_ms
        backend = self.backend_config(backend_id)
        if backend.timeout_ms is not None:
            return backend.timeout_ms
        return self.timeout_ms


def _as_str_list(raw: Any, field_name: str) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or any(not isinstance(item, str) for item in raw):
        raise ConfigError(f"{field_name} must be a list of strings", code="PYPROVE-CONFIG-004")
    return tuple(raw)


def _as_options(raw: Any, field_name: str) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{field_name} must be a table", code="PYPROVE-CONFIG-004")
    for key, value in raw.items():
        if not isinstance(key, str):
            raise ConfigError(f"{field_name} keys must be strings", code="PYPROVE-CONFIG-004")
        if isinstance(value, (dict, list, int, float, bool, str)) or value is None:
            continue
        raise ConfigError(f"{field_name}.{key} has unsupported value type", code="PYPROVE-CONFIG-004")
    return dict(raw)


def _parse_rules(raw: Any) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError("rules must be a table", code="PYPROVE-CONFIG-004")
    rules: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not isinstance(value, str) or value not in SEVERITIES:
            raise ConfigError(f"invalid rule {key!r}: expected ignore, warn or error", code="PYPROVE-CONFIG-004")
        rules[key] = value
    return rules


def _parse_timeout(raw: Any, field_name: str) -> int:
    if not isinstance(raw, int) or isinstance(raw, bool) or not 1 <= raw <= _MAX_TIMEOUT_MS:
        raise ConfigError(f"{field_name} must be an integer in 1..{_MAX_TIMEOUT_MS}", code="PYPROVE-CONFIG-004")
    return raw


def load_config(
    root: str | Path,
    *,
    cli_backend: str | None = None,
    cli_cache_dir: str | Path | None = None,
    cli_timeout_ms: int | None = None,
    cli_options: dict[str, Any] | None = None,
    env: dict[str, str] | None = None,
    config_file: str | Path | None = None,
) -> Config:
    root_path = Path(root).resolve()
    source = Path(config_file).resolve() if config_file is not None else root_path / "pyproject.toml"
    raw: dict[str, Any] = {}
    if source.is_file():
        try:
            loaded = tomllib.loads(source.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"cannot parse {source}: {exc}", code="PYPROVE-CONFIG-005") from exc
        tool = loaded.get("tool", {})
        if isinstance(tool, dict):
            section = tool.get("pyprove", {})
            if isinstance(section, dict):
                raw = section
            elif section is not None:
                raise ConfigError("[tool.pyprove] must be a table", code="PYPROVE-CONFIG-004")
    environment = os.environ if env is None else env

    raw_backends = raw.get("backends", {})
    if not isinstance(raw_backends, dict):
        raise ConfigError("[tool.pyprove.backends] must be a table", code="PYPROVE-CONFIG-004")
    backends: dict[str, BackendConfig] = {}
    for backend_id, backend_raw in raw_backends.items():
        if not isinstance(backend_id, str) or not isinstance(backend_raw, dict):
            raise ConfigError("each backend must be a named table", code="PYPROVE-CONFIG-004")
        command = _as_str_list(backend_raw.get("command"), f"backends.{backend_id}.command")
        if not command:
            raise ConfigError(f"backends.{backend_id}.command must be a non-empty list", code="PYPROVE-CONFIG-006")
        options = _as_options(backend_raw.get("options"), f"backends.{backend_id}.options")
        timeout = (
            None
            if "timeout_ms" not in backend_raw
            else _parse_timeout(backend_raw["timeout_ms"], f"backends.{backend_id}.timeout_ms")
        )
        backends[backend_id] = BackendConfig(id=backend_id, command=command, options=options, timeout_ms=timeout)

    raw_overrides = raw.get("overrides", [])
    if not isinstance(raw_overrides, list):
        raise ConfigError("[tool.pyprove.overrides] must be an array of tables", code="PYPROVE-CONFIG-004")
    overrides: list[OverrideConfig] = []
    for index, entry in enumerate(raw_overrides):
        if not isinstance(entry, dict):
            raise ConfigError(f"overrides[{index}] must be a table", code="PYPROVE-CONFIG-004")
        include = _as_str_list(entry.get("include"), f"overrides[{index}].include")
        exclude = _as_str_list(entry.get("exclude"), f"overrides[{index}].exclude")
        overrides.append(OverrideConfig(include=include, exclude=exclude, rules=_parse_rules(entry.get("rules"))))

    raw_backend = raw.get("backend")
    if raw_backend is not None and not isinstance(raw_backend, str):
        raise ConfigError("backend must be a string", code="PYPROVE-CONFIG-004")
    env_backend = environment.get("PYPROVE_BACKEND")
    backend = cli_backend if cli_backend is not None else env_backend if env_backend else raw_backend

    raw_cache_dir = raw.get("cache_dir", ".pyprove/cache")
    if not isinstance(raw_cache_dir, str):
        raise ConfigError("cache_dir must be a string", code="PYPROVE-CONFIG-004")
    cache_value = cli_cache_dir if cli_cache_dir is not None else environment.get("PYPROVE_CACHE_DIR", raw_cache_dir)
    raw_timeout = raw.get("timeout_ms", _DEFAULT_TIMEOUT_MS)
    timeout_ms = _parse_timeout(raw_timeout, "timeout_ms")
    env_timeout = environment.get("PYPROVE_TIMEOUT_MS")
    if env_timeout:
        if not env_timeout.isdigit():
            raise ConfigError("PYPROVE_TIMEOUT_MS must be an integer", code="PYPROVE-CONFIG-004")
        timeout_ms = _parse_timeout(int(env_timeout), "PYPROVE_TIMEOUT_MS")
    if cli_timeout_ms is not None:
        timeout_ms = _parse_timeout(cli_timeout_ms, "--timeout-ms")
    if cli_timeout_ms is not None or env_timeout:
        backends = {key: replace(value, timeout_ms=None) for key, value in backends.items()}
    options = _as_options(raw.get("options"), "options")
    if cli_options:
        options.update(cli_options)

    raw_paths = raw.get("paths", ["."])
    paths = _as_str_list(raw_paths, "paths") or (".",)
    raw_preflight = raw.get("preflight", True)
    if not isinstance(raw_preflight, bool):
        raise ConfigError("preflight must be a boolean", code="PYPROVE-CONFIG-004")
    raw_ty_command = raw.get("ty_command", ["ty", "check"])
    raw_ruff_command = raw.get("ruff_command", ["ruff", "check"])
    ty_command = _as_str_list(raw_ty_command, "ty_command")
    ruff_command = _as_str_list(raw_ruff_command, "ruff_command")
    if not ty_command or not ruff_command:
        raise ConfigError("ty_command and ruff_command must be non-empty lists", code="PYPROVE-CONFIG-004")

    baseline = raw.get("baseline")
    if baseline is not None and not isinstance(baseline, str):
        raise ConfigError("baseline must be a string", code="PYPROVE-CONFIG-004")
    approvals = raw.get("approvals")
    if approvals is not None and not isinstance(approvals, str):
        raise ConfigError("approvals must be a string", code="PYPROVE-CONFIG-004")

    return Config(
        root=root_path,
        backend=backend,
        cache_dir=(root_path / cache_value).resolve(),
        timeout_ms=timeout_ms,
        paths=paths,
        preflight=raw_preflight,
        ty_command=ty_command,
        ruff_command=ruff_command,
        backends=backends,
        options=options,
        rules=_parse_rules(raw.get("rules")),
        overrides=tuple(overrides),
        baseline=baseline,
        approvals=approvals,
    )
