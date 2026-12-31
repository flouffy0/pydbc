from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= x")
def absolute(x: int) -> int:
    return abs(x)
