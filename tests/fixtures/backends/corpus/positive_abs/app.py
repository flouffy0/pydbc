from pyprove import ensures, pyprove, requires, result


@pyprove
def absolute(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    return abs(x)
