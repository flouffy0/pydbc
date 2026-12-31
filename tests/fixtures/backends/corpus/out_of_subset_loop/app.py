from pyprove import ensures, requires


@requires("n >= 0")
@ensures("result >= n")
def count_up(n: int) -> int:
    total = 0
    for _ in range(n):
        total += 1
    return total
