from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= 0")
@ensures("result <= 10")
def clamp(x: int) -> int:
    return min(max(x, 0), 10)
