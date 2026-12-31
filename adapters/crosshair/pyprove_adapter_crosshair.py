#!/usr/bin/env python3
"""CrossHair adapter compatibility shim; canonical code lives in pyprove.adapters.crosshair."""

from __future__ import annotations

from pyprove.adapters.crosshair import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
