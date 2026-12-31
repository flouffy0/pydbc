"""Compatibility shim; canonical harness lives in pydbc.adapters._harness."""

from __future__ import annotations

from pydbc.adapters._harness import HarnessError, StructuralInfo, build_harness

__all__ = ["HarnessError", "StructuralInfo", "build_harness"]
