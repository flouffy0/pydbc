from pyprove import ensures, pyprove, requires, result


@pyprove
def clamp_bounds(value: int, low: int, high: int) -> int:
    requires(lambda: low <= high)
    ensures(lambda: result() >= low)
    ensures(lambda: result() <= high)
    return min(max(value, low), high)
