from pyprove import ensures, pyprove, requires, result


@pyprove
def mod_variable(x: int, y: int) -> int:
    requires(lambda: x == -7)
    requires(lambda: y >= 1)
    ensures(lambda: result() >= 0)
    ensures(lambda: result() < y)
    return x % y
