"""Lazy v2 specification helpers and the @pyprove opt-in decorator."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, NoReturn, overload

if TYPE_CHECKING:
    from collections.abc import Iterable

PYPROVE_TARGET_ATTR = "__pyprove_target__"


class SpecificationUsageError(RuntimeError):
    """Raised when a specification-only helper is evaluated at runtime."""


@dataclass(frozen=True, slots=True)
class PyproveTarget:
    """Parsed options attached to a v2 pyprove verification target."""

    backend: str | None = None
    backends: tuple[str, ...] = ()
    timeout_ms: int | None = None
    preflight: bool | None = None
    options: dict[str, object] = field(default_factory=dict)
    pure: bool = False
    predicate: bool = False
    enabled: bool = True


def _raise_spec_only(name: str) -> NoReturn:
    msg = f"{name}(...) is a pyprove specification helper and cannot execute outside a deferred specification lambda"
    raise SpecificationUsageError(msg)


def _require_callable(name: str, value: object) -> None:
    if not callable(value):
        msg = f"{name}(...) requires a lazy lambda argument"
        raise TypeError(msg)


def _normalize_options(raw: object) -> dict[str, object]:
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        msg = "pyprove options must be a mapping"
        raise TypeError(msg)
    normalized: dict[str, object] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not key:
            msg = "pyprove option keys must be non-empty strings"
            raise TypeError(msg)
        if not (isinstance(value, (dict, list, int, float, bool, str)) or value is None):
            msg = f"pyprove option {key!r} has an unsupported value type"
            raise TypeError(msg)
        normalized[key] = value
    return normalized


def _validate_backend(backend: object) -> str | None:
    if backend is None:
        return None
    if not isinstance(backend, str):
        msg = "pyprove backend must be a string"
        raise TypeError(msg)
    if not backend:
        msg = "pyprove backend must not be empty"
        raise ValueError(msg)
    return backend


def _validate_backends(backends: object) -> tuple[str, ...]:
    if backends is None:
        return ()
    if isinstance(backends, str) or not isinstance(backends, (list, tuple)):
        msg = "pyprove backends must be an ordered list or tuple of backend names"
        raise TypeError(msg)
    if not backends:
        msg = "pyprove backends must not be empty"
        raise ValueError(msg)
    values: list[str] = []
    for item in backends:
        if not isinstance(item, str):
            msg = "pyprove backends entries must be strings"
            raise TypeError(msg)
        if not item:
            msg = "pyprove backends entries must not be empty"
            raise ValueError(msg)
        values.append(item)
    if len(set(values)) != len(values):
        msg = "pyprove backends must not contain duplicates"
        raise ValueError(msg)
    return tuple(values)


def _validate_timeout(timeout_ms: object) -> int | None:
    if timeout_ms is None:
        return None
    if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool):
        msg = "pyprove timeout_ms must be an integer"
        raise TypeError(msg)
    if timeout_ms <= 0:
        msg = "pyprove timeout_ms must be positive"
        raise ValueError(msg)
    return timeout_ms


def _validate_bool(name: str, value: object) -> bool:
    if not isinstance(value, bool):
        msg = f"pyprove {name} must be a boolean"
        raise TypeError(msg)
    return value


def _attach_target[F](func: F, target: PyproveTarget) -> F:
    if not callable(func):
        msg = "pyprove can only decorate a function, method or class"
        raise TypeError(msg)
    setattr(func, PYPROVE_TARGET_ATTR, target)
    return func


@overload
def pyprove[F](
    func: F,
    /,
    *,
    backend: str | None = ...,
    backends: tuple[str, ...] | list[str] | None = ...,
    timeout_ms: int | None = ...,
    preflight: bool | None = ...,
    options: Mapping[str, object] | None = ...,
    pure: bool = ...,
    predicate: bool = ...,
    enabled: bool = ...,
) -> F: ...


@overload
def pyprove[F](
    func: None = None,
    /,
    *,
    backend: str | None = ...,
    backends: tuple[str, ...] | list[str] | None = ...,
    timeout_ms: int | None = ...,
    preflight: bool | None = ...,
    options: Mapping[str, object] | None = ...,
    pure: bool = ...,
    predicate: bool = ...,
    enabled: bool = ...,
) -> Callable[[F], F]: ...


def pyprove[F](  # noqa: PLR0913 - public decorator options
    func: F | None = None,
    /,
    *,
    backend: str | None = None,
    backends: tuple[str, ...] | list[str] | None = None,
    timeout_ms: int | None = None,
    preflight: bool | None = None,
    options: Mapping[str, object] | None = None,
    pure: bool = False,
    predicate: bool = False,
    enabled: bool = True,
) -> F | Callable[[F], F]:
    """Opt a function, method or class into v2 verification without evaluation."""
    backend_value = _validate_backend(backend)
    backends_value = _validate_backends(backends)
    if backend_value is not None and backends_value:
        msg = "pyprove accepts either backend or backends, not both"
        raise ValueError(msg)
    target = PyproveTarget(
        backend=backend_value,
        backends=backends_value,
        timeout_ms=_validate_timeout(timeout_ms),
        preflight=None if preflight is None else _validate_bool("preflight", preflight),
        options=_normalize_options(options),
        pure=_validate_bool("pure", pure),
        predicate=_validate_bool("predicate", predicate),
        enabled=_validate_bool("enabled", enabled),
    )
    if func is not None:
        return _attach_target(func, target)

    def decorate(inner: F) -> F:
        """Attach validated options to the decorated target."""
        return _attach_target(inner, target)

    return decorate


def get_pyprove_target(obj: object) -> PyproveTarget | None:
    """Return v2 target options attached to obj, if any."""
    value = getattr(obj, PYPROVE_TARGET_ATTR, None)
    return value if isinstance(value, PyproveTarget) else None


def requires(predicate: Callable[[], object], /) -> None:
    """Accept a deferred v2 precondition lambda without evaluating it."""
    _require_callable("requires", predicate)


def ensures(predicate: Callable[[], object], /) -> None:
    """Accept a deferred v2 postcondition lambda without evaluating it."""
    _require_callable("ensures", predicate)


def invariant(predicate: Callable[..., object], /) -> None:
    """Accept a deferred loop or class invariant lambda without evaluating it."""
    _require_callable("invariant", predicate)


def variant(measure: Callable[[], object], /) -> None:
    """Accept a deferred termination measure lambda without evaluating it."""
    _require_callable("variant", measure)


@overload
def forall[T](domain: type[T], predicate: Callable[[T], object], /) -> bool: ...


@overload
def forall[T](domain: Iterable[T], predicate: Callable[[T], object], /) -> bool: ...


def forall(_domain: object, _predicate: Callable[..., object], /) -> bool:
    """Declare a universal quantifier inside a deferred specification lambda."""
    _raise_spec_only("forall")
    return False


@overload
def exists[T](domain: type[T], predicate: Callable[[T], object], /) -> bool: ...


@overload
def exists[T](domain: Iterable[T], predicate: Callable[[T], object], /) -> bool: ...


def exists(_domain: object, _predicate: Callable[..., object], /) -> bool:
    """Declare an existential quantifier inside a deferred specification lambda."""
    _raise_spec_only("exists")
    return False


def implies(
    _left: bool,  # noqa: FBT001 - signature mirrors the expression grammar
    _right: bool,  # noqa: FBT001 - signature mirrors the expression grammar
    /,
) -> bool:
    """Declare logical implication inside a deferred specification lambda."""
    _raise_spec_only("implies")
    return False


def iff(
    _left: bool,  # noqa: FBT001 - signature mirrors the expression grammar
    _right: bool,  # noqa: FBT001 - signature mirrors the expression grammar
    /,
) -> bool:
    """Declare logical equivalence inside a deferred specification lambda."""
    _raise_spec_only("iff")
    return False


def let[R](_value: object, _ty: object, _body: Callable[[object], R], /) -> R:
    """Declare a typed let-binding inside a deferred specification lambda."""
    _raise_spec_only("let")
    raise AssertionError


def old[T](_value: T, /) -> T:
    """Refer to the entry-state value inside a deferred ensures lambda."""
    _raise_spec_only("old")
    raise AssertionError


def typed[T](_value: T, _ty: object, /) -> T:
    """Ascribe an optional type to a literal or expression in a specification."""
    _raise_spec_only("typed")
    raise AssertionError


@overload
def result() -> Any: ...  # noqa: ANN401 - untyped placeholder in specifications


@overload
def result[T](type_: type[T], /) -> T: ...


def result(_ty: object | None = None, /) -> Any:
    """Refer to the return value inside a deferred ensures lambda."""
    _raise_spec_only("result")
    raise AssertionError


__all__ = [
    "PYPROVE_TARGET_ATTR",
    "PyproveTarget",
    "SpecificationUsageError",
    "ensures",
    "exists",
    "forall",
    "get_pyprove_target",
    "iff",
    "implies",
    "invariant",
    "let",
    "old",
    "pyprove",
    "requires",
    "result",
    "typed",
    "variant",
]
