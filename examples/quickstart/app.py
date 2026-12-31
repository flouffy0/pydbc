from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= x")
def double(x: int) -> int:
    return 2 * x
