from pyprove import ensures, requires


@requires("x == 7")
@ensures("result == -4")
def half_negative_divisor(x: int) -> int:
    return x // -2
