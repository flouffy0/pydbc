from pyprove import ensures, requires


@requires("x == 7")
@ensures("result == -3")
def half_negative_divisor_bad(x: int) -> int:
    return x // -2
