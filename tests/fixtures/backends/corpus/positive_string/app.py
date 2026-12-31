from pyprove import ensures, requires


@requires('x == "a"')
@ensures('result == "ab"')
def append_b(x: str) -> str:
    return x + "b"
