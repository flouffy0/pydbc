from pyprove import ensures, forall, implies, old, pyprove, requires, result, typed


@pyprove
def increment(x: int) -> int:
    requires(lambda: x >= 0)
    requires(lambda: x <= 100)
    requires(lambda: forall(range(x), lambda i: implies(i >= 0, typed(i + 1, int) > 0)))
    ensures(lambda: result() > old(x))
    ensures(lambda: result() == old(x) + typed(1, int))
    return x + 1
