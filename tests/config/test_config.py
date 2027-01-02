"""Tests for configuration loading and validation."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from tests.conftest import write_project

from pyprove.config import load_config
from pyprove.errors import ConfigError

if TYPE_CHECKING:
    from pathlib import Path

SOURCE = "def f(x: int) -> int:\n    return x\n"


def test_defaults_and_pyproject_values(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, options={"mode": "a"})
    config = load_config(root, env={})
    assert config.backend == "mock"
    assert config.cache_dir == (root / ".pyprove/cache").resolve()
    assert config.timeout_ms == 300_000
    assert config.paths == (".",)
    assert config.preflight is False
    assert config.effective_options()["mode"] == "a"


def test_precedence_cli_over_env_over_pyproject(tmp_path: Path) -> None:
    extra = '[tool.pyprove.backends.other]\ncommand = ["python", "-c", "pass"]\ntimeout_ms = 1000\n'
    root = write_project(tmp_path, SOURCE, options={"mode": "file"}, extra=extra)
    environment = {"PYPROVE_BACKEND": "mock", "PYPROVE_CACHE_DIR": "env-cache", "PYPROVE_TIMEOUT_MS": "2000"}
    config = load_config(
        root,
        env=environment,
        cli_backend="other",
        cli_cache_dir="cli-cache",
        cli_timeout_ms=3000,
        cli_options={"mode": "cli"},
    )
    assert config.backend == "other"
    assert config.cache_dir == (root / "cli-cache").resolve()
    assert config.timeout_ms == 3000
    assert config.effective_options() == {"mode": "cli"}
    assert config.effective_timeout() == 3000
    assert config.effective_options("other", {"x": 1})["x"] == 1


def test_unknown_backend_and_missing_backend_are_config_errors(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    config = load_config(root, env={})
    with pytest.raises(ConfigError) as exc:
        config.backend_config("missing")
    assert exc.value.code == "PYPROVE-CONFIG-003"
    (root / "pyproject.toml").write_text("[tool.pyprove]\n", encoding="utf-8")
    bare = load_config(root, env={})
    with pytest.raises(ConfigError) as missing:
        bare.backend_config()
    assert missing.value.code == "PYPROVE-CONFIG-002"


def test_bad_rules_and_commands_fail_closed(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool.pyprove]\nrules = { unproved = 'loud' }\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(tmp_path)
    (tmp_path / "pyproject.toml").write_text("[tool.pyprove.backends.x]\ncommand = []\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(tmp_path)


def test_backend_options_merge_over_top_level(tmp_path: Path) -> None:
    root = write_project(
        tmp_path,
        SOURCE,
        options={"mode": "top", "other": 1},
        extra='[tool.pyprove.backends.mock.options]\nmode = "backend"\n',
    )
    config = load_config(root, env={})
    assert config.effective_options() == {"mode": "backend", "other": 1}


def test_backend_ordered_list_and_max_parallel_parse(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, extra='[tool.pyprove.backends.other]\ncommand = ["python", "-c", "pass"]\n')
    pyproject = root / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    text = text.replace('backend = "mock"', 'backend = ["other", "mock"]\nmax_parallel = 2')
    pyproject.write_text(text, encoding="utf-8")
    config = load_config(root, env={})
    assert config.backend == "other"
    assert config.backend_candidates == ("other", "mock")
    assert config.candidate_backend_ids() == ("other", "mock")
    assert config.max_parallel == 2


def test_cli_backend_candidates_override_config_and_reject_mixed_inputs(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    config = load_config(root, env={}, cli_backends=("mock", "other"))
    assert config.backend_candidates == ("mock", "other")
    assert config.backend == "mock"
    with pytest.raises(ConfigError) as mixed:
        load_config(root, env={}, cli_backend="mock", cli_backends=("mock", "other"))
    assert mixed.value.code == "PYPROVE-CONFIG-004"


@pytest.mark.parametrize(
    "backend_literal",
    ["[]", '["mock", "mock"]', '[""]', "[1]", "123", '""', "true"],
)
def test_invalid_backend_selection_fails_closed(tmp_path: Path, backend_literal: str) -> None:
    root = write_project(tmp_path, SOURCE)
    pyproject = root / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8").replace('backend = "mock"', f"backend = {backend_literal}")
    pyproject.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(root, env={})
    assert exc.value.code == "PYPROVE-CONFIG-004"


@pytest.mark.parametrize("literal", ["0", "-1", "true", '"4"'])
def test_invalid_max_parallel_fails_closed(tmp_path: Path, literal: str) -> None:
    root = write_project(tmp_path, SOURCE)
    pyproject = root / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8").replace(
        'backend = "mock"', f'backend = "mock"\nmax_parallel = {literal}'
    )
    pyproject.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(root, env={})
    assert exc.value.code == "PYPROVE-CONFIG-004"


def test_cli_max_parallel_overrides_config(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    config = load_config(root, env={}, cli_max_parallel=7)
    assert config.max_parallel == 7


def test_unknown_pyprove_config_key_fails_closed(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.pyprove]\nbackend = "mock"\nunknown_setting = 1\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_path)
    assert exc.value.code == "PYPROVE-CONFIG-UNKNOWN"


def test_unknown_backend_config_key_fails_closed(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.pyprove]\nbackend = "mock"\n\n[tool.pyprove.backends.mock]\ncommand = ["mock"]\nunknown_option = 1\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_path)
    assert exc.value.code == "PYPROVE-CONFIG-UNKNOWN"
    assert "tool.pyprove.backends.mock" in str(exc.value)
    assert "unknown_option" in str(exc.value)
