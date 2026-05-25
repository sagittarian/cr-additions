"""Enum-comparison filter: skip ``==``/``is`` mutations on Enum operands."""

from collections.abc import Iterable, Sequence
from functools import cache
from pathlib import Path
from typing import Protocol, TypeAlias

from cosmic_ray.work_item import MutationSpec

from cr_additions.utils.mypy import MypyComparisonSource, mypy_build
from cr_additions.utils.work_db import WorkDBLike, apply_mutation_filter

_ENUM_COMPARISON_OPERATORS: frozenset[str] = frozenset(
    {
        "core/ReplaceComparisonOperator_Eq_Is",
        "core/ReplaceComparisonOperator_Is_Eq",
        "core/ReplaceComparisonOperator_NotEq_IsNot",
        "core/ReplaceComparisonOperator_IsNot_NotEq",
    }
)
"""Operator names that swap ``==``/``is`` or ``!=``/``is not``."""

PositionRange: TypeAlias = tuple[int, int, int, int]
"""``(start_line, start_col, end_line, end_col)`` of a source expression."""


# ---------------------------------------------------------------------------
# Protocols — define what _collect_enum_comparison_ranges needs from any
# comparison source, mypy-based or otherwise.
# ---------------------------------------------------------------------------


class _EnumOperand(Protocol):
    """An operand expression with information about whether its type is an Enum."""

    @property
    def is_enum_operand(self) -> bool:
        """Return True if this operand's static type is or extends an Enum class."""
        ...

    @property
    def enum_type_name(self) -> str | None:
        """Fully qualified enum class name for this operand, if known."""
        ...


class _ComparisonFact(Protocol):
    """Position and operand info for a single comparison expression."""

    @property
    def line(self) -> int:
        """Line number of the comparison's start."""
        ...

    @property
    def column(self) -> int:
        """Column number of the comparison's start."""
        ...

    @property
    def end_line(self) -> int:
        """Line number of the comparison's end."""
        ...

    @property
    def end_column(self) -> int:
        """Column number of the comparison's end."""
        ...

    @property
    def operands(self) -> Sequence[_EnumOperand]:
        """Operand expressions of the comparison."""
        ...


class _ComparisonSource(Protocol):
    """Provides comparison facts extracted from an analyzed module."""

    def comparisons(self) -> Iterable[_ComparisonFact]:
        """Yield one _ComparisonFact per comparison expression in the module."""
        ...


# ---------------------------------------------------------------------------
# Core filtering logic — depends only on the protocols above, not on mypy.
# ---------------------------------------------------------------------------


def _same_known_enum_type(operands: Sequence[_EnumOperand]) -> bool:
    """Return whether every operand has the same known Enum type."""
    enum_type_names = {operand.enum_type_name for operand in operands}
    return len(enum_type_names) == 1 and None not in enum_type_names


def _collect_enum_comparison_ranges(source: _ComparisonSource) -> list[PositionRange]:
    """Return source ranges of comparisons with only one known Enum operand type."""
    return [
        (c.line, c.column, c.end_line, c.end_column)
        for c in source.comparisons()
        if _same_known_enum_type(c.operands)
    ]


@cache
def _enum_comparison_ranges(module_path: Path) -> tuple[PositionRange, ...]:
    """
    Return source ranges of comparisons with Enum operands in ``module_path``.

    Uses mypy's full type-checking pipeline so enum membership is determined
    semantically. Returns an empty tuple when the mypy build fails.
    """
    mypy_file = mypy_build(module_path)
    if mypy_file is None:
        return ()
    return tuple(_collect_enum_comparison_ranges(MypyComparisonSource(mypy_file)))


def is_enum_comparison_operator(operator_name: str) -> bool:
    """Return whether ``operator_name`` swaps ``==``/``is`` or ``!=``/``is not``."""
    return operator_name in _ENUM_COMPARISON_OPERATORS


def is_enum_comparison(module_path: Path, line: int, column: int) -> bool:
    """
    Return whether the comparison at ``(line, column)`` has Enum operands.

    Enum members are singletons, so ``==`` and ``is`` (likewise ``!=`` and
    ``is not``) always produce the same result — mutants cannot be killed.
    """
    return any(
        (start_line, start_col) <= (line, column) <= (end_line, end_col)
        for start_line, start_col, end_line, end_col in _enum_comparison_ranges(
            module_path
        )
    )


def filter_enum_comparison(work_db: WorkDBLike) -> None:
    """Skip ``==``↔``is`` and ``!=``↔``is not`` mutations on Enum operands."""

    def _predicate(mutation: MutationSpec) -> bool:
        """Return True when the mutation swaps ``==``/``is`` on an Enum comparison."""
        return is_enum_comparison_operator(
            mutation.operator_name
        ) and is_enum_comparison(Path(mutation.module_path), *mutation.start_pos)

    apply_mutation_filter(work_db, _predicate, "Filtered by enum comparison filter")
