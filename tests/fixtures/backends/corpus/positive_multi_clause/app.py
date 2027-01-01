from pyprove import ensures, pyprove, requires, result


@pyprove
def bounded_double(x: int) -> int:
    requires(lambda: x >= 0)
    requires(lambda: x <= 100)
    ensures(lambda: result() >= x)
    ensures(lambda: result() <= 2 * x)
    return 2 * x
