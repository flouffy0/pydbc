from pyprove import ensures, pyprove, requires, result


@pyprove
def clamp_three_bad(x: int, y: int) -> int:
    requires(lambda: x >= 0)
    requires(lambda: y >= 0)
    ensures(lambda: result() > 0)
    return min(x, y, 0)
