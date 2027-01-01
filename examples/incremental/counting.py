from pyprove import ensures, invariant, let, pyprove, requires, result, typed


@pyprove
def sum_first(n: int) -> int:
    requires(lambda: n >= 0)
    ensures(lambda: result() >= typed(0, int))
    ensures(lambda: let(0, int, lambda zero: result() >= zero))
    total = 0
    for _ in range(n):
        invariant(lambda: total >= 0)
        total += 1
    return total
