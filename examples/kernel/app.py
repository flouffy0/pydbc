"""Minimal pyprove v2 kernel example for the real Touchstone quickstart."""

from pyprove import ensures, pyprove, requires, result


@pyprove
def double(x: int) -> int:
    """Return twice x for non-negative x."""
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    return 2 * x
