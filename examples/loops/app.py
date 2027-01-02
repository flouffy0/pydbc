"""Bounded finite for-loop accumulation example for the Nagini loops profile."""

from pyprove import ensures, invariant, pyprove, requires, result


@pyprove
def sum_bounded(n: int) -> int:
    """Accumulate n bounded steps for non-negative n."""
    requires(lambda: n >= 0)
    ensures(lambda: result() >= 0)
    total = 0
    for _ in range(n):
        invariant(lambda: total >= 0)  # noqa: B023
        total += 1
    return total
