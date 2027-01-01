from pyprove import ensures, pyprove, requires, result


@pyprove
def mod_variable_bad(x: int, y: int) -> int:
    requires(lambda: x == -7)
    requires(lambda: y >= 1)
    ensures(lambda: result() == y)
    return x % y
