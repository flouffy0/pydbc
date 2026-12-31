#!/usr/bin/env python3
"""ESBMC adapter compatibility shim; canonical code lives in pyprove.adapters.esbmc."""

from __future__ import annotations

from pyprove.adapters.esbmc import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
