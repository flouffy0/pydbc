from pyprove import ensures, requires


@requires("x == -7")
@requires("y > 0")
@ensures("result * y <= x")
@ensures("x < (result + 1) * y")
def floor_variable(x: int, y: int) -> int:
    return x // y
