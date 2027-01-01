from pyprove import ensures, pyprove, requires, result


@pyprove
def bad_v2(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() > x)
    return x
