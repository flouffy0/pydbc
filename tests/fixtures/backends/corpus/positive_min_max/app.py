from pyprove import ensures, pyprove, requires, result


@pyprove
def clamp(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= 0)
    ensures(lambda: result() <= 10)
    return min(max(x, 0), 10)
