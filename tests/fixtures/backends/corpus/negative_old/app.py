from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result > old(x)")
def unchanged(x: int) -> int:
    return x
