"""Multi-backend example with two ordered conformance mock candidates."""

from pyprove import ensures, pyprove, requires, result


@pyprove(backends=("primary", "secondary"))
def double(x: int) -> int:
    """Return twice x for non-negative x."""
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    return 2 * x
