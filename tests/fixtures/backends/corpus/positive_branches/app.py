from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= x")
def branch(x: int) -> int:
    if x > 0:
        return 2 * x
    return x
