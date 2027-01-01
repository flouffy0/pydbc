"""Struct-return and loop specification example for pyprove v2."""

from dataclasses import dataclass

from pyprove import ensures, forall, implies, invariant, pyprove, requires, result, typed, variant


@dataclass(frozen=True)
class Summary:
    """Aggregate returned by the example function."""

    total: int
    count: int


@pyprove(backend="mock", timeout_ms=120_000)
def summarize(values: list[int], n: int) -> Summary:
    """Sum the first n non-negative values and return a typed Summary."""
    requires(lambda: n >= 0 and n <= len(values))
    requires(lambda: forall(int, lambda i: implies(i >= 0, implies(i < n, values[i] >= 0))))
    ensures(lambda: result(Summary).count == n)
    ensures(lambda: result(Summary).total >= typed(0, int))
    total = 0
    i = 0
    while i < n:
        invariant(lambda: 0 <= i <= n)  # noqa: B023
        invariant(lambda: total >= 0)  # noqa: B023
        variant(lambda: n - i)  # noqa: B023
        total += values[i]
        i += 1
    return Summary(total, i)
