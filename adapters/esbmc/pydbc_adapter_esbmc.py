#!/usr/bin/env python3
"""ESBMC adapter compatibility shim; canonical code lives in pydbc.adapters.esbmc."""

from __future__ import annotations

from pydbc.adapters.esbmc import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
