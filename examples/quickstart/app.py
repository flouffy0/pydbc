"""Minimal pyprove quickstart example with one contract."""

from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= x")
def double(x: int) -> int:
    """Return twice x for non-negative x."""
    return 2 * x
