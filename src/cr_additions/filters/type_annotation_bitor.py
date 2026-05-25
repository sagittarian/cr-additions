"""Type-annotation BitOr filter: skip mutations of ``|`` in type annotations."""

from pathlib import Path

from cosmic_ray.work_item import MutationSpec

from cr_additions.utils.parso import ParsoNode, parse_module
from cr_additions.utils.work_db import WorkDBLike, apply_mutation_filter

_BITOR_OPERATOR_PREFIX = "core/BinaryOperatorReplacement_BitOr"
"""Operator name prefix identifying BitOr mutation operators."""

_TFPDEF_ANNOTATION_INDEX = 2
"""Index of the annotation child within a ``tfpdef`` node (name, ':', annotation)."""


def is_bitor_operator(operator_name: str) -> bool:
    """Return whether ``operator_name`` identifies a BitOr operator mutation."""
    return operator_name.startswith(_BITOR_OPERATOR_PREFIX)


def _is_annotation_node(node: ParsoNode) -> bool:
    """Return whether ``node`` is the annotation part of a type-annotated construct."""
    parent = node.parent
    if parent is None:
        return False
    match parent.type:
        case "annassign":
            # annassign: [':' annotation ['=' value]]
            # The annotation is at index 1 (after the colon at index 0).
            return parent.children.index(node) == 1
        case "tfpdef":
            # tfpdef: name ':' annotation  (typed function parameter definition)
            return parent.children.index(node) == _TFPDEF_ANNOTATION_INDEX
        case "funcdef":
            # funcdef: 'def' name parameters ['->' annotation] ':' suite
            children = parent.children
            arrow_indices = [
                i for i, c in enumerate(children) if getattr(c, "value", None) == "->"
            ]
            if not arrow_indices:
                return False
            return parent.children.index(node) == arrow_indices[0] + 1
        case _:
            return False


def is_in_type_annotation(module_path: Path, line: int, column: int) -> bool:
    """Return whether the position at ``(line, column)`` is inside a type annotation."""
    tree = parse_module(module_path)
    leaf = tree.get_leaf_for_position((line, column))
    node: ParsoNode | None = leaf
    while node is not None:
        if _is_annotation_node(node):
            return True
        node = node.parent
    return False


def filter_type_annotation_bitor(work_db: WorkDBLike) -> None:
    """Skip BitOr mutations that only affect type annotations."""

    def _predicate(mutation: MutationSpec) -> bool:
        """Return True when the mutation is a BitOr inside a type annotation."""
        return is_bitor_operator(mutation.operator_name) and is_in_type_annotation(
            Path(mutation.module_path), *mutation.start_pos
        )

    apply_mutation_filter(
        work_db, _predicate, "Filtered by type-annotation BitOr filter"
    )
