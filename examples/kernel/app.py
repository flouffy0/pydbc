from pyprove import ensures, pyprove, requires, result


@pyprove
def double(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    return 2 * x
