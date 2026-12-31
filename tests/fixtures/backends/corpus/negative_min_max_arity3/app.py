from pyprove import ensures, requires


@requires("x >= 0")
@requires("y >= 0")
@ensures("result > 0")
def clamp_three_bad(x: int, y: int) -> int:
    return min(x, y, 0)
