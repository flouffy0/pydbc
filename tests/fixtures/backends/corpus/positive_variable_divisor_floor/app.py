from pyprove import ensures, pyprove, requires, result


@pyprove
def floor_variable(x: int, y: int) -> int:
    requires(lambda: x == -7)
    requires(lambda: y > 0)
    ensures(lambda: result() * y <= x)
    ensures(lambda: x < (result() + 1) * y)
    return x // y
