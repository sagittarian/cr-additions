"""Tests for cr_additions.utils.mypy."""

from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from mypy.nodes import ComparisonExpr
from pytest_mock import MockerFixture

from cr_additions.utils.mypy import (
    MypyComparisonSource,
    _build_types_cache,
    _walk_mypy_syntax_tree,
    mypy_build,
    mypy_types,
    str_left_operand_positions,
)

if TYPE_CHECKING:
    from mypy.nodes import Expression
    from mypy.types import Type


@pytest.fixture(autouse=True)
def _clear_mypy_cache() -> None:
    """Clear all mypy build caches before each test."""
    mypy_build.cache_clear()
    str_left_operand_positions.cache_clear()
    _build_types_cache.clear()


class TestMypyBuild:
    """Tests for mypy_build."""

    def test_returns_none_when_build_raises(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Returns None when mypy's internal build raises any exception."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        mocker.patch(
            "cr_additions.utils.mypy.build",
            side_effect=RuntimeError("mypy internal error"),
        )

        assert mypy_build(module_file) is None

    def test_returns_none_when_file_absent_from_build_result(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Returns None when the module file is not present in the build result."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        build_result = mocker.MagicMock()
        build_result.files = {}
        mocker.patch("cr_additions.utils.mypy.build", return_value=build_result)

        assert mypy_build(module_file) is None

    def test_returns_none_when_matching_file_has_no_path(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Returns None when all files in the build result have a falsy path."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        mypy_file = mocker.MagicMock()
        mypy_file.path = None
        build_result = mocker.MagicMock()
        build_result.files = {"m": mypy_file}
        mocker.patch("cr_additions.utils.mypy.build", return_value=build_result)

        assert mypy_build(module_file) is None

    def test_returns_mypy_file_when_build_succeeds(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Returns the MypyFile whose resolved path matches the requested module."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        mypy_file = mocker.MagicMock()
        mypy_file.path = str(module_file)
        build_result = mocker.MagicMock()
        build_result.files = {"m": mypy_file}
        mocker.patch("cr_additions.utils.mypy.build", return_value=build_result)

        assert mypy_build(module_file) is mypy_file

    def test_populates_types_cache_with_empty_dict_when_build_raises(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """
        On build failure, the types side cache is set to an empty dict for the path.

        Ensures later callers do not trigger a second mypy invocation hoping for
        a different result.
        """
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        mocker.patch(
            "cr_additions.utils.mypy.build",
            side_effect=RuntimeError("mypy internal error"),
        )

        mypy_build(module_file)

        assert _build_types_cache[module_file] == {}

    def test_populates_types_cache_with_build_result_types(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """On build success, build result's types dict is stored."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        mypy_file = mocker.MagicMock()
        mypy_file.path = str(module_file)
        types_dict: dict[object, object] = {object(): object()}
        build_result = mocker.MagicMock()
        build_result.files = {"m": mypy_file}
        build_result.types = types_dict
        mocker.patch("cr_additions.utils.mypy.build", return_value=build_result)

        mypy_build(module_file)

        assert _build_types_cache[module_file] is types_dict


class TestMypyTypes:
    """Tests for mypy_types."""

    def test_returns_empty_dict_when_build_fails(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Returns an empty dict when the underlying mypy build raises."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        mocker.patch(
            "cr_additions.utils.mypy.build",
            side_effect=RuntimeError("mypy internal error"),
        )

        assert mypy_types(module_file) == {}

    def test_triggers_build_when_cache_cold(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Invokes the underlying mypy build when the path is not yet cached."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        build_mock = mocker.patch(
            "cr_additions.utils.mypy.build",
            side_effect=RuntimeError("mypy internal error"),
        )

        mypy_types(module_file)

        assert build_mock.call_count == 1

    def test_does_not_trigger_build_when_cache_warm(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Skips the mypy build when the types side cache already has the path."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        prepopulated: dict[Expression, Type] = {}
        mocker.patch.dict(_build_types_cache, {module_file: prepopulated})
        build_mock = mocker.patch("cr_additions.utils.mypy.build")

        result = mypy_types(module_file)

        assert build_mock.call_count == 0
        assert result is prepopulated

    def test_returns_cached_types_after_successful_build(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """Returns the same dict object that mypy_build placed in the side cache."""
        module_file = tmp_path / "m.py"
        module_file.write_text("x = 1\n")
        mypy_file = mocker.MagicMock()
        mypy_file.path = str(module_file)
        types_dict: dict[object, object] = {object(): object()}
        build_result = mocker.MagicMock()
        build_result.files = {"m": mypy_file}
        build_result.types = types_dict
        mocker.patch("cr_additions.utils.mypy.build", return_value=build_result)

        assert mypy_types(module_file) is types_dict


class TestWalkMypySyntaxTree:
    """
    Smoke tests for the reflective mypy AST walk.

    The walk reaches child nodes via ``dir(node)`` because mypy's
    ``TraverserVisitor`` is a mypyc-compiled trait that interpreted code
    cannot subclass.  A mypy upgrade that hides syntax children behind new
    attribute conventions (slots, private names, descriptors that ``dir``
    skips) could silently make the walk yield zero comparisons, which would
    only surface as missing skips in downstream filters.  Pinning
    ``ComparisonExpr`` reachability here fails the upgrade loudly instead.
    """

    @pytest.fixture(autouse=True)
    def _require_real_mypy(self, request: pytest.FixtureRequest) -> None:
        """Skip every test in this class unless --real-mypy was passed."""
        if not request.config.getoption("--real-mypy"):
            pytest.skip("requires --real-mypy")

    def test_walk_reaches_comparison_expr_in_real_mypy_file(
        self, tmp_path: Path
    ) -> None:
        """``_walk_mypy_syntax_tree`` reaches a ComparisonExpr in a built MypyFile."""
        src = tmp_path / "m.py"
        src.write_text("x = 1 == 2\n")
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        nodes = _walk_mypy_syntax_tree(mypy_file)

        assert any(isinstance(node, ComparisonExpr) for node in nodes)


class TestMypyComparisonSource:
    """
    Integration tests for MypyComparisonSource and its helper classes.

    These run a real mypy build on small source files to verify that the mypy
    adapter layer correctly identifies enum-typed operands and records accurate
    position information.  Pass ``--real-mypy`` to run; skipped by default.
    """

    @pytest.fixture(autouse=True)
    def _require_real_mypy(self, request: pytest.FixtureRequest) -> None:
        """Skip every test in this class unless --real-mypy was passed."""
        if not request.config.getoption("--real-mypy"):
            pytest.skip("requires --real-mypy")

    def test_yields_no_facts_for_file_with_no_comparisons(self, tmp_path: Path) -> None:
        """Produces no comparison facts for a file with no comparison expressions."""
        src = tmp_path / "m.py"
        src.write_text("x = 1\n")
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        assert list(MypyComparisonSource(mypy_file).comparisons()) == []

    def test_non_enum_operand_is_not_enum(self, tmp_path: Path) -> None:
        """Operands of a plain integer comparison have is_enum_operand=False."""
        src = tmp_path / "m.py"
        src.write_text("x = 1 == 2\n")
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        assert not any(op.is_enum_operand for op in facts[0].operands)

    def test_enum_member_operand_is_enum(self, tmp_path: Path) -> None:
        """Direct Enum member access (MemberExpr → TypeInfo) is an enum operand."""
        src = tmp_path / "m.py"
        src.write_text("from enum import Enum\nclass C(Enum):\n    A = 1\nC.A == C.A\n")
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        assert any(op.is_enum_operand for op in facts[0].operands)

    def test_enum_member_operands_share_type_name(self, tmp_path: Path) -> None:
        """Direct Enum member operands expose the same enum type name."""
        src = tmp_path / "m.py"
        src.write_text("from enum import Enum\nclass C(Enum):\n    A = 1\nC.A == C.A\n")
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())
        enum_type_names = [op.enum_type_name for op in facts[0].operands]

        assert len(facts) == 1
        assert enum_type_names[0] is not None
        assert enum_type_names[0] == enum_type_names[1]

    def test_int_enum_compared_to_int_has_mixed_operand_types(
        self, tmp_path: Path
    ) -> None:
        """IntEnum/int comparisons expose one enum operand and one non-enum operand."""
        src = tmp_path / "m.py"
        src.write_text(
            "from enum import IntEnum\nclass N(IntEnum):\n    ONE = 1\nN.ONE == 1\n"
        )
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())
        enum_type_names = [op.enum_type_name for op in facts[0].operands]

        assert len(facts) == 1
        assert enum_type_names[0] is not None
        assert enum_type_names[1] is None

    def test_different_int_enum_classes_have_different_type_names(
        self, tmp_path: Path
    ) -> None:
        """Different IntEnum classes keep distinct enum type names."""
        src = tmp_path / "m.py"
        src.write_text(
            "from enum import IntEnum\n"
            "class Left(IntEnum):\n"
            "    ONE = 1\n"
            "class Right(IntEnum):\n"
            "    ONE = 1\n"
            "Left.ONE == Right.ONE\n"
        )
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())
        enum_type_names = [op.enum_type_name for op in facts[0].operands]

        assert len(facts) == 1
        assert enum_type_names[0] is not None
        assert enum_type_names[1] is not None
        assert enum_type_names[0] != enum_type_names[1]

    def test_annotated_enum_param_operand_is_enum(self, tmp_path: Path) -> None:
        """NameExpr with Enum-typed Var (annotated parameter) is an enum operand."""
        src = tmp_path / "m.py"
        src.write_text(
            "from enum import Enum\n"
            "class Color(Enum):\n"
            "    RED = 1\n"
            "def f(x: Color, y: Color) -> bool:\n"
            "    return x == y\n"
        )
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        assert any(op.is_enum_operand for op in facts[0].operands)

    def test_enum_typed_attribute_operand_is_enum(self, tmp_path: Path) -> None:
        """MemberExpr with Enum-typed Var (class attribute) is an enum operand."""
        src = tmp_path / "m.py"
        src.write_text(
            "from enum import Enum\n"
            "class Color(Enum):\n"
            "    RED = 1\n"
            "class Foo:\n"
            "    color: Color\n"
            "def f(foo: Foo) -> bool:\n"
            "    return foo.color == Color.RED\n"
        )
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        assert any(op.is_enum_operand for op in facts[0].operands)

    def test_non_enum_typed_param_operand_is_not_enum(self, tmp_path: Path) -> None:
        """NameExpr with non-Enum Instance type yields is_enum_operand=False."""
        src = tmp_path / "m.py"
        src.write_text("def f(x: int, y: int) -> bool:\n    return x == y\n")
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        assert not any(op.is_enum_operand for op in facts[0].operands)

    def test_fact_records_correct_position(self, tmp_path: Path) -> None:
        """_MypyComparisonFact exposes the line and column of the comparison."""
        src = tmp_path / "m.py"
        src.write_text("from enum import Enum\nclass C(Enum):\n    A = 1\nC.A == C.A\n")
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        # The comparison `C.A == C.A` is on line 4 of the source written above.
        comparison_line = 4
        assert len(facts) == 1
        fact = facts[0]
        assert fact.line == comparison_line
        assert fact.end_line == comparison_line

    def test_str_typed_param_operand_is_str(self, tmp_path: Path) -> None:
        """Left operand annotated str has is_str_operand=True."""
        src = tmp_path / "m.py"
        src.write_text('def f(name: str) -> bool:\n    return name == ""\n')
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        # operands[0] is `name`; operands[1] is `""`
        assert facts[0].operands[0].is_str_operand

    def test_int_typed_param_operand_is_not_str(self, tmp_path: Path) -> None:
        """Operand annotated int has is_str_operand=False."""
        src = tmp_path / "m.py"
        src.write_text("def f(x: int, y: int) -> bool:\n    return x == y\n")
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        assert not any(op.is_str_operand for op in facts[0].operands)

    def test_str_union_none_operand_is_not_str(self, tmp_path: Path) -> None:
        """Operand annotated str | None has is_str_operand=False."""
        src = tmp_path / "m.py"
        src.write_text('def f(x: str | None) -> bool:\n    return x == ""\n')
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        assert not facts[0].operands[0].is_str_operand

    def test_object_typed_operand_is_not_str(self, tmp_path: Path) -> None:
        """Operand annotated object has is_str_operand=False."""
        src = tmp_path / "m.py"
        src.write_text('def f(x: object) -> bool:\n    return x == ""\n')
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        assert len(facts) == 1
        assert not facts[0].operands[0].is_str_operand

    def test_operand_line_and_column_match_source_position(
        self, tmp_path: Path
    ) -> None:
        """Operand exposes line and column matching its position in the source."""
        src = tmp_path / "m.py"
        # `name` starts at column 11 (after `    return `); `==` at column 16.
        src.write_text('def f(name: str) -> bool:\n    return name == ""\n')
        mypy_file = mypy_build(src)
        assert mypy_file is not None

        facts = list(MypyComparisonSource(mypy_file).comparisons())

        name_line = 2  # `name == ""` is on line 2
        name_col = 11  # `name` starts at column 11 after `    return `
        assert len(facts) == 1
        left_op = facts[0].operands[0]
        assert left_op.line == name_line
        assert left_op.column == name_col

    def test_str_narrowed_from_union_operand_is_str(self, tmp_path: Path) -> None:
        """Left operand narrowed from str | None to str has is_str_operand=True."""
        src = tmp_path / "m.py"
        # `name is None` on line 2 and `name == ""` on line 4 → two comparisons.
        src.write_text(
            "def f(name: str | None) -> bool:\n"
            "    if name is None:\n"
            "        return False\n"
            '    return name == ""\n'
        )
        mypy_file = mypy_build(src)
        assert mypy_file is not None
        types = mypy_types(src)

        facts = list(MypyComparisonSource(mypy_file, types=types).comparisons())

        # `name == ""` is on line 4; `name` there is narrowed to str.
        narrowed_fact_line = 4
        narrowed_fact = next(f for f in facts if f.line == narrowed_fact_line)
        assert narrowed_fact.operands[0].is_str_operand


class TestStrLeftOperandPositions:
    """Tests for str_left_operand_positions."""

    def test_returns_empty_frozenset_when_mypy_build_fails(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        """
        When mypy_build returns None, the position lookup returns an empty set.

        This is the graceful-degradation path: callers should fall back to
        non-mypy behavior rather than crashing.
        """
        src = tmp_path / "m.py"
        src.write_text('x == ""\n')
        mocker.patch(
            "cr_additions.utils.mypy.build",
            side_effect=RuntimeError("mypy internal error"),
        )

        assert str_left_operand_positions(src) == frozenset()


class TestStrLeftOperandPositionsWithMypy:
    """
    Integration tests for str_left_operand_positions with a real mypy build.

    Pass ``--real-mypy`` to run; skipped by default.
    """

    @pytest.fixture(autouse=True)
    def _require_real_mypy(self, request: pytest.FixtureRequest) -> None:
        """Skip every test in this class unless --real-mypy was passed."""
        if not request.config.getoption("--real-mypy"):
            pytest.skip("requires --real-mypy")

    def test_includes_str_annotated_param_position(self, tmp_path: Path) -> None:
        """str-annotated parameter's (line, col) is included in the result."""
        src = tmp_path / "m.py"
        # `name` at (2, 11) after `    return `.
        src.write_text('def f(name: str) -> bool:\n    return name == ""\n')

        assert (2, 11) in str_left_operand_positions(src)

    def test_includes_str_annotated_module_variable_position(
        self, tmp_path: Path
    ) -> None:
        """Module-level ``name: str`` variable position is included."""
        src = tmp_path / "m.py"
        # `name` at (2, 0).
        src.write_text('name: str\nname == ""\n')

        assert (2, 0) in str_left_operand_positions(src)

    def test_includes_str_narrowed_from_union_position(self, tmp_path: Path) -> None:
        """A str | None operand narrowed to str by a guard is included."""
        src = tmp_path / "m.py"
        # `name` at (4, 11) after `    return `.
        src.write_text(
            "def f(name: str | None) -> bool:\n"
            "    if name is None:\n"
            "        return False\n"
            '    return name == ""\n'
        )

        assert (4, 11) in str_left_operand_positions(src)

    def test_excludes_int_annotated_operand_position(self, tmp_path: Path) -> None:
        """A non-str-annotated operand's position is not included."""
        src = tmp_path / "m.py"
        # `x` at (2, 11) after `    return `.
        src.write_text("def f(x: int) -> bool:\n    return x == 0\n")

        assert (2, 11) not in str_left_operand_positions(src)

    def test_excludes_str_union_none_operand_position(self, tmp_path: Path) -> None:
        """A str | None operand (without narrowing) is not included."""
        src = tmp_path / "m.py"
        # `x` at (2, 11) after `    return `.
        src.write_text('def f(x: str | None) -> bool:\n    return x == ""\n')

        assert (2, 11) not in str_left_operand_positions(src)

    def test_excludes_object_annotated_operand_position(self, tmp_path: Path) -> None:
        """An object-annotated operand is not included."""
        src = tmp_path / "m.py"
        src.write_text('def f(x: object) -> bool:\n    return x == ""\n')

        assert (2, 11) not in str_left_operand_positions(src)

    def test_excludes_rightmost_operand_of_chain(self, tmp_path: Path) -> None:
        """
        The last operand in a comparison chain is excluded from the result.

        Callers that need the rightmost operand can query it directly, so
        excluding it keeps the returned set focused on left-positioned operands.
        """
        src = tmp_path / "m.py"
        # `a == b == c` with all three str: `a` at col 11, `b` at col 16, `c` at col 21.
        src.write_text(
            "def f(a: str, b: str, c: str) -> bool:\n    return a == b == c\n"
        )
        positions = str_left_operand_positions(src)

        a_col, b_col, c_col = 11, 16, 21
        assert (2, a_col) in positions
        assert (2, b_col) in positions
        assert (2, c_col) not in positions
