#!/usr/bin/env python3
"""Mock adapter compatibility shim; canonical code lives in pyprove.adapters.mock."""

from __future__ import annotations

from pyprove.adapters.mock import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
