"""Tests for cr_additions.utils.mypy."""

from pathlib import Path

import pytest
from mypy.nodes import ComparisonExpr
from pytest_mock import MockerFixture

from cr_additions.utils.mypy import (
    MypyComparisonSource,
    _walk_mypy_syntax_tree,
    mypy_build,
)


@pytest.fixture(autouse=True)
def _clear_mypy_cache() -> None:
    """Clear the LRU cache before each test to prevent cross-test contamination."""
    mypy_build.cache_clear()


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
