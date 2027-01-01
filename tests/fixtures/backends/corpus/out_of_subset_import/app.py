from pyprove import ensures, pyprove, requires, result


@pyprove
def floor_root(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= 0)
    import math

    return math.isqrt(x)
