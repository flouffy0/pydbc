from pyprove import ensures, requires


@requires("x >= 0")
@requires("x <= 100")
@ensures("result >= x")
@ensures("result <= 2 * x")
def bounded_double(x: int) -> int:
    return 2 * x
