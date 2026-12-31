from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= 0")
@ensures("result < 2")
def mod_two(x: int) -> int:
    return x % 2
