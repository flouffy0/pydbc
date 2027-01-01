from pyprove import ensures, pyprove, requires, result


@pyprove
def under(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= 2 * x)
    return x
