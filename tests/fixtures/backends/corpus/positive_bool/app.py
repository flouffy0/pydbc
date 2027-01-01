from pyprove import ensures, pyprove, requires, result


@pyprove
def identity_bool(flag: bool) -> bool:
    requires(lambda: flag)
    ensures(lambda: result() == flag)
    return flag
