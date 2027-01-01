from pyprove import ensures, pyprove, requires, result


@pyprove
def half_negative_divisor_bad(x: int) -> int:
    requires(lambda: x == 7)
    ensures(lambda: result() == -3)
    return x // -2
