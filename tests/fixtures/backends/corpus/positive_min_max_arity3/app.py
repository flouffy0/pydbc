from pyprove import ensures, pyprove, requires, result


@pyprove
def clamp_three(x: int, y: int) -> int:
    requires(lambda: x >= 0)
    requires(lambda: y >= 0)
    ensures(lambda: result() >= 0)
    ensures(lambda: result() <= x)
    ensures(lambda: result() <= y)
    ensures(lambda: result() <= 1)
    return min(x, y, 1)
