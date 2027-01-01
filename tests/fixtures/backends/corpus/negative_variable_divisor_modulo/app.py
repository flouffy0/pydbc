from pyprove import ensures, requires


@requires("x == -7")
@requires("y >= 1")
@ensures("result == y")
def mod_variable_bad(x: int, y: int) -> int:
    return x % y
