from pyprove import ensures, old, pyprove, requires, result


@pyprove
def increment(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() > old(x))
    return x + 1
