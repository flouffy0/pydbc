from pyprove import ensures, pyprove, requires, result


@pyprove
def half(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= 0)
    ensures(lambda: result() <= x)
    return x // 2
