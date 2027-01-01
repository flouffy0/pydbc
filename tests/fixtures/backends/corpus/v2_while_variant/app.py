"""v2 while-loop variant fixture (gated by backend capability)."""

from pyprove import ensures, invariant, pyprove, requires, result, variant


@pyprove
def count_while(n: int) -> int:
    requires(lambda: n >= 0)
    ensures(lambda: result() == n)
    total = 0
    i = 0
    while i < n:
        invariant(lambda: 0 <= i <= n)  # noqa: B023
        variant(lambda: n - i)  # noqa: B023
        total += 1
        i += 1
    return total
