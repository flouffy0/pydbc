from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result > x")
def bad(x: int) -> int:
    return x
