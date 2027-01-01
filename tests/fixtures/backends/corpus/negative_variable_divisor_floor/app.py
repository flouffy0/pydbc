from pyprove import ensures, requires


@requires("x == -7")
@requires("y > 0")
@ensures("result == -3")
def floor_variable_bad(x: int, y: int) -> int:
    return x // y
