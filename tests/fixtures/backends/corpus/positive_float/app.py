from pyprove import ensures, pyprove, requires, result


@pyprove
def double_float(x: float) -> float:
    requires(lambda: x >= 0.0)
    ensures(lambda: result() >= x)
    return x + x
