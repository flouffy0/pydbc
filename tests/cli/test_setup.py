"""Setup CLI validation errors."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import run_cli


def _root(tmp_path: Path, text: str = '[project]\nname = "demo"\nversion = "0"\n') -> Path:
    root = tmp_path / "project"
    root.mkdir(parents=True)
    (root / "pyproject.toml").write_text(text, encoding="utf-8")
    return root


def test_setup_rejects_unknown_backend_and_unmanaged_config(tmp_path: Path) -> None:
    root = _root(tmp_path)
    code, _, err = run_cli("setup", str(root), "--backend", "unknown")
    assert code == 2 and "PYPROVE-SETUP-BACKEND" in err  # noqa: PT018
    root2 = _root(tmp_path / "b", '[tool.pyprove]\nbackend = "mock"\n')
    code2, _, err2 = run_cli("setup", str(root2), "--backend", "touchstone")
    assert code2 == 2 and "PYPROVE-SETUP-CONFIG" in err2  # noqa: PT018


def _fake_uv(tmp_path: Path, version: str) -> Path:
    import stat  # noqa: PLC0415 - the fake uv only needs the executable bit
    import sys  # noqa: PLC0415 - interpreter path used in generated shebangs

    executable_name, tool_version = version.split(" ", 1)
    package_name = {"crosshair": "crosshair-tool", "nagini": "nagini", "touchstone": "touchstone-prover"}[
        executable_name
    ]
    bin_dir = tmp_path / "tool-bin"
    bin_dir.mkdir(parents=True)
    exe = tmp_path / "uv"
    exe.write_text(
        f"#!{sys.executable}\n"
        "import pathlib, stat, sys\n"
        f"bin_dir = pathlib.Path({str(bin_dir)!r})\n"
        f"version = {version!r}\n"
        f"executable_name = {executable_name!r}\n"
        f"listed = {package_name!r} + ' v' + {tool_version!r}\n"
        "args = sys.argv[1:]\n"
        "if args[:3] == ['tool', 'dir', '--bin']:\n"
        "    print(bin_dir)\n"
        "elif args[:2] == ['tool', 'install']:\n"
        "    target = bin_dir / executable_name\n"
        "    target.write_text('#!' + sys.executable + '\\nprint(' + repr(version) + ')\\n')\n"
        "    target.chmod(target.stat().st_mode | stat.S_IEXEC)\n"
        "elif args[:2] == ['tool', 'list']:\n"
        "    print(listed)\n"
        "else:\n"
        "    raise SystemExit(3)\n",
        encoding="utf-8",
    )
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return exe


def test_setup_touchstone_writes_managed_config(tmp_path: Path) -> None:
    import tomllib  # noqa: PLC0415 - only this test parses generated TOML

    root = _root(tmp_path)
    uv = _fake_uv(tmp_path, "touchstone 1.62.0")
    code, _, err = run_cli("setup", str(root), "--backend", "touchstone", env={"PYPROVE_UV": str(uv)})
    assert code == 0, err
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["tool"]["pyprove"]["backend"] == "touchstone"
    backend = data["tool"]["pyprove"]["backends"]["touchstone"]
    assert backend["command"] == ["pyprove-adapter-touchstone"]
    assert Path(backend["options"]["touchstone_command"][0]).is_file()


def test_setup_mismatch_does_not_write_and_rerun_is_idempotent(tmp_path: Path) -> None:
    root = _root(tmp_path)
    original = (root / "pyproject.toml").read_text(encoding="utf-8")
    bad = _fake_uv(tmp_path / "bad", "touchstone 9.9.9")
    code, _, err = run_cli("setup", str(root), "--backend", "touchstone", env={"PYPROVE_UV": str(bad)})
    assert code == 2 and "PYPROVE-SETUP-VERSION" in err  # noqa: PT018
    assert (root / "pyproject.toml").read_text(encoding="utf-8") == original
    good = _fake_uv(tmp_path / "good", "touchstone 1.62.0")
    assert run_cli("setup", str(root), "--backend", "touchstone", env={"PYPROVE_UV": str(good)})[0] == 0
    assert run_cli("setup", str(root), "--backend", "touchstone", env={"PYPROVE_UV": str(good)})[0] == 0
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert text.count("# pyprove setup begin") == 1
    assert text.count("[tool.pyprove.backends.touchstone]") == 1


def test_setup_rerun_preserves_outside_content_and_rejects_unmanaged_config(tmp_path: Path) -> None:
    root = _root(
        tmp_path,
        '[project]\nname = "demo"\nversion = "0"\n\n[tool.ruff]\nline-length = 100\n',
    )
    good = _fake_uv(tmp_path, "touchstone 1.62.0")
    env = {"PYPROVE_UV": str(good)}
    assert run_cli("setup", str(root), "--backend", "touchstone", env=env)[0] == 0
    assert run_cli("setup", str(root), "--backend", "touchstone", env=env)[0] == 0
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert text.startswith('[project]\nname = "demo"\nversion = "0"\n\n[tool.ruff]\nline-length = 100\n')
    assert text.count("[tool.ruff]") == 1
    unmanaged = text.replace("# pyprove setup begin\n", "").replace("# pyprove setup end\n", "")
    (root / "pyproject.toml").write_text(unmanaged, encoding="utf-8")
    code, _, err = run_cli("setup", str(root), "--backend", "touchstone", env=env)
    assert code == 2
    assert "PYPROVE-SETUP-CONFIG" in err
    assert (root / "pyproject.toml").read_text(encoding="utf-8") == unmanaged


def test_setup_crosshair_writes_backend_config(tmp_path: Path) -> None:
    import tomllib  # noqa: PLC0415 - only this test parses generated TOML

    root = _root(tmp_path)
    uv = _fake_uv(tmp_path, "crosshair 0.0.119")
    code, _, err = run_cli("setup", str(root), "--backend", "crosshair", env={"PYPROVE_UV": str(uv)})
    assert code == 0, err
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["tool"]["pyprove"]["backend"] == "crosshair"
    assert data["tool"]["pyprove"]["backends"]["crosshair"]["command"] == ["pyprove-adapter-crosshair"]


def test_setup_rejects_missing_nagini_runtime_without_writing(tmp_path: Path) -> None:
    root = _root(tmp_path)
    original = (root / "pyproject.toml").read_text(encoding="utf-8")
    uv = _fake_uv(tmp_path, "nagini 1.3.1")
    code, _, err = run_cli("setup", str(root), "--backend", "nagini", env={"PYPROVE_UV": str(uv), "PATH": ""})
    assert code == 2 and "PYPROVE-SETUP-NAGINI" in err  # noqa: PT018
    assert (root / "pyproject.toml").read_text(encoding="utf-8") == original


def test_setup_nagini_writes_backend_config(tmp_path: Path) -> None:
    import stat  # noqa: PLC0415 - only this test creates a fake java executable
    import sys  # noqa: PLC0415 - interpreter path used in the fake java shebang
    import tomllib  # noqa: PLC0415 - only this test parses generated TOML

    root = _root(tmp_path)
    uv = _fake_uv(tmp_path / "nagini", "nagini 1.3.1")
    java_bin = tmp_path / "java-bin"
    java_bin.mkdir()
    java = java_bin / "java"
    java.write_text(f"#!{sys.executable}\nraise SystemExit(0)\n", encoding="utf-8")
    java.chmod(java.stat().st_mode | stat.S_IEXEC)
    env = {"PYPROVE_UV": str(uv), "PATH": str(java_bin)}
    code, _, err = run_cli("setup", str(root), "--backend", "nagini", env=env)
    assert code == 0, err
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["tool"]["pyprove"]["backend"] == "nagini"
    backend = data["tool"]["pyprove"]["backends"]["nagini"]
    assert backend["command"] == ["pyprove-adapter-nagini"]
    assert Path(backend["options"]["nagini_command"][0]).is_file()
    assert backend["timeout_ms"] == 300_000


def test_setup_profile_falsify_configures_crosshair(tmp_path: Path) -> None:
    root = _root(tmp_path)
    uv = _fake_uv(tmp_path, "crosshair 0.0.119")
    code, _, err = run_cli("setup", str(root), "--profile", "falsify", env={"PYPROVE_UV": str(uv)})
    assert code == 0, err
    code2, _, err2 = run_cli("setup", str(root), "--profile", "falsify", "--backend", "touchstone")
    assert code2 == 2 and "PYPROVE-SETUP-ARGS" in err2  # noqa: PT018
