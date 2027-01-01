from pyprove import ensures, pyprove, requires, result


@pyprove
def half_negative_divisor(x: int) -> int:
    requires(lambda: x == 7)
    ensures(lambda: result() == -4)
    return x // -2
