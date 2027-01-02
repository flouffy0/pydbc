from pyprove import ensures, invariant, pyprove, requires, result


@pyprove
def accumulate_bad(n: int) -> int:
    requires(lambda: n >= 0)
    ensures(lambda: result() >= 0)
    total = 0
    for i in range(n):
        invariant(lambda: total >= 0)  # noqa: B023
        total -= i
    return total
