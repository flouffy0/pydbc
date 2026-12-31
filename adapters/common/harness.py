"""Compatibility shim; canonical harness lives in pyprove.adapters._harness."""

from __future__ import annotations

from pyprove.adapters._harness import HarnessError, StructuralInfo, build_harness

__all__ = ["HarnessError", "StructuralInfo", "build_harness"]
