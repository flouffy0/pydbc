#!/usr/bin/env python3
"""Touchstone adapter compatibility shim; canonical code lives in pyprove.adapters.touchstone."""

from __future__ import annotations

from pyprove.adapters.touchstone import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
