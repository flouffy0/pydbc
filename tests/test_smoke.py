from __future__ import annotations

import pydbc


def test_package_exposes_version_and_contract_decorators() -> None:
    assert pydbc.__version__ == "0.1.0"
    assert callable(pydbc.requires)
    assert callable(pydbc.ensures)
