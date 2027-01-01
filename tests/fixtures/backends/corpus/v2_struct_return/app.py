from dataclasses import dataclass

from pyprove import ensures, pyprove, requires, result


@dataclass(frozen=True)
class Summary:
    total: int
    count: int


@pyprove
def make_summary(x: int) -> Summary:
    requires(lambda: x >= 0)
    ensures(lambda: result(Summary).total == x)
    ensures(lambda: result(Summary).count == 1)
    return Summary(x, 1)
