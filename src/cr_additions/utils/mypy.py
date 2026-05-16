"""
Shared mypy utilities for filters that need type information.

All code in this module depends directly on mypy's internal type system.
Filters that need to inspect mypy AST nodes should import from here rather
than importing mypy types themselves.

Coverage for this module is excluded from the default coverage report because
its code is only meaningfully exercised by a real mypy build.  Run the test
suite with ``--real-mypy`` to exercise these code paths.  See
``pyproject.toml`` under ``[tool.coverage.run]`` for the corresponding omit
entry.
"""

import logging
from collections.abc import Iterable, Sequence
from functools import cache
from pathlib import Path

from mypy.build import BuildSource, build
from mypy.nodes import (
    ComparisonExpr,
    Expression,
    MemberExpr,
    MypyFile,
    NameExpr,
    Node,
    RefExpr,
    TypeInfo,
    Var,
)
from mypy.options import Options
from mypy.types import (
    Instance,
    LiteralType,
    Type,
    get_proper_type,
)

log = logging.getLogger(__name__)

_SEMANTIC_NODE_ATTRIBUTES: frozenset[str] = frozenset({"info", "node"})
"""Attribute names that are semantic cross-references, not syntax children."""


@cache
def mypy_build(module_path: Path) -> MypyFile | None:
    """
    Build the mypy type-checked AST for ``module_path``.

    Uses a fresh (non-incremental) build so the in-memory AST always
    reflects the current source. Returns ``None`` on build failure so
    callers can degrade gracefully rather than raising.
    """
    options = Options()
    options.incremental = False
    options.preserve_asts = True
    try:
        result = build([BuildSource(str(module_path), None, None)], options)
    except Exception:  # noqa: BLE001 — mypy's internal API raises undocumented exception types
        log.warning("mypy build failed for %s", module_path)
        return None

    resolved = module_path.resolve()
    return next(
        (
            f
            for f in result.files.values()
            if f.path and Path(f.path).resolve() == resolved
        ),
        None,
    )


# ---------------------------------------------------------------------------
# Type-checking predicates — inspect mypy types and AST nodes.
# ---------------------------------------------------------------------------


def _enum_instance_type_name(typ: Type) -> str | None:
    """Return the enum type name for ``typ`` when it is an Enum instance."""
    proper = get_proper_type(typ)
    match proper:
        case Instance():
            if proper.type.is_enum:
                return proper.type.fullname
            return None
        # Mypy produces this for Literal[SomeEnum.VALUE]-typed expressions;
        # no test fixture reaches it through natural comparison inputs.
        case LiteralType():  # pragma: no cover
            if isinstance(proper.fallback, Instance) and proper.fallback.type.is_enum:
                return proper.fallback.type.fullname
            return None
        # Any other ProperType subclass (NoneType, TupleType, etc.) is not an
        # enum; unreachable through comparison expressions in real test code.
        case _:  # pragma: no cover
            return None


def _enum_expr_type_name(expr: Expression) -> str | None:
    """
    Return the enum type name that ``expr`` statically refers to, if any.

    Handles two patterns:
    - Direct member access ``SomeEnum.VALUE`` — checks whether the left-hand
      side resolves to a ``TypeInfo`` flagged as an enum class.
    - Annotated variable ``x: SomeEnum`` — checks the ``Var``'s declared type.
    """
    match expr:
        case MemberExpr():
            if isinstance(expr.expr, RefExpr) and isinstance(expr.expr.node, TypeInfo):
                if expr.expr.node.is_enum:
                    return expr.expr.node.fullname
                return None
            if isinstance(expr.node, Var) and expr.node.type is not None:
                return _enum_instance_type_name(expr.node.type)
        case NameExpr():
            if isinstance(expr.node, Var) and expr.node.type is not None:
                return _enum_instance_type_name(expr.node.type)
    return None


# ---------------------------------------------------------------------------
# AST traversal helpers — walk a mypy syntax tree without following semantic
# cross-references (which would risk cycles or redundant visits).
#
# The natural fit here would be ``mypy.traverser.TraverserVisitor``, but mypy
# is distributed as a mypyc-compiled binary and ``TraverserVisitor`` is a
# compiled "trait". Subclassing it from an interpreted module raises
# ``TypeError: interpreted classes cannot inherit from compiled traits`` at
# instantiation time. ``Node.accept`` also rejects duck-typed visitors via an
# ``isinstance`` check, so a non-subclass adapter is not available either.
# The reflective walk below is the practical workaround until mypy ships an
# interpreted visitor entry point.
# ---------------------------------------------------------------------------


def _iter_mypy_child_nodes(node: Node) -> list[Node]:
    """Return syntax child nodes of ``node`` without following semantic references."""
    children: list[Node] = []
    for name in dir(node):
        if name.startswith("_") or name in _SEMANTIC_NODE_ATTRIBUTES:
            continue
        value = getattr(node, name)
        match value:
            case Node():
                children.append(value)
            case list() | tuple():
                children.extend(item for item in value if isinstance(item, Node))

    return children


def _walk_mypy_syntax_tree(root: Node) -> list[Node]:
    """Return all syntax nodes reachable from ``root`` in depth-first order."""
    nodes: list[Node] = []
    stack: list[Node] = [root]
    seen: set[int] = set()
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        nodes.append(node)
        stack.extend(reversed(_iter_mypy_child_nodes(node)))
    return nodes


# ---------------------------------------------------------------------------
# Comparison-source adapter — wraps a mypy-parsed module so it satisfies the
# _ComparisonSource protocol defined in enum_comparison.py.
# ---------------------------------------------------------------------------


class _MypyEnumOperand:
    """Wraps a mypy Expression to expose whether its type is an Enum."""

    def __init__(self, expr: Expression) -> None:
        """Wrap ``expr``."""
        self._expr = expr

    @property
    def is_enum_operand(self) -> bool:
        """Return True if ``expr``'s static type is or extends an Enum class."""
        return self.enum_type_name is not None

    @property
    def enum_type_name(self) -> str | None:
        """Return the fully qualified Enum type name for ``expr``, if any."""
        return _enum_expr_type_name(self._expr)


class _MypyComparisonFact:
    """Wraps a validated mypy ComparisonExpr with its confirmed end position."""

    def __init__(self, node: ComparisonExpr, end_line: int, end_column: int) -> None:
        """Store ``node`` and its validated end position."""
        self._node = node

        self._end_line = end_line

        self._end_column = end_column

    @property
    def line(self) -> int:
        """Line number of the comparison's start."""
        return self._node.line

    @property
    def column(self) -> int:
        """Column number of the comparison's start."""
        return self._node.column

    @property
    def end_line(self) -> int:
        """Line number of the comparison's end."""
        return self._end_line

    @property
    def end_column(self) -> int:
        """Column number of the comparison's end."""
        return self._end_column

    @property
    def operands(self) -> Sequence[_MypyEnumOperand]:
        """Operand expressions of the comparison as _MypyEnumOperand instances."""
        return [_MypyEnumOperand(op) for op in self._node.operands]


class MypyComparisonSource:
    """
    Walks a mypy-parsed module AST to yield comparison facts.

    Satisfies the _ComparisonSource protocol defined in enum_comparison.py.
    """

    def __init__(self, root: Node) -> None:
        """Wrap ``root`` (typically a MypyFile) as the tree to walk."""
        self._root = root

    def comparisons(self) -> Iterable[_MypyComparisonFact]:
        """Yield one _MypyComparisonFact per valid ComparisonExpr in the AST."""
        for node in _walk_mypy_syntax_tree(self._root):
            if not isinstance(node, ComparisonExpr):
                continue
            end_line = node.end_line
            end_col = node.end_column
            # Mypy guarantees position info for nodes parsed from real source;
            # missing positions only occur in synthetic AST nodes not produced
            # by normal builds.
            if (
                end_line is None or end_line == -1 or end_col is None
            ):  # pragma: no cover
                continue
            yield _MypyComparisonFact(node, end_line=end_line, end_column=end_col)
