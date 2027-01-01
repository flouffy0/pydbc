from pyprove import ensures, invariant, old, pyprove, requires, result


@pyprove
class Counter:
    value: int
    invariant(lambda self: self.value >= 0)

    def add(self, delta: int) -> int:
        requires(lambda: delta >= 0)
        ensures(lambda: result() == old(self.value) + delta)
        self.value += delta
        return self.value
