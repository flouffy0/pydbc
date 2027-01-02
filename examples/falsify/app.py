"""Broad list/string falsification example for pyprove v2 and CrossHair."""

from pyprove import ensures, pyprove, requires, result


@pyprove
def pick_char(labels: list[str], index: int) -> str:
    """Return the first character of labels[index] for an in-range label."""
    requires(lambda: 0 <= index < len(labels))
    requires(lambda: len(labels[index]) >= 1)
    ensures(lambda: result() == labels[index][0])
    return labels[index][:1]
