"""Tests for the DropNoOpMethodCall operator."""

from cosmic_ray.mutating import mutate_code

from cr_additions.operators.drop_no_op_method_call import DropNoOpMethodCall
from cr_additions.operators.provider import OperatorProvider


def mutate(code: str, occurrence: int = 0) -> str | None:
    """Apply DropNoOpMethodCall to code at the given occurrence."""
    return mutate_code(code, DropNoOpMethodCall(), occurrence)  # type: ignore[no-any-return]


class TestNoMutation:
    """Cases where DropNoOpMethodCall produces no mutation."""

    def test_non_allowlist_method(self) -> None:
        """A method not in the allowlist is not dropped."""
        assert mutate("lst.append(x)\n") is None

    def test_method_with_args(self) -> None:
        """An allowlist method called with arguments is not dropped."""
        assert mutate("s.strip(chars)\n") is None

    def test_attribute_only(self) -> None:
        """An attribute access without a call is not dropped."""
        assert mutate("x.sort\n") is None


class TestDropStatementForm:
    """When a no-op method is called as a statement, the statement is dropped."""

    def test_sort_statement(self) -> None:
        """lst.sort() used as a statement is dropped."""
        assert mutate("lst.sort()\n") == ""

    def test_reverse_statement(self) -> None:
        """lst.reverse() used as a statement is dropped."""
        assert mutate("lst.reverse()\n") == ""

    def test_strip_statement(self) -> None:
        """s.strip() used as a statement is dropped."""
        assert mutate("s.strip()\n") == ""

    def test_only_stmt_in_block_becomes_pass(self) -> None:
        """A no-op method call that is the only statement becomes pass."""
        code = "if x:\n    lst.sort()\n"
        assert mutate(code) == "if x:\n    pass\n"

    def test_preserves_other_stmts(self) -> None:
        """Other statements in the function body are preserved."""
        code = "def foo():\n    lst.sort()\n    return lst\n"
        assert mutate(code) == "def foo():\n    return lst\n"


class TestDropValueForm:
    """When used as a value, the call is replaced with the receiver."""

    def test_strip_in_assignment(self) -> None:
        """X = s.strip() → x = s."""
        assert mutate("x = s.strip()\n") == "x = s\n"

    def test_lower_in_assignment(self) -> None:
        """X = s.lower() → x = s."""
        assert mutate("x = s.lower()\n") == "x = s\n"

    def test_copy_in_assignment(self) -> None:
        """X = lst.copy() → x = lst."""
        assert mutate("x = lst.copy()\n") == "x = lst\n"

    def test_chained_receiver(self) -> None:
        """X = obj.attr.strip() → x = obj.attr."""
        assert mutate("x = obj.attr.strip()\n") == "x = obj.attr\n"


class TestAllowList:
    """All allowlisted method names are targeted."""

    def test_sort(self) -> None:
        """sort() is in the allowlist."""
        assert mutate("lst.sort()\n") == ""

    def test_reverse(self) -> None:
        """reverse() is in the allowlist."""
        assert mutate("lst.reverse()\n") == ""

    def test_strip(self) -> None:
        """strip() is in the allowlist."""
        assert mutate("s.strip()\n") == ""

    def test_lstrip(self) -> None:
        """lstrip() is in the allowlist."""
        assert mutate("s.lstrip()\n") == ""

    def test_rstrip(self) -> None:
        """rstrip() is in the allowlist."""
        assert mutate("s.rstrip()\n") == ""

    def test_copy(self) -> None:
        """copy() is in the allowlist."""
        assert mutate("x.copy()\n") == ""

    def test_lower(self) -> None:
        """lower() is in the allowlist."""
        assert mutate("s.lower()\n") == ""

    def test_upper(self) -> None:
        """upper() is in the allowlist."""
        assert mutate("s.upper()\n") == ""

    def test_casefold(self) -> None:
        """casefold() is in the allowlist."""
        assert mutate("s.casefold()\n") == ""

    def test_title(self) -> None:
        """title() is in the allowlist."""
        assert mutate("s.title()\n") == ""


class TestProviderRegistration:
    """DropNoOpMethodCall is accessible through the OperatorProvider."""

    def test_in_provider(self) -> None:
        """The provider lists DropNoOpMethodCall."""
        assert "DropNoOpMethodCall" in list(OperatorProvider())

    def test_provider_returns_class(self) -> None:
        """Indexing the provider returns the DropNoOpMethodCall class."""
        assert OperatorProvider()["DropNoOpMethodCall"] is DropNoOpMethodCall
