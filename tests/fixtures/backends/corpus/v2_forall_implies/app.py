from pyprove import ensures, forall, implies, pyprove, requires, result, typed


@pyprove
def forall_ok(n: int) -> int:
    requires(lambda: n >= 0)
    requires(lambda: forall(range(n), lambda i: implies(i >= 0, typed(i + 1, int) > 0)))
    ensures(lambda: result() == n)
    return n
