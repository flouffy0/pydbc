#!/usr/bin/env python3
"""Mock adapter compatibility shim; canonical code lives in pydbc.adapters.mock."""

from __future__ import annotations

from pydbc.adapters.mock import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
