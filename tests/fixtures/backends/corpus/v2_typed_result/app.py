from pyprove import ensures, pyprove, requires, result, typed


@pyprove
def typed_identity(x: int) -> int:
    requires(lambda: typed(x, int) >= -1000)
    ensures(lambda: result() == typed(x, int))
    return x
