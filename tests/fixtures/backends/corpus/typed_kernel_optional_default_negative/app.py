from pyprove import ensures, pyprove, requires, result


@pyprove
def unwrap_or_zero_bad(value: int | None) -> int:
    requires(lambda: value is None or value >= 0)
    ensures(lambda: result() > 0)
    if value is None:
        return 0
    return value
