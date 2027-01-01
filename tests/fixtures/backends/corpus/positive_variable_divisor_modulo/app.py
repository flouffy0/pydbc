from pyprove import ensures, requires


@requires("x == -7")
@requires("y >= 1")
@ensures("result >= 0")
@ensures("result < y")
def mod_variable(x: int, y: int) -> int:
    return x % y
