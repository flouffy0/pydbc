"""v2 recursive variant fixture (gated by backend capability)."""

from pyprove import ensures, pyprove, requires, result, variant


@pyprove
def factorial(n: int) -> int:
    requires(lambda: n >= 0)
    ensures(lambda: result() >= 1)
    variant(lambda: n)
    if n <= 1:
        return 1
    return n * factorial(n - 1)
