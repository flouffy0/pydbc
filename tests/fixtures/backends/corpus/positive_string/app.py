from pyprove import ensures, pyprove, requires, result


@pyprove
def append_b(x: str) -> str:
    requires(lambda: x == "a")
    ensures(lambda: result() == "ab")
    return x + "b"
