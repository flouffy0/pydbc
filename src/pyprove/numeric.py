"""Pure integer helpers carrying pyprove v2 contracts."""

from __future__ import annotations

from pyprove.contracts import ensures, requires
from pyprove.spec import pyprove, result


@pyprove
def clamp_int(value: int, low: int, high: int) -> int:
    """Clamp value into the inclusive range low..high."""
    requires(lambda: low <= high)
    ensures(lambda: result() >= low)
    ensures(lambda: result() <= high)
    if value < low:
        return low
    if value > high:
        return high
    return value
