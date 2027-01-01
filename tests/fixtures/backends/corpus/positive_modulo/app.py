from pyprove import ensures, pyprove, requires, result


@pyprove
def mod_two(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= 0)
    ensures(lambda: result() < 2)
    return x % 2
