from pyprove import ensures, pyprove, requires, result


@pyprove
def branch(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    if x > 0:
        return 2 * x
    return x
