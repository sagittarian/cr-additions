"""Tests for cr_additions.filters.log_calls."""

from collections.abc import Callable
from pathlib import Path

import pytest

from cr_additions.filters.log_calls import (
    _is_valid_log_method_trailer,
    filter_logging,
    is_in_log_only_if_branch,
    is_inside_log_call,
    is_logging_mutation,
)
from cr_additions.utils.parso import ParsoNode, parse_module
from tests.filters.conftest import (
    FakeWorkDB,
    assert_not_skipped,
    assert_skipped,
    make_item,
    make_mutation,
)


@pytest.fixture
def module_file(tmp_path: Path) -> Callable[[str], Path]:
    """Write source to ``tmp_path/m.py`` and return the path."""

    def _write(source: str) -> Path:
        """Write source to the module path for this test invocation."""
        p = tmp_path / "m.py"
        p.write_text(source)
        return p

    return _write


class TestIsInsideLogCall:
    """Tests for is_inside_log_call."""

    @pytest.mark.parametrize(
        ("source", "col", "expected"),
        [
            pytest.param(
                'log.debug("hello %s", x)\n', 14, True, id="inside_log_debug_arg"
            ),
            pytest.param('_logger.info("msg")\n', 13, True, id="inside__logger_arg"),
            pytest.param(
                'LOGGING.error("msg")\n',
                15,
                True,
                id="inside_uppercase_logging_arg",
            ),
            pytest.param('logger.info("msg")\n', 12, True, id="inside_logger_info_arg"),
            pytest.param(
                'catalog.info("msg")\n',
                13,
                False,
                id="catalog_is_not_log_receiver",
            ),
            pytest.param('blog.warning("msg")\n', 14, False, id="blog_is_not_logger"),
            pytest.param('mylog.error("msg")\n', 13, False, id="mylog_is_not_logger"),
            pytest.param('print("hello")\n', 6, False, id="non_log_call"),
            pytest.param(
                'self._log.warning("bad")\n', 18, True, id="inside_self_log_call"
            ),
            pytest.param(
                'log.debug("x")\n', 0, False, id="receiver_name_not_inside_arg"
            ),
            pytest.param('log.flush("x")\n', 10, False, id="non_log_method"),
            pytest.param("x = obj.value\n", 4, False, id="attribute_access_not_a_call"),
            pytest.param("debug('msg')\n", 6, False, id="plain_function_call_not_log"),
            pytest.param(
                "my_log.child.debug('a')\n",
                20,
                False,
                id="intermediate_log_segment_not_matched",
            ),
        ],
    )
    def test_position_detection(
        self,
        module_file: Callable[[str], Path],
        source: str,
        col: int,
        *,
        expected: bool,
    ) -> None:
        """Returns True only when the position is inside a log-call argument."""
        src = module_file(source)
        assert is_inside_log_call(src, 1, col) == expected


class TestIsValidLogMethodTrailer:
    """Tests for _is_valid_log_method_trailer."""

    @pytest.fixture
    def get_second_trailer(self, tmp_path: Path) -> Callable[[str], ParsoNode]:
        """Return a helper that extracts the method-trailer from an expression node."""

        def _extract(source: str) -> ParsoNode:
            """Extract the method-trailer node from the given source string."""
            p = tmp_path / "m.py"
            p.write_text(source)
            tree = parse_module(p)
            leaf = tree.get_leaf_for_position((1, 0))
            node = leaf
            while node is not None:
                if node.type in ("power", "atom_expr"):
                    return node.children[1]
                node = node.parent
            raise AssertionError("no power/atom_expr found")

        return _extract

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            pytest.param("log.debug('x')\n", True, id="dot_log_method"),
            pytest.param("log.flush('x')\n", False, id="dot_non_log_method"),
            pytest.param("foo('x')\n", False, id="call_trailer_not_dot_access"),
        ],
    )
    def test_method_trailer_validity(
        self,
        get_second_trailer: Callable[[str], ParsoNode],
        source: str,
        *,
        expected: bool,
    ) -> None:
        """Returns True only for dot-access trailers naming a log-level method."""
        trailer = get_second_trailer(source)
        assert _is_valid_log_method_trailer(trailer) == expected

    def test_non_trailer_node_returns_false(self, tmp_path: Path) -> None:
        """A leaf node that is not a trailer node returns False."""
        p = tmp_path / "n.py"
        p.write_text("x = 1\n")
        tree = parse_module(p)
        name_leaf = tree.get_leaf_for_position((1, 0))
        assert name_leaf is not None
        assert not _is_valid_log_method_trailer(name_leaf)


class TestIsInLogOnlyIfBranch:
    """Tests for is_in_log_only_if_branch."""

    @pytest.mark.parametrize(
        ("source", "line", "col", "expected"),
        [
            pytest.param(
                "if x > 0:\n    log.debug('hi')\n",
                1,
                3,
                True,
                id="if_with_log_only_body",
            ),
            pytest.param(
                "if x > 0:\n    do_something()\n",
                1,
                3,
                False,
                id="if_with_non_log_body",
            ),
            pytest.param(
                "if y:\n    do_work()\nelif x > 0:\n    log.debug('hi')\n",
                3,
                5,
                True,
                id="elif_with_log_only_remaining",
            ),
            pytest.param(
                "if x:\n    log.debug('a')\nelse:\n    do_work()\n",
                1,
                3,
                False,
                id="if_with_mixed_branches",
            ),
            pytest.param(
                "if x:\n    log.debug('a')\n",
                2,
                4,
                False,
                id="inside_if_body_not_condition",
            ),
            pytest.param("x = 1\n", 999, 999, False, id="position_out_of_range"),
            pytest.param("if x: log.debug('a')\n", 1, 3, True, id="inline_if_log_only"),
            pytest.param("if x: do_work()\n", 1, 3, False, id="inline_if_non_log"),
            pytest.param(
                "if x:\n    log.debug('a')\nelse:\n    log.debug('b')\n",
                4,
                4,
                False,
                id="else_body_not_a_condition",
            ),
            pytest.param(
                "if x:\n    log.debug('a')\n    do_work()\n",
                1,
                3,
                False,
                id="if_body_with_non_log_statement",
            ),
            pytest.param("if x:\n    y\n", 1, 3, False, id="if_body_bare_name"),
            pytest.param(
                "if x:\n    log.debug\n",
                1,
                3,
                False,
                id="if_body_attr_access_without_call",
            ),
            pytest.param(
                "if x:\n    if y:\n        pass\n",
                1,
                3,
                False,
                id="if_body_with_nested_if",
            ),
            pytest.param(
                "if x:\n    a; b\n",
                1,
                3,
                False,
                id="if_body_semicolon_separated_stmts",
            ),
            pytest.param(
                "if x:\n    log.debug('a');\n",
                1,
                3,
                True,
                id="if_body_log_with_trailing_semicolon",
            ),
            pytest.param(
                "if x:\n    log.debug('a'); b\n",
                1,
                3,
                False,
                id="if_body_log_then_expr_via_semicolon",
            ),
        ],
    )
    def test_branch_condition_detection(
        self,
        module_file: Callable[[str], Path],
        source: str,
        line: int,
        col: int,
        *,
        expected: bool,
    ) -> None:
        """Returns True when the position is in a log-only if/elif condition."""
        src = module_file(source)
        assert is_in_log_only_if_branch(src, line, col) == expected


class TestIsLoggingMutation:
    """Tests for is_logging_mutation."""

    @pytest.mark.parametrize(
        ("source", "line", "col", "expected"),
        [
            pytest.param('log.debug("x")\n', 1, 10, True, id="inside_log_call_arg"),
            pytest.param(
                "if x:\n    log.info('a')\n",
                1,
                3,
                True,
                id="log_only_if_condition",
            ),
            pytest.param("x = 1 + 2\n", 1, 4, False, id="regular_code"),
        ],
    )
    def test_detects_logging_mutations(
        self,
        module_file: Callable[[str], Path],
        source: str,
        line: int,
        col: int,
        *,
        expected: bool,
    ) -> None:
        """Returns True when the mutation's only observable effect is on logging."""
        src = module_file(source)
        assert is_logging_mutation(src, line, col) == expected


class TestFilterLogging:
    """Tests for filter_logging."""

    def test_skips_log_call_mutation(self, module_file: Callable[[str], Path]) -> None:
        """Mutation inside a log call is skipped."""
        src = module_file('log.debug("x %s", val)\n')
        item = make_item(make_mutation(str(src), 1, start_col=10))
        db = FakeWorkDB([item])

        filter_logging(db)

        assert_skipped(db)

    def test_keeps_non_log_mutation(self, module_file: Callable[[str], Path]) -> None:
        """Mutation outside a log call is kept."""
        src = module_file("x = a + b\n")
        item = make_item(make_mutation(str(src), 1, start_col=4))
        db = FakeWorkDB([item])

        filter_logging(db)

        assert_not_skipped(db)

    def test_skips_custom_log_receiver(
        self, module_file: Callable[[str], Path]
    ) -> None:
        """A configured receiver name is treated as a log receiver."""
        src = module_file('audit_log.info("x %s", val)\n')
        item = make_item(make_mutation(str(src), 1, start_col=15))
        db = FakeWorkDB([item])

        filter_logging(db, extra_receiver_names=("audit_log",))

        assert_skipped(db)

    def test_keeps_unconfigured_custom_log_receiver(
        self, module_file: Callable[[str], Path]
    ) -> None:
        """A non-built-in receiver is kept unless it is configured."""
        src = module_file('audit_log.info("x %s", val)\n')
        item = make_item(make_mutation(str(src), 1, start_col=15))
        db = FakeWorkDB([item])

        filter_logging(db)

        assert_not_skipped(db)

    def test_custom_log_receiver_is_case_insensitive(
        self, module_file: Callable[[str], Path]
    ) -> None:
        """Configured receiver names match without regard to case."""
        src = module_file('AUDIT_LOG.info("x %s", val)\n')
        item = make_item(make_mutation(str(src), 1, start_col=15))
        db = FakeWorkDB([item])

        filter_logging(db, extra_receiver_names=("audit_log",))

        assert_skipped(db)
