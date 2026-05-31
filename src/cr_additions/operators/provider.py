"""Operator provider for cr-additions custom mutation operators."""

from collections.abc import Iterator

from cr_additions.operators.assignment_value_to_empty import (
    _generate_all_assignment_value_ops,
)
from cr_additions.operators.augmented_assignment_to_assignment import (
    AugmentedAssignmentToAssignment,
)
from cr_additions.operators.comparison_to_bool import ComparisonToBool
from cr_additions.operators.drop_assignment import DropAssignment
from cr_additions.operators.drop_augmented_assignment import DropAugmentedAssignment
from cr_additions.operators.drop_call_argument import DropCallArgument
from cr_additions.operators.drop_else_clause import DropElseClause
from cr_additions.operators.drop_no_op_method_call import DropNoOpMethodCall
from cr_additions.operators.drop_statement import DropStatement
from cr_additions.operators.empty_literal_to_non_empty import EmptyLiteralToNonEmpty
from cr_additions.operators.lambda_to_none import LambdaToNone
from cr_additions.operators.literal_to_empty import LiteralToEmpty
from cr_additions.operators.mutate_dict_keys import MutateDictKeys
from cr_additions.operators.mutate_regex_literal import _generate_all_regex_ops
from cr_additions.operators.mutate_string_literal import MutateStringLiteral
from cr_additions.operators.numeric_magnitude_swap import NumericMagnitudeSwap
from cr_additions.operators.replace_argument_with_none import ReplaceArgumentWithNone
from cr_additions.operators.replace_block_with_pass import ReplaceBlockWithPass
from cr_additions.operators.swap_adjacent_statements import SwapAdjacentStatements
from cr_additions.operators.swap_all_any import SwapAllAny
from cr_additions.operators.swap_augmented_assignment import _generate_all_swap_ops
from cr_additions.operators.swap_len_sum import SwapLenSum
from cr_additions.operators.swap_min_max import SwapMinMax
from cr_additions.operators.swap_symmetric_string_methods import (
    SwapSymmetricStringMethods,
)
from cr_additions.operators.unwrap_single_arg_call import UnwrapSingleArgCall

_OPERATORS: dict[str, type] = {
    "AugmentedAssignmentToAssignment": AugmentedAssignmentToAssignment,
    "ComparisonToBool": ComparisonToBool,
    "DropCallArgument": DropCallArgument,
    "DropNoOpMethodCall": DropNoOpMethodCall,
    "DropAssignment": DropAssignment,
    "EmptyLiteralToNonEmpty": EmptyLiteralToNonEmpty,
    "LambdaToNone": LambdaToNone,
    "LiteralToEmpty": LiteralToEmpty,
    "MutateDictKeys": MutateDictKeys,
    "MutateStringLiteral": MutateStringLiteral,
    "NumericMagnitudeSwap": NumericMagnitudeSwap,
    "DropAugmentedAssignment": DropAugmentedAssignment,
    "DropElseClause": DropElseClause,
    "DropStatement": DropStatement,
    "ReplaceArgumentWithNone": ReplaceArgumentWithNone,
    "ReplaceBlockWithPass": ReplaceBlockWithPass,
    "SwapAdjacentStatements": SwapAdjacentStatements,
    "SwapAllAny": SwapAllAny,
    "UnwrapSingleArgCall": UnwrapSingleArgCall,
    "SwapLenSum": SwapLenSum,
    "SwapMinMax": SwapMinMax,
    "SwapSymmetricStringMethods": SwapSymmetricStringMethods,
}
"""Registry mapping operator name to class."""

_OPERATORS.update(_generate_all_swap_ops())
_OPERATORS.update(_generate_all_assignment_value_ops())
_OPERATORS.update(_generate_all_regex_ops())


class OperatorProvider:
    """Provides all cr-additions custom mutation operators to Cosmic Ray."""

    def __iter__(self) -> Iterator[str]:
        """Yield the name of each registered operator."""
        return iter(_OPERATORS)

    def __getitem__(self, name: str) -> type:
        """Return the operator class for the given name."""
        return _OPERATORS[name]
