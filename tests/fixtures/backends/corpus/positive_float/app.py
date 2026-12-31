from pyprove import ensures, requires


@requires("x >= 0.0")
@ensures("result >= x")
def double_float(x: float) -> float:
    return x + x
