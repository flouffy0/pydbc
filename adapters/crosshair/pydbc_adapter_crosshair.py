#!/usr/bin/env python3
"""CrossHair adapter compatibility shim; canonical code lives in pydbc.adapters.crosshair."""

from __future__ import annotations

from pydbc.adapters.crosshair import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
