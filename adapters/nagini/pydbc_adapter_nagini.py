#!/usr/bin/env python3
"""Nagini adapter compatibility shim; canonical code lives in pydbc.adapters.nagini."""

from __future__ import annotations

from pydbc.adapters.nagini import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
