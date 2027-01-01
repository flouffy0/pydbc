"""Tests for AST-only v2 contract and manifest extraction."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from pyprove.extract import extract_project
from pyprove.manifest import build_manifest

if TYPE_CHECKING:
    from pathlib import Path


def test_extraction_never_executes_user_code(tmp_path: Path) -> None:
    sentinel = tmp_path / "sentinel.txt"
    (tmp_path / "app.py").write_text(
        "from pathlib import Path\n"
        f"Path({str(sentinel)!r}).write_text('executed')\n"
        "from pyprove import pyprove, requires\n"
        "@pyprove\n"
        "def double(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    return 2 * x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert not sentinel.exists()
    assert [record.item_path for record in result.functions] == ["app.double"]
    assert result.functions[0].supported is True
    assert result.functions[0].contracts[0].kind == "requires"


def test_extraction_supports_qualified_pyprove_and_clause_names(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "import pyprove\n"
        "from pyprove import result\n"
        "@pyprove.pyprove\n"
        "def positive(x: int) -> int:\n"
        "    pyprove.requires(lambda: x > 0)\n"
        "    pyprove.ensures(lambda: result() >= 0)\n"
        "    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False
    assert [contract.kind for contract in result.functions[0].contracts] == ["requires", "ensures"]
    assert result.functions[0].supported is True


def test_clean_break_rejects_legacy_string_decorators(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import ensures, requires\n\n"
        "@requires('x >= 0')\n"
        "@ensures('result >= 0')\n"
        "def double(x: int) -> int:\n"
        "    return 2 * x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is True
    assert all(diagnostic.code == "PYPROVE-MIGRATION-V1" for diagnostic in result.diagnostics)
    assert len(result.diagnostics) == 2
    assert result.functions[0].supported is False


def test_string_argument_inside_body_clause_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import pyprove, requires\n"
        "@pyprove\n"
        "def bad(x: int) -> int:\n"
        "    requires('x >= 0')\n"
        "    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is True
    assert any(diagnostic.code == "PYPROVE-CONTRACT-LAMBDA" for diagnostic in result.diagnostics)


def test_v2_expressions_types_quantifiers_and_loop_clauses(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from dataclasses import dataclass\n"
        "from pyprove import ensures, forall, implies, invariant, let, old, pyprove, requires, result, typed, variant\n"
        "\n"
        "@dataclass(frozen=True)\n"
        "class Summary:\n"
        "    total: int\n"
        "    count: int\n"
        "\n"
        "@pyprove\n"
        "def summarize(values: list[int], n: int) -> Summary:\n"
        "    requires(lambda: n >= 0 and n <= len(values))\n"
        "    requires(lambda: forall(int, lambda i: implies(0 <= i and i < n, values[i] >= 0)))\n"
        "    ensures(lambda: result(Summary).count == n)\n"
        "    ensures(lambda: result().total >= typed(0, int))\n"
        "    ensures(lambda: let(n, int, lambda count: result(Summary).count == count))\n"
        "    total = 0\n"
        "    i = 0\n"
        "    while i < n:\n"
        "        invariant(lambda: 0 <= i <= n)\n"
        "        invariant(lambda: forall(range(i), lambda j: values[j] >= 0))\n"
        "        variant(lambda: n - i)\n"
        "        total += values[i]\n"
        "        i += 1\n"
        "    return Summary(total, i)\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
    record = result.functions[0]
    assert record.supported is True
    kinds = [(contract.kind, contract.loop) for contract in record.contracts]
    assert kinds == [
        ("requires", None),
        ("requires", None),
        ("ensures", None),
        ("ensures", None),
        ("ensures", None),
        ("invariant", 0),
        ("invariant", 0),
        ("variant", 0),
    ]
    assert "type_domain_quantifiers" in record.features
    assert "typed_literals" in record.features
    assert "structs" in record.features
    assert record.contracts[2].canonical == "result(Summary).count == n"
    assert result.classes[0].item_path == "app.Summary"
    assert [field.to_dict() for field in result.classes[0].fields] == [
        {"name": "total", "ty": "int"},
        {"name": "count", "ty": "int"},
    ]


def test_loop_without_invariant_or_variant_fails_closed(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import pyprove, requires\n"
        "@pyprove\n"
        "def loop(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    while x > 0:\n"
        "        x -= 1\n"
        "    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    codes = {diagnostic.code for diagnostic in result.diagnostics}
    assert "PYPROVE-CONTRACT-MISSING-INVARIANT" in codes
    assert "PYPROVE-CONTRACT-MISSING-VARIANT" in codes
    assert result.functions[0].supported is False


def test_finite_for_range_requires_invariant_but_not_variant(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import invariant, pyprove, requires\n"
        "@pyprove\n"
        "def count(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    total = 0\n"
        "    for i in range(x):\n"
        "        invariant(lambda: 0 <= i <= x)\n"
        "        total += 1\n"
        "    return total\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False
    assert result.functions[0].supported is True


def test_recursive_function_needs_prologue_variant(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import ensures, pyprove, requires, result\n"
        "@pyprove\n"
        "def fact(n: int) -> int:\n"
        "    requires(lambda: n >= 0)\n"
        "    ensures(lambda: result() >= 1)\n"
        "    if n <= 1:\n"
        "        return 1\n"
        "    return n * fact(n - 1)\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is True
    assert any(diagnostic.code == "PYPROVE-CONTRACT-MISSING-VARIANT" for diagnostic in result.diagnostics)


def test_clause_placement_and_shadowing_fail_closed(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import forall, pyprove, requires\n"
        "@pyprove\n"
        "def bad(x: int) -> int:\n"
        "    x += 1\n"
        "    requires(lambda: x >= 0)\n"
        "    return x\n"
        "\n"
        "@pyprove\n"
        "def shadow(x: int, i: int) -> int:\n"
        "    requires(lambda: forall(range(2), lambda i: i >= 0))\n"
        "    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    codes = {diagnostic.code for diagnostic in result.diagnostics}
    assert "PYPROVE-CONTRACT-PLACEMENT" in codes
    assert "PYPROVE-CONTRACT-SHADOW" in codes


def test_unknown_name_type_and_field_fail_closed(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import ensures, pyprove, requires, result, typed\n"
        "@pyprove\n"
        "def bad(x: int) -> int:\n"
        "    requires(lambda: missing > 0)\n"
        "    ensures(lambda: typed(result(), Missing) != None)\n"
        "    ensures(lambda: result().field > 0)\n"
        "    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    codes = {diagnostic.code for diagnostic in result.diagnostics}
    assert "PYPROVE-CONTRACT-UNKNOWN-NAME" in codes
    assert "PYPROVE-CONTRACT-UNKNOWN-TYPE" in codes
    assert "PYPROVE-CONTRACT-ATTRIBUTE" in codes


def test_class_target_extracts_invariant_public_methods_and_struct_fields(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import ensures, invariant, old, pyprove, requires, result\n"
        "@pyprove\n"
        "class Counter:\n"
        "    value: int\n"
        "    invariant(lambda self: self.value >= 0)\n"
        "    def __init__(self, value: int) -> None:\n"
        "        requires(lambda: value >= 0)\n"
        "        self.value = value\n"
        "    def add(self, delta: int) -> int:\n"
        "        requires(lambda: delta >= 0)\n"
        "        ensures(lambda: result() == old(self.value) + delta)\n"
        "        self.value += delta\n"
        "        return self.value\n"
        "    def _hidden(self) -> int:\n"
        "        return self.value\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
    paths = [record.item_path for record in result.functions]
    assert paths == ["app.Counter.__init__", "app.Counter.add"]
    add = result.functions[1]
    assert add.item_kind == "method"
    assert add.method_kind == "instance"
    assert add.contracts[0].kind == "class_invariant"
    assert "methods" in add.features
    assert result.classes[0].methods == ("Counter.__init__", "Counter.add")


def test_pure_and_predicate_declarations_are_recorded_and_callable_in_contracts(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import ensures, forall, implies, pyprove, requires, result\n"
        "@pyprove(predicate=True)\n"
        "def positive(x: int) -> bool:\n"
        "    return x > 0\n"
        "\n"
        "@pyprove\n"
        "def all_positive(xs: list[int], n: int) -> int:\n"
        "    requires(lambda: forall(range(n), lambda i: implies(True, positive(xs[i]))))\n"
        "    ensures(lambda: result() == n)\n"
        "    return n\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
    by_name = {record.item_path: record for record in result.functions}
    assert by_name["app.positive"].target is not None
    assert by_name["app.positive"].target.predicate is True
    assert by_name["app.all_positive"].supported is True
    assert "pure_calls" in by_name["app.all_positive"].features


def test_module_and_closure_digest_are_stable_and_sensitive(tmp_path: Path) -> None:
    source = (
        "from pyprove import pyprove, requires\n"
        "CONST = 2\n"
        "@pyprove\n"
        "def double(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    return CONST * x\n"
    )
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    first = extract_project(tmp_path)
    second = extract_project(tmp_path)
    assert first.closure_digest == second.closure_digest
    assert first.declarations_digest == second.declarations_digest
    (tmp_path / "app.py").write_text(source.replace("CONST = 2", "CONST = 3"), encoding="utf-8")
    third = extract_project(tmp_path)
    assert third.closure_digest != first.closure_digest
    assert third.declarations_digest != first.declarations_digest


def test_manifest_v2_is_deterministic_and_records_versions(tmp_path: Path, simple_source: str) -> None:
    (tmp_path / "app.py").write_text(simple_source, encoding="utf-8")
    manifest = build_manifest(extract_project(tmp_path))
    assert manifest.to_json() == manifest.to_json()
    data = manifest.to_dict()
    assert data["schema"] == "pyprove.manifest.v2"
    assert data["canonical_version"] == "pyprove.canonical.v2"
    assert data["contract_version"] == "pyprove.contract.v2"
    assert data["classes"] == []
    assert data["functions"][0]["id"] == "app.double"
    assert data["functions"][0]["contracts"][0]["contract_id"] == "app.double:requires:0"
    assert data["functions"][0]["target"]["backend"] is None


def test_class_options_are_merged_and_methods_can_opt_out(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import ensures, invariant, pyprove, requires, result\n"
        "\n"
        "@pyprove(backend='nagini', timeout_ms=100, preflight=False, options={'unwind': 2})\n"
        "class Service:\n"
        "    value: int\n"
        "    invariant(lambda self: self.value >= 0)\n"
        "    def run(self, delta: int) -> int:\n"
        "        requires(lambda: delta >= 0)\n"
        "        ensures(lambda: result() >= 0)\n"
        "        self.value += delta\n"
        "        return self.value\n"
        "    @pyprove(timeout_ms=200, options={'depth': 3})\n"
        "    def tuned(self) -> int:\n"
        "        ensures(lambda: result() >= 0)\n"
        "        return self.value\n"
        "    @pyprove(enabled=False)\n"
        "    def skipped(self) -> int:\n"
        "        ensures(lambda: result() >= 0)\n"
        "        return self.value\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
    by_name = {record.qualname: record for record in result.functions}
    assert set(by_name) == {"Service.run", "Service.tuned"}
    run = by_name["Service.run"]
    assert run.target is not None
    assert run.target.backend == "nagini"
    assert run.target.timeout_ms == 100
    assert run.target.preflight is False
    assert run.target.options_dict() == {"unwind": 2}
    tuned = by_name["Service.tuned"]
    assert tuned.target is not None
    assert tuned.target.backend == "nagini"
    assert tuned.target.timeout_ms == 200
    assert tuned.target.preflight is False
    assert tuned.target.options_dict() == {"unwind": 2, "depth": 3}


def test_class_inheritance_and_nested_classes_fail_closed(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import invariant, pyprove, requires\n"
        "\n"
        "class Base:\n"
        "    pass\n"
        "\n"
        "@pyprove\n"
        "class Child(Base):\n"
        "    value: int\n"
        "    invariant(lambda self: self.value >= 0)\n"
        "    class Nested:\n"
        "        pass\n"
        "    def touch(self) -> int:\n"
        "        requires(lambda: self.value >= 0)\n"
        "        return self.value\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    codes = {diagnostic.code for diagnostic in result.diagnostics}
    assert "PYPROVE-EXTRACT-INHERITANCE" in codes
    assert "PYPROVE-EXTRACT-NESTED-CLASS" in codes


def test_static_method_needs_explicit_pyprove_and_skips_class_invariant(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import invariant, pyprove, requires\n"
        "\n"
        "@pyprove\n"
        "class Service:\n"
        "    value: int\n"
        "    invariant(lambda self: self.value >= 0)\n"
        "    @staticmethod\n"
        "    def implicit_static(x: int) -> int:\n"
        "        return x\n"
        "    @pyprove\n"
        "    @staticmethod\n"
        "    def explicit_static(x: int) -> int:\n"
        "        requires(lambda: x >= 0)\n"
        "        return x\n"
        "    def touch(self) -> int:\n"
        "        requires(lambda: self.value >= 0)\n"
        "        return self.value\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
    by_name = {record.qualname: record for record in result.functions}
    assert "Service.implicit_static" not in by_name
    assert by_name["Service.explicit_static"].method_kind == "static"
    assert by_name["Service.explicit_static"].contracts[0].kind == "requires"
    assert all(contract.kind != "class_invariant" for contract in by_name["Service.explicit_static"].contracts)
    assert any(contract.kind == "class_invariant" for contract in by_name["Service.touch"].contracts)


def test_target_backends_list_extraction_and_manifest(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import pyprove, requires\n"
        "@pyprove(backends=('nagini', 'touchstone'), options={'depth': 2})\n"
        "def target(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
    record = result.functions[0]
    assert record.target is not None
    assert record.target.backend is None
    assert record.target.backends == ("nagini", "touchstone")
    data = build_manifest(result).to_dict()
    assert data["functions"][0]["target"]["backends"] == ["nagini", "touchstone"]


@pytest.mark.parametrize(
    "decorator",
    [
        "@pyprove(backends=('a', 'a'))",
        "@pyprove(backends=())",
        "@pyprove(backends=('',))",
        "@pyprove(backend='a', backends=('b',))",
        "@pyprove(backends='a')",
    ],
)
def test_invalid_target_backends_rejected(tmp_path: Path, decorator: str) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import pyprove, requires\n"
        f"{decorator}\n"
        "def target(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is True
    assert any(diagnostic.code == "PYPROVE-CONTRACT-OPTION" for diagnostic in result.diagnostics)


def test_method_backends_override_class_defaults(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import pyprove, requires\n"
        "\n"
        "@pyprove(backends=('a', 'b'), timeout_ms=100)\n"
        "class C:\n"
        "    value: int\n"
        "    def first(self) -> int:\n"
        "        requires(lambda: self.value >= 0)\n"
        "        return self.value\n"
        "    @pyprove(backend='c')\n"
        "    def second(self) -> int:\n"
        "        requires(lambda: self.value >= 0)\n"
        "        return self.value\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
    by_name = {record.qualname: record for record in result.functions}
    first = by_name["C.first"].target
    second = by_name["C.second"].target
    assert first is not None
    assert second is not None
    assert first.backends == ("a", "b")
    assert first.backend is None
    assert second.backend == "c"
    assert second.backends == ()
    assert second.timeout_ms == 100
