from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result > old(x)")
def increment(x: int) -> int:
    return x + 1
