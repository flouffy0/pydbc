"""Tests for the v2 specification helpers and @pyprove decorator."""

from __future__ import annotations

from typing import Any, cast

import pytest

from pyprove import (
    PYPROVE_TARGET_ATTR,
    SpecificationUsageError,
    ensures,
    exists,
    forall,
    get_pyprove_target,
    iff,
    implies,
    invariant,
    let,
    old,
    pyprove,
    requires,
    result,
    spec,
    typed,
    variant,
)


def test_pyprove_bare_decorator_attaches_target_metadata() -> None:
    @pyprove
    def target(x: int) -> int:
        return x

    options = get_pyprove_target(target)
    assert options is not None
    assert options.backend is None
    assert options.enabled is True
    assert getattr(target, PYPROVE_TARGET_ATTR) is options


def test_pyprove_parameterized_decorator_validates_and_attaches_options() -> None:
    @pyprove(
        backend="nagini",
        timeout_ms=120_000,
        preflight=False,
        options={"unwind": 2},
        pure=True,
        predicate=False,
        enabled=True,
    )
    def target(x: int) -> int:
        return x

    options = get_pyprove_target(target)
    assert options is not None
    assert options.backend == "nagini"
    assert options.timeout_ms == 120_000
    assert options.preflight is False
    assert options.options == {"unwind": 2}
    assert options.pure is True
    assert options.predicate is False


def test_pyprove_decorates_classes_without_changing_identity() -> None:
    @pyprove(backend="touchstone")
    class Model:
        pass

    options = get_pyprove_target(Model)
    assert options is not None
    assert options.backend == "touchstone"


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"backend": ""}, ValueError),
        ({"backend": 1}, TypeError),
        ({"timeout_ms": 0}, ValueError),
        ({"timeout_ms": True}, TypeError),
        ({"preflight": "yes"}, TypeError),
        ({"options": []}, TypeError),
        ({"options": {1: "x"}}, TypeError),
        ({"options": {"x": object()}}, TypeError),
        ({"pure": 1}, TypeError),
        ({"predicate": 1}, TypeError),
        ({"enabled": 1}, TypeError),
    ],
)
def test_pyprove_rejects_invalid_options(kwargs: dict[str, object], error: type[Exception]) -> None:
    with pytest.raises(error):
        pyprove(**cast("Any", kwargs))


def test_pyprove_rejects_non_callable_target() -> None:
    with pytest.raises(TypeError, match="function, method or class"):
        pyprove(cast("Any", 123))


def test_specification_wrappers_defer_all_lambdas() -> None:
    calls: list[str] = []

    @pyprove()
    def sample(x: int) -> int:
        requires(lambda: calls.append("requires") or True)
        ensures(lambda: calls.append("ensures") or True)
        invariant(lambda: calls.append("invariant") or True)
        variant(lambda: calls.append("variant") or 1)
        return x

    assert sample(4) == 4
    assert calls == []


def test_specification_wrappers_reject_strings() -> None:
    with pytest.raises(TypeError):
        spec.requires(cast("Any", "x >= 0"))
    with pytest.raises(TypeError):
        spec.ensures(cast("Any", "x >= 0"))
    with pytest.raises(TypeError):
        invariant(cast("Any", "x >= 0"))
    with pytest.raises(TypeError):
        variant(cast("Any", "x - i"))


@pytest.mark.parametrize(
    "call",
    [
        lambda: forall(range(3), lambda i: i >= 0),
        lambda: exists(range(3), lambda i: i >= 0),
        lambda: implies(True, False),  # noqa: FBT003 - exercising positional spec syntax
        lambda: iff(True, True),  # noqa: FBT003 - exercising positional spec syntax
        lambda: let(0, int, lambda x: x),
        lambda: old(1),
        lambda: typed(0, int),
        result,
    ],
)
def test_expression_helpers_fail_closed_if_evaluated_runtime(call: object) -> None:
    action = cast("Any", call)
    with pytest.raises(SpecificationUsageError):
        action()


def test_pyprove_backends_list_is_validated_and_attached() -> None:
    @pyprove(backends=("nagini", "touchstone"))
    def target(x: int) -> int:
        return x

    options = get_pyprove_target(target)
    assert options is not None
    assert options.backend is None
    assert options.backends == ("nagini", "touchstone")


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"backends": "nagini"}, TypeError),
        ({"backends": ()}, ValueError),
        ({"backends": []}, ValueError),
        ({"backends": ("",)}, ValueError),
        ({"backends": ("nagini", "nagini")}, ValueError),
        ({"backends": (1,)}, TypeError),
        ({"backend": "nagini", "backends": ("touchstone",)}, ValueError),
    ],
)
def test_pyprove_backends_validation_fail_closed(kwargs: dict[str, object], error: type[Exception]) -> None:
    with pytest.raises(error):
        pyprove(**cast("Any", kwargs))
