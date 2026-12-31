from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= 0")
@ensures("result <= x")
def half(x: int) -> int:
    return x // 2
