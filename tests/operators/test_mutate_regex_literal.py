"""Tests for the MutateRegexLiteral operator family."""

from cosmic_ray.mutating import mutate_code
from cosmic_ray.operators.operator import Operator

from cr_additions.operators.mutate_regex_literal import (
    _RE_FAMILIES,
    _generate_all_regex_ops,
)
from cr_additions.operators.provider import OperatorProvider


def _make_operator(family: str) -> Operator:
    """Return a MutateRegexLiteral operator for the given family name."""
    ops = _generate_all_regex_ops()
    return ops[f"MutateRegexLiteral_{family}"]()


def mutate(code: str, family: str, occurrence: int = 0) -> str | None:
    """Apply the named regex mutation family to code at the given occurrence."""
    return mutate_code(  # type: ignore[no-any-return]
        code, _make_operator(family), occurrence
    )


class TestNoMutation:
    """Cases where no regex mutation is emitted."""

    def test_non_re_call_not_targeted(self) -> None:
        """A non-re function call is not a mutation target."""
        assert mutate("foo(r'\\w+')\n", "QuantifierStarPlus") is None

    def test_string_in_list_not_targeted(self) -> None:
        """A string literal inside a list (not a function call) is not targeted."""
        assert mutate("x = [r'a*']\n", "QuantifierStarPlus") is None

    def test_re_call_non_literal_not_targeted(self) -> None:
        """A re call with a non-literal first arg is not a mutation target."""
        assert mutate("re.search(pattern, s)\n", "QuantifierStarPlus") is None

    def test_re_call_no_quantifier(self) -> None:
        """A re call with a literal that has no quantifiers is not targeted."""
        assert mutate("re.search(r'abc', s)\n", "QuantifierStarPlus") is None

    def test_second_arg_string_not_targeted(self) -> None:
        """A string in the second argument position is not the pattern."""
        assert mutate("re.sub(r'x', r'a*', s)\n", "QuantifierStarPlus") is None

    def test_invalid_regex_not_targeted(self) -> None:
        """A literal that is not a valid regex is skipped."""
        assert mutate("re.search(r'[invalid', s)\n", "QuantifierStarPlus") is None

    def test_triple_quoted_not_targeted(self) -> None:
        """Triple-quoted string literals are skipped."""
        assert mutate('re.search(r"""a*""", s)\n', "QuantifierStarPlus") is None

    def test_star_in_char_class_not_mutated(self) -> None:
        """A * inside a character class is not a quantifier."""
        assert mutate("re.search(r'[*]', s)\n", "QuantifierStarPlus") is None


class TestReCallDetection:
    """re.* calls are correctly identified."""

    def test_re_search(self) -> None:
        """re.search is a valid call site."""
        assert mutate("re.search(r'a*', s)\n", "QuantifierStarPlus") == (
            "re.search(r'a+', s)\n"
        )

    def test_re_match(self) -> None:
        """re.match is a valid call site."""
        assert mutate("re.match(r'a*', s)\n", "QuantifierStarPlus") == (
            "re.match(r'a+', s)\n"
        )

    def test_re_fullmatch(self) -> None:
        """re.fullmatch is a valid call site."""
        assert mutate("re.fullmatch(r'a*', s)\n", "QuantifierStarPlus") == (
            "re.fullmatch(r'a+', s)\n"
        )

    def test_re_compile(self) -> None:
        """re.compile is a valid call site."""
        assert mutate("re.compile(r'a*')\n", "QuantifierStarPlus") == (
            "re.compile(r'a+')\n"
        )

    def test_re_findall(self) -> None:
        """re.findall is a valid call site."""
        assert mutate("re.findall(r'a*', s)\n", "QuantifierStarPlus") == (
            "re.findall(r'a+', s)\n"
        )

    def test_re_finditer(self) -> None:
        """re.finditer is a valid call site."""
        assert mutate("re.finditer(r'a*', s)\n", "QuantifierStarPlus") == (
            "re.finditer(r'a+', s)\n"
        )

    def test_re_sub(self) -> None:
        """re.sub is a valid call site."""
        assert mutate("re.sub(r'a*', r'b', s)\n", "QuantifierStarPlus") == (
            "re.sub(r'a+', r'b', s)\n"
        )

    def test_re_subn(self) -> None:
        """re.subn is a valid call site."""
        assert mutate("re.subn(r'a*', r'b', s)\n", "QuantifierStarPlus") == (
            "re.subn(r'a+', r'b', s)\n"
        )

    def test_re_split(self) -> None:
        """re.split is a valid call site."""
        assert mutate("re.split(r'a*', s)\n", "QuantifierStarPlus") == (
            "re.split(r'a+', s)\n"
        )

    def test_bare_name_with_import(self) -> None:
        """A bare re-function name is detected when imported from re."""
        code = "from re import search\nsearch(r'a*', s)\n"
        assert mutate(code, "QuantifierStarPlus") == (
            "from re import search\nsearch(r'a+', s)\n"
        )

    def test_bare_name_with_multi_import(self) -> None:
        """A bare name is detected when imported alongside other re functions."""
        code = "from re import search, compile\nsearch(r'a*', s)\n"
        assert mutate(code, "QuantifierStarPlus") == (
            "from re import search, compile\nsearch(r'a+', s)\n"
        )

    def test_bare_name_ignores_non_re_imports(self) -> None:
        """Non-re imports in the module do not confuse the bare-name detection."""
        code = "from os import path\nfrom re import search\nsearch(r'a*', s)\n"
        result = mutate(code, "QuantifierStarPlus")
        assert result == (
            "from os import path\nfrom re import search\nsearch(r'a+', s)\n"
        )

    def test_bare_name_without_import_not_targeted(self) -> None:
        """A bare function name without from-re-import is not targeted."""
        assert mutate("search(r'a*', s)\n", "QuantifierStarPlus") is None


class TestQuantifierStarPlus:
    """QuantifierStarPlus swaps * and + quantifiers."""

    def test_star_to_plus(self) -> None:
        """* outside char class becomes +."""
        assert (
            mutate("re.search(r'a*', s)\n", "QuantifierStarPlus")
            == "re.search(r'a+', s)\n"
        )

    def test_plus_to_star(self) -> None:
        """+ outside char class becomes *."""
        assert (
            mutate("re.search(r'a+', s)\n", "QuantifierStarPlus")
            == "re.search(r'a*', s)\n"
        )

    def test_multiple_quantifiers(self) -> None:
        """Each quantifier is a separate mutation."""
        code = "re.search(r'a*b+', s)\n"
        assert mutate(code, "QuantifierStarPlus", 0) == "re.search(r'a+b+', s)\n"
        assert mutate(code, "QuantifierStarPlus", 1) == "re.search(r'a*b*', s)\n"

    def test_preserves_surrounding_pattern(self) -> None:
        """Only the quantifier is changed, the surrounding pattern is preserved."""
        assert mutate("re.search(r'\\d+\\s*', s)\n", "QuantifierStarPlus", 0) == (
            "re.search(r'\\d*\\s*', s)\n"
        )


class TestQuantifierPlusOptional:
    """QuantifierPlusOptional changes + to ?."""

    def test_plus_to_optional(self) -> None:
        """+ becomes ?."""
        assert (
            mutate("re.search(r'a+', s)\n", "QuantifierPlusOptional")
            == "re.search(r'a?', s)\n"
        )

    def test_star_not_targeted(self) -> None:
        """* is not targeted by this family."""
        assert mutate("re.search(r'a*', s)\n", "QuantifierPlusOptional") is None


class TestQuantifierOptionalStar:
    """QuantifierOptionalStar changes standalone ? to *."""

    def test_optional_to_star(self) -> None:
        """Standalone ? becomes *."""
        assert (
            mutate("re.search(r'a?', s)\n", "QuantifierOptionalStar")
            == "re.search(r'a*', s)\n"
        )

    def test_lazy_modifier_not_mutated(self) -> None:
        """The ? in a lazy quantifier *? is not mutated."""
        assert mutate("re.search(r'a*?', s)\n", "QuantifierOptionalStar") is None

    def test_plus_not_targeted(self) -> None:
        """+ is not targeted by this family."""
        assert mutate("re.search(r'a+', s)\n", "QuantifierOptionalStar") is None


class TestQuantifierLazyToGreedy:
    """QuantifierLazyToGreedy removes the lazy ? modifier."""

    def test_lazy_star_to_greedy(self) -> None:
        """*? becomes *."""
        assert (
            mutate("re.search(r'a*?', s)\n", "QuantifierLazyToGreedy")
            == "re.search(r'a*', s)\n"
        )

    def test_standalone_star_not_targeted(self) -> None:
        """* alone is not targeted."""
        assert mutate("re.search(r'a*', s)\n", "QuantifierLazyToGreedy") is None

    def test_standalone_question_not_targeted(self) -> None:
        """Standalone ? is not targeted."""
        assert mutate("re.search(r'a?', s)\n", "QuantifierLazyToGreedy") is None


class TestCharClassFlipW:
    r"""CharClassFlipW flips \w and \W."""

    def test_lower_to_upper(self) -> None:
        r"""\ w becomes \W."""
        assert (
            mutate("re.search(r'\\w+', s)\n", "CharClassFlipW")
            == "re.search(r'\\W+', s)\n"
        )

    def test_upper_to_lower(self) -> None:
        r"""\W becomes \w."""
        assert (
            mutate("re.search(r'\\W+', s)\n", "CharClassFlipW")
            == "re.search(r'\\w+', s)\n"
        )

    def test_inside_char_class(self) -> None:
        r"""\w inside a character class is also flipped."""
        assert (
            mutate("re.search(r'[\\w]', s)\n", "CharClassFlipW")
            == "re.search(r'[\\W]', s)\n"
        )

    def test_char_s_not_affected(self) -> None:
        r"""\s is not affected by the W family."""
        assert mutate("re.search(r'\\s+', s)\n", "CharClassFlipW") is None

    def test_multiple_w(self) -> None:
        r"""Multiple \w occurrences are separate mutations."""
        code = "re.search(r'\\w\\W', s)\n"
        assert mutate(code, "CharClassFlipW", 0) == "re.search(r'\\W\\W', s)\n"
        assert mutate(code, "CharClassFlipW", 1) == "re.search(r'\\w\\w', s)\n"


class TestCharClassFlipS:
    r"""CharClassFlipS flips \s and \S."""

    def test_lower_to_upper(self) -> None:
        r"""\s becomes \S."""
        assert (
            mutate("re.search(r'\\s+', s)\n", "CharClassFlipS")
            == "re.search(r'\\S+', s)\n"
        )

    def test_upper_to_lower(self) -> None:
        r"""\S becomes \s."""
        assert (
            mutate("re.search(r'\\S+', s)\n", "CharClassFlipS")
            == "re.search(r'\\s+', s)\n"
        )


class TestCharClassFlipD:
    r"""CharClassFlipD flips \d and \D."""

    def test_lower_to_upper(self) -> None:
        r"""\d becomes \D."""
        assert (
            mutate("re.search(r'\\d+', s)\n", "CharClassFlipD")
            == "re.search(r'\\D+', s)\n"
        )

    def test_upper_to_lower(self) -> None:
        r"""\D becomes \d."""
        assert (
            mutate("re.search(r'\\D+', s)\n", "CharClassFlipD")
            == "re.search(r'\\d+', s)\n"
        )


class TestCharClassFlipB:
    r"""CharClassFlipB flips \b and \B."""

    def test_lower_to_upper(self) -> None:
        r"""\b becomes \B."""
        assert mutate("re.search(r'\\bword\\b', s)\n", "CharClassFlipB") == (
            "re.search(r'\\Bword\\b', s)\n"
        )

    def test_upper_to_lower(self) -> None:
        r"""\B becomes \b."""
        assert (
            mutate("re.search(r'\\B', s)\n", "CharClassFlipB")
            == "re.search(r'\\b', s)\n"
        )


class TestCustomClassNegate:
    """CustomClassNegate adds or removes ^ after [."""

    def test_add_negation(self) -> None:
        """[abc] becomes [^abc]."""
        assert mutate("re.search(r'[abc]', s)\n", "CustomClassNegate") == (
            "re.search(r'[^abc]', s)\n"
        )

    def test_remove_negation(self) -> None:
        """[^abc] becomes [abc]."""
        assert mutate("re.search(r'[^abc]', s)\n", "CustomClassNegate") == (
            "re.search(r'[abc]', s)\n"
        )

    def test_no_char_class_not_targeted(self) -> None:
        """A pattern without character classes is not targeted."""
        assert mutate("re.search(r'abc', s)\n", "CustomClassNegate") is None


class TestAnchorDrop:
    r"""AnchorDrop removes leading ^ or \A and trailing $ or \Z."""

    def test_drop_leading_caret(self) -> None:
        """Leading ^ is removed."""
        assert mutate("re.search(r'^foo', s)\n", "AnchorDrop") == (
            "re.search(r'foo', s)\n"
        )

    def test_drop_trailing_dollar(self) -> None:
        """Trailing $ is removed."""
        assert mutate("re.search(r'foo$', s)\n", "AnchorDrop") == (
            "re.search(r'foo', s)\n"
        )

    def test_drop_backslash_a(self) -> None:
        r"""Leading \A is removed."""
        assert mutate("re.search(r'\\Afoo', s)\n", "AnchorDrop") == (
            "re.search(r'foo', s)\n"
        )

    def test_drop_backslash_z(self) -> None:
        r"""Trailing \Z is removed."""
        assert mutate("re.search(r'foo\\Z', s)\n", "AnchorDrop") == (
            "re.search(r'foo', s)\n"
        )

    def test_leading_and_trailing(self) -> None:
        """Both anchors in the same pattern are separate mutations."""
        code = "re.search(r'^foo$', s)\n"
        assert mutate(code, "AnchorDrop", 0) == "re.search(r'foo$', s)\n"
        assert mutate(code, "AnchorDrop", 1) == "re.search(r'^foo', s)\n"

    def test_no_anchor_not_targeted(self) -> None:
        """A pattern without anchors is not targeted."""
        assert mutate("re.search(r'foo', s)\n", "AnchorDrop") is None

    def test_caret_inside_char_class_not_targeted(self) -> None:
        """A ^ inside a character class (negation) is not an anchor."""
        assert mutate("re.search(r'[^abc]', s)\n", "AnchorDrop") is None


class TestAlternationDrop:
    """AlternationDrop drops one alternative from a top-level | expression."""

    def test_drop_first_alternative(self) -> None:
        """First alternative is dropped (occurrence 0)."""
        assert mutate("re.search(r'foo|bar', s)\n", "AlternationDrop", 0) == (
            "re.search(r'bar', s)\n"
        )

    def test_drop_second_alternative(self) -> None:
        """Second alternative is dropped (occurrence 1)."""
        assert mutate("re.search(r'foo|bar', s)\n", "AlternationDrop", 1) == (
            "re.search(r'foo', s)\n"
        )

    def test_three_alternatives(self) -> None:
        """Three alternatives produce three mutations."""
        code = "re.search(r'a|b|c', s)\n"
        assert mutate(code, "AlternationDrop", 0) == "re.search(r'b|c', s)\n"
        assert mutate(code, "AlternationDrop", 1) == "re.search(r'a|c', s)\n"
        assert mutate(code, "AlternationDrop", 2) == "re.search(r'a|b', s)\n"

    def test_pattern_with_escape_sequences(self) -> None:
        """Escape sequences in an alternation pattern are correctly skipped."""
        code = "re.search(r'\\d+|\\w+', s)\n"
        assert mutate(code, "AlternationDrop", 0) == "re.search(r'\\w+', s)\n"
        assert mutate(code, "AlternationDrop", 1) == "re.search(r'\\d+', s)\n"

    def test_no_alternation_not_targeted(self) -> None:
        """A pattern without | is not targeted."""
        assert mutate("re.search(r'foo', s)\n", "AlternationDrop") is None

    def test_alternation_inside_char_class_not_targeted(self) -> None:
        """| inside a character class is not an alternation operator."""
        assert mutate("re.search(r'[a|b]', s)\n", "AlternationDrop") is None


class TestGroupTypeSwap:
    """GroupTypeSwap swaps capturing (...) and non-capturing (?:...) groups."""

    def test_capturing_to_noncapturing(self) -> None:
        """Capturing group becomes non-capturing."""
        assert mutate("re.search(r'(foo)', s)\n", "GroupTypeSwap") == (
            "re.search(r'(?:foo)', s)\n"
        )

    def test_noncapturing_to_capturing(self) -> None:
        """Non-capturing group becomes capturing."""
        assert mutate("re.search(r'(?:foo)', s)\n", "GroupTypeSwap") == (
            "re.search(r'(foo)', s)\n"
        )

    def test_special_groups_not_targeted(self) -> None:
        """Lookahead and other special groups are not targeted."""
        assert mutate("re.search(r'(?=foo)', s)\n", "GroupTypeSwap") is None

    def test_multiple_groups(self) -> None:
        """Multiple groups produce multiple mutations."""
        code = "re.search(r'(a)(b)', s)\n"
        assert mutate(code, "GroupTypeSwap", 0) == "re.search(r'(?:a)(b)', s)\n"
        assert mutate(code, "GroupTypeSwap", 1) == "re.search(r'(a)(?:b)', s)\n"

    def test_no_group_not_targeted(self) -> None:
        """A pattern without groups is not targeted."""
        assert mutate("re.search(r'foo', s)\n", "GroupTypeSwap") is None


class TestNonRawStringSupport:
    """Non-raw string literals are also mutated."""

    def test_nonraw_quantifier(self) -> None:
        """Non-raw string with quantifier is mutated."""
        assert (
            mutate("re.search('a*', s)\n", "QuantifierStarPlus")
            == "re.search('a+', s)\n"
        )

    def test_nonraw_char_class_flip(self) -> None:
        r"""Non-raw string with \\w (doubled backslash in source) is mutated."""
        assert (
            mutate("re.search('\\\\w+', s)\n", "CharClassFlipW")
            == "re.search('\\\\W+', s)\n"
        )

    def test_nonraw_doubled_backslash_nonmatching_not_mutated(self) -> None:
        """Doubled backslash not followed by the target letter produces no mutation."""
        assert mutate("re.search('\\\\d+', s)\n", "CharClassFlipW") is None


class TestPatternScannerEdgeCases:
    """Edge cases in the pattern scanner for various families."""

    def test_escape_before_char_class(self) -> None:
        """An escape sequence before a char class is not mistaken for a class open."""
        assert mutate("re.search(r'\\.[abc]', s)\n", "CustomClassNegate") == (
            "re.search(r'\\.[^abc]', s)\n"
        )

    def test_alternation_with_nested_groups(self) -> None:
        """Pipes inside groups are not top-level alternations."""
        code = "re.search(r'(a)|(b)', s)\n"
        assert mutate(code, "AlternationDrop", 0) == "re.search(r'(b)', s)\n"
        assert mutate(code, "AlternationDrop", 1) == "re.search(r'(a)', s)\n"

    def test_group_with_escape_prefix(self) -> None:
        """An escape sequence before a group does not confuse the group scanner."""
        assert mutate("re.search(r'\\w+(foo)', s)\n", "GroupTypeSwap") == (
            "re.search(r'\\w+(?:foo)', s)\n"
        )

    def test_group_with_char_class_prefix(self) -> None:
        """A character class before a group does not confuse the group scanner."""
        assert mutate("re.search(r'[abc](foo)', s)\n", "GroupTypeSwap") == (
            "re.search(r'[abc](?:foo)', s)\n"
        )


class TestPreservesQuoteStyle:
    """The original quote style and prefix are preserved after mutation."""

    def test_double_quoted(self) -> None:
        """Double-quoted strings stay double-quoted."""
        assert (
            mutate('re.search(r"a*", s)\n', "QuantifierStarPlus")
            == 're.search(r"a+", s)\n'
        )

    def test_single_quoted(self) -> None:
        """Single-quoted strings stay single-quoted."""
        assert (
            mutate("re.search(r'a*', s)\n", "QuantifierStarPlus")
            == "re.search(r'a+', s)\n"
        )


class TestExamples:
    """The examples() method on each generated class is valid and reproducible."""

    def test_examples_are_valid(self) -> None:
        """Each example produces the expected mutant at the stated occurrence."""
        ops = _generate_all_regex_ops()
        for name, op_class in ops.items():
            for ex in op_class.examples():  # type: ignore[attr-defined]
                result = mutate_code(ex.pre_mutation_code, op_class(), ex.occurrence)
                assert result == ex.post_mutation_code, f"{name}: {ex}"


class TestProviderRegistration:
    """All MutateRegexLiteral operators are accessible through OperatorProvider."""

    def test_all_families_in_provider(self) -> None:
        """Each family class is registered in the provider."""
        provider = OperatorProvider()
        for family in _RE_FAMILIES:
            assert f"MutateRegexLiteral_{family}" in list(provider)

    def test_generated_dict_has_all_families(self) -> None:
        """_generate_all_regex_ops returns one entry per family."""
        ops = _generate_all_regex_ops()
        for family in _RE_FAMILIES:
            assert f"MutateRegexLiteral_{family}" in ops
