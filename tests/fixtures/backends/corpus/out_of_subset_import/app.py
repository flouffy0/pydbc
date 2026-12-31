from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= 0")
def floor_root(x: int) -> int:
    import math

    return math.isqrt(x)
