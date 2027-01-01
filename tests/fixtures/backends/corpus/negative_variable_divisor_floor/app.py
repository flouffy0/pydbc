from pyprove import ensures, pyprove, requires, result


@pyprove
def floor_variable_bad(x: int, y: int) -> int:
    requires(lambda: x == -7)
    requires(lambda: y > 0)
    ensures(lambda: result() == -3)
    return x // y
