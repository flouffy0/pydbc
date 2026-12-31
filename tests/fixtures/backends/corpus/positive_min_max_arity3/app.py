from pyprove import ensures, requires


@requires("x >= 0")
@requires("y >= 0")
@ensures("result >= 0")
@ensures("result <= x")
@ensures("result <= y")
@ensures("result <= 1")
def clamp_three(x: int, y: int) -> int:
    return min(x, y, 1)
