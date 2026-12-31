#!/usr/bin/env python3
"""Touchstone adapter compatibility shim; canonical code lives in pydbc.adapters.touchstone."""

from __future__ import annotations

from pydbc.adapters.touchstone import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
