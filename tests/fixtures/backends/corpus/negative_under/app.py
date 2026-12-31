from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= 2 * x")
def under(x: int) -> int:
    return x
