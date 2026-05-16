"""Logging filter: skip mutations whose only effect is on log output."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from cr_additions.utils.parso import ParsoNode, parse_module
from cr_additions.utils.work_db import WorkDBLike, apply_position_filter

LOG_LEVEL_METHODS: frozenset[str] = frozenset(
    {"debug", "info", "warning", "error", "critical", "exception", "log"}
)
"""Log-level method names recognised as logging calls."""

_DOT_PLUS_NAME_LEN = 2
"""A method ``trailer`` node contains exactly two children: ``'.'`` and the name."""

_MIN_CALL_TRAILER_INDEX = 2
"""Minimum child index for a call trailer: receiver + method trailer precede it."""

_DEFAULT_LOG_RECEIVER_RE = re.compile(r"_?(log|logger|logging)\Z", re.IGNORECASE)
"""Built-in syntactic logger receiver names recognised by the logging filter."""


class _CodeText(Protocol):
    """An object that can render its corresponding source text via ``get_code``."""

    def get_code(self) -> str:
        """Return the source text covered by this object."""
        ...


@dataclass(frozen=True)
class _PrefixCodeText:
    """Renders a multi-node receiver prefix as a single code string."""

    children: tuple[ParsoNode, ...]
    """Prefix nodes whose ``get_code()`` outputs concatenate to the receiver text."""

    def get_code(self) -> str:
        """Return the combined source text of all prefix nodes."""
        return "".join(child.get_code() for child in self.children)


def _normalise_extra_receiver_names(
    extra_receiver_names: Iterable[str],
) -> frozenset[str]:
    """Return configured receiver names in their comparison form."""
    return frozenset(name.casefold() for name in extra_receiver_names)


def _is_log_receiver(
    atom: _CodeText,
    extra_receiver_names: frozenset[str] = frozenset(),
) -> bool:
    """
    Return whether the call's receiver name is a recognised log receiver.

    Accepts plain names like ``log`` / ``LOGGER`` as well as attribute chains such
    as ``self._log`` by inspecting only the last name segment.

    ``extra_receiver_names`` must already be normalised (casefolded) by the
    caller so this hot-path predicate, invoked once per parso leaf, does not
    recompute the set on every call.
    """
    text = atom.get_code().strip()
    last_segment = text.rsplit(".", 1)[-1]
    if _DEFAULT_LOG_RECEIVER_RE.fullmatch(last_segment) is not None:
        return True
    return last_segment.casefold() in extra_receiver_names


def _is_valid_log_method_trailer(method_trailer: ParsoNode) -> bool:
    """Return whether ``method_trailer`` is a ``.<log-level>`` attribute access."""
    if method_trailer.type != "trailer":
        return False
    children = method_trailer.children
    if len(children) != _DOT_PLUS_NAME_LEN or children[0].value != ".":
        return False
    return children[1].value in LOG_LEVEL_METHODS


def _resolve_log_receiver(base_children: list[ParsoNode]) -> _CodeText:
    """
    Return an object whose ``get_code()`` renders the full receiver text.

    When the receiver is a single node it is returned directly. When it
    spans multiple nodes (e.g. ``self._log``) a lightweight adapter is
    built so that :func:`_is_log_receiver` only sees the last name segment.
    """
    if len(base_children) == 1:
        return base_children[0]
    return _PrefixCodeText(children=tuple(base_children))


def _is_log_call_trailer(
    call_trailer: ParsoNode,
    extra_receiver_names: frozenset[str] = frozenset(),
) -> bool:
    """
    Return whether ``call_trailer`` is the ``(...)`` of a log-level call.

    ``call_trailer`` must be a ``trailer`` node of the form ``(...)`` whose
    immediately preceding sibling is a ``.<level>`` trailer, with the base
    atom matching :func:`_is_log_receiver`.
    """
    parent = call_trailer.parent
    if parent is None or parent.type not in ("power", "atom_expr"):
        return False

    children = parent.children
    index = children.index(call_trailer)

    if index < _MIN_CALL_TRAILER_INDEX:
        return False

    if not _is_valid_log_method_trailer(children[index - 1]):
        return False

    base_atom = _resolve_log_receiver(list(children[: index - 1]))
    return _is_log_receiver(base_atom, extra_receiver_names)


def is_inside_log_call(
    module_path: Path,
    line: int,
    column: int,
    extra_receiver_names: frozenset[str] = frozenset(),
) -> bool:
    """
    Return whether the given position lies inside a log-call argument.

    Walks up the parso tree from the leaf at ``(line, column)`` looking for
    a ``trailer`` node of the form ``(...)`` that belongs to a log-level
    method call.
    """
    tree = parse_module(module_path)
    leaf = tree.get_leaf_for_position((line, column))

    node = leaf
    while node is not None:
        if (
            node.type == "trailer"
            and node.children
            and node.children[0].value == "("
            and _is_log_call_trailer(node, extra_receiver_names)
        ):
            return True
        node = node.parent
    return False


def _is_log_call_expr(
    node: ParsoNode,
    extra_receiver_names: frozenset[str] = frozenset(),
) -> bool:
    """Return whether ``node`` is an expression that is itself a log call."""
    if node.type not in ("power", "atom_expr"):
        return False
    last = node.children[-1]
    if last.type != "trailer" or not last.children or last.children[0].value != "(":
        return False
    return _is_log_call_trailer(last, extra_receiver_names)


def _is_log_statement(
    stmt: ParsoNode,
    extra_receiver_names: frozenset[str] = frozenset(),
) -> bool:
    """Return whether ``stmt`` is a single-expression log-call statement."""
    if stmt.type != "simple_stmt":
        return False
    significant = [
        child
        for child in stmt.children
        if child.type != "newline"
        and not (child.type == "operator" and child.value == ";")
    ]
    if len(significant) != 1:
        return False
    return _is_log_call_expr(significant[0], extra_receiver_names)


def _is_log_only_suite(
    suite: ParsoNode,
    extra_receiver_names: frozenset[str] = frozenset(),
) -> bool:
    """Return whether every statement in ``suite`` is a log-call statement."""
    if suite.type == "simple_stmt":
        return _is_log_statement(suite, extra_receiver_names)
    saw_statement = False
    for child in suite.children:
        if child.type.endswith("_stmt"):
            saw_statement = True
            if not _is_log_statement(child, extra_receiver_names):
                return False
    return saw_statement


def _enclosing_if_test(
    leaf: ParsoNode,
) -> tuple[ParsoNode, int] | None:
    """
    Return ``(if_stmt, test_index)`` if ``leaf`` is inside an if/elif test.

    Walks up from ``leaf`` until the immediate parent is an ``if_stmt`` and
    the current node is the ``test`` child preceded by an ``if`` or ``elif``
    keyword. Returns ``None`` when the leaf is not in a condition.
    """
    node = leaf
    while node is not None and node.parent is not None:
        parent = node.parent
        if parent.type == "if_stmt":
            children = parent.children
            index = children.index(node)
            previous = children[index - 1]
            if previous.type == "keyword" and previous.value in ("if", "elif"):
                return parent, index
            return None
        node = parent
    return None


def is_in_log_only_if_branch(
    module_path: Path,
    line: int,
    column: int,
    extra_receiver_names: frozenset[str] = frozenset(),
) -> bool:
    """
    Return whether the position is in an if/elif test of a log-only chain.

    A mutation in an ``if`` condition qualifies only when every branch of
    the full if/elif/else chain consists solely of log-call statements. A
    mutation in an ``elif`` condition qualifies when the elif's own body and
    every subsequent elif/else branch is log-only.
    """
    tree = parse_module(module_path)
    try:
        leaf = tree.get_leaf_for_position((line, column))
    except ValueError:
        return False
    if leaf is None:
        return False

    found = _enclosing_if_test(leaf)
    if found is None:
        return False
    if_stmt, test_index = found

    remaining_suites = [
        child
        for child in if_stmt.children[test_index:]
        if child.type in ("suite", "simple_stmt")
    ]
    return all(
        _is_log_only_suite(suite, extra_receiver_names) for suite in remaining_suites
    )


def is_logging_mutation(
    module_path: Path,
    line: int,
    column: int,
    extra_receiver_names: frozenset[str] = frozenset(),
) -> bool:
    """
    Return whether the mutation only affects logging output.

    Combines two cases: mutations inside log-call arguments, and mutations
    of an if/elif condition whose remaining branches are all log-only.
    """
    return is_inside_log_call(
        module_path, line, column, extra_receiver_names
    ) or is_in_log_only_if_branch(module_path, line, column, extra_receiver_names)


def filter_logging(
    work_db: WorkDBLike,
    extra_receiver_names: Iterable[str] = (),
) -> None:
    """Skip mutations whose only observable effect is on logging output."""
    receiver_names = _normalise_extra_receiver_names(extra_receiver_names)

    def _is_logging_mutation(
        module_path: Path,
        line: int,
        column: int,
    ) -> bool:
        """Return whether the mutation is logging-only for configured receivers."""
        return is_logging_mutation(module_path, line, column, receiver_names)

    apply_position_filter(work_db, _is_logging_mutation, "Filtered by logging filter")
