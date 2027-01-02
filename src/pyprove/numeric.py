# noqa: D100 - Touchstone excludes string literals from the proved subset.
from __future__ import annotations

from pyprove import ensures, pyprove, requires, result


@pyprove
def clamp_int(value: int, low: int, high: int) -> int:  # noqa: D103
    requires(lambda: low <= high)
    ensures(lambda: result() >= low)
    ensures(lambda: result() <= high)
    if value < low:
        return low
    if value > high:
        return high
    return value
