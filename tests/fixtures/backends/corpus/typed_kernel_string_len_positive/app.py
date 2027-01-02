from pyprove import ensures, pyprove, result


@pyprove
def longer(a: str, b: str) -> bool:
    ensures(lambda: result() == (len(a) > len(b)))
    return len(a) > len(b)
