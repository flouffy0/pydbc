"""Protocol adapter frame size guard."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest

from pyprove import protocol
from pyprove.errors import ProtocolError

if TYPE_CHECKING:
    from pathlib import Path


def test_oversized_adapter_frame_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(protocol, "MAX_ADAPTER_FRAME_BYTES", 64)
    script = "import sys; sys.stdout.write('{\"id\":1,\"x\":\"' + 'x' * 200 + '\"}\\n')"
    with pytest.raises(ProtocolError) as exc:
        protocol.run_adapter_requests((sys.executable, "-c", script), tmp_path, [{"id": 1}], timeout_ms=5000)
    assert exc.value.code == "PYPROVE-PROTOCOL-FRAME"


def test_valid_adapter_frame_under_limit_is_accepted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(protocol, "MAX_ADAPTER_FRAME_BYTES", 128)
    script = 'import sys; sys.stdout.write(\'{"id":1,"protocol":"pyprove-adapter/1","result":{"ok":true}}\\n\')'
    responses = protocol.run_adapter_requests((sys.executable, "-c", script), tmp_path, [{"id": 1}], timeout_ms=5000)
    assert responses == [{"ok": True}]
