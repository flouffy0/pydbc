"""Tests for core v2 capability gating before adapter invocation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.conftest import MOCK_ADAPTER, write_project

from pyprove.status import Status
from pyprove.verify import VerifyOptions, run_verify

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

SOURCE = (
    "from pyprove import ensures, pyprove, requires, result\n"
    "\n"
    "@pyprove\n"
    "def double(x: int) -> int:\n"
    "    requires(lambda: x >= 0)\n"
    "    ensures(lambda: result() >= x)\n"
    "    return 2 * x\n"
)


def test_core_rejects_obligation_features_missing_from_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = tmp_path / "verify-called"
    script = tmp_path / "limited_adapter.py"
    script.write_text(
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "for line in sys.stdin:\n"
        "    request = json.loads(line)\n"
        "    if request['method'] == 'describe':\n"
        "        result = {\n"
        "            'adapter': {'id': 'limited', 'version': '1'},\n"
        "            'backends': [{'id': 'mock', 'version': '1', 'proof_strength': 'unbounded'}],\n"
        "            'capabilities': {\n"
        "                'contract_features': ['requires', 'ensures'],\n"
        "                'item_kinds': ['function'],\n"
        "                'proof_strength': {'contract': 'unbounded'},\n"
        "                'reports_assumptions': True,\n"
        "                'reports_trusted_items': True,\n"
        "                'modular_callee_contracts': False,\n"
        "                'translation_id': 'limited.v2',\n"
        "                'supports_fresh': True,\n"
        "                'v2_features': ['requires', 'ensures'],\n"
        "            },\n"
        "        }\n"
        "    elif request['method'] == 'verify':\n"
        "        Path(os.environ['CAPABILITY_MARKER']).write_text('called')\n"
        "        result = {'results': []}\n"
        "    else:\n"
        "        result = {'error': 'unknown method'}\n"
        "    frame = {'protocol': 'pyprove-adapter/1', 'id': request['id'], 'result': result}\n"
        "    print(json.dumps(frame, sort_keys=True, separators=(',', ':')))\n",
        encoding="utf-8",
    )
    root = write_project(tmp_path / "project", SOURCE, preflight=False)
    pyproject = root / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace(str(MOCK_ADAPTER), str(script)),
        encoding="utf-8",
    )
    monkeypatch.setenv("CAPABILITY_MARKER", str(marker))
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    assert result.passed is False
    assert result.evidences[0].status is Status.UNSUPPORTED
    assert result.evidences[0].diagnostics[0].code == "PYPROVE-UNSUPPORTED-CAPABILITY"
    assert "result" in result.evidences[0].diagnostics[0].message
    assert not marker.exists()
