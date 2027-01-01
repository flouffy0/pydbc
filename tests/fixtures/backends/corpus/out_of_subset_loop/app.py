from pyprove import invariant, pyprove, requires, variant


@pyprove
def count_up(n: int) -> int:
    requires(lambda: n >= 0)
    total = 0
    i = 0
    while i < n:
        invariant(lambda: 0 <= i <= n)  # noqa: B023
        variant(lambda: n - i)  # noqa: B023
        assert total >= 0
        total += 1
        i += 1
    return total
