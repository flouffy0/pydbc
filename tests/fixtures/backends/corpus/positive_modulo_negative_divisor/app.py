from pyprove import ensures, requires


@requires("x == 7")
@ensures("result == -1")
def mod_negative_divisor(x: int) -> int:
    return x % -2
