from pyprove import ensures, pyprove, requires, result


@pyprove
def mod_negative_divisor_bad(x: int) -> int:
    requires(lambda: x == 7)
    ensures(lambda: result() == 1)
    return x % -2
