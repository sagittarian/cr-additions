"""
Property-based tests for cr_additions.filters.line_ranges.

These complement the example-based tests in ``test_line_ranges.py`` by
exercising the parsing and matching functions over a wide, generated input
space, checking the algebraic properties (round-trips, idempotence, interval
and containment invariants) that hold for every valid input rather than only
the hand-picked cases.
"""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cr_additions.filters.line_ranges import (
    LineRangeSpec,
    _module_path_matches,
    _normalize_module_path,
    _parse_source_line_range,
    _SourceLineRange,
    filter_line_ranges,
    is_in_line_range,
    parse_line_range_spec,
)
from tests.filters.conftest import FakeWorkDB, make_item, make_mutation

_MAX_LINE = 1_000_000
"""Upper bound for generated line numbers, large enough to vary widely."""


def source_line_ranges() -> st.SearchStrategy[tuple[int, int]]:
    """Generate ``(start, end)`` line-number pairs with ``1 <= start <= end``."""
    return st.integers(min_value=1, max_value=_MAX_LINE).flatmap(
        lambda start: st.integers(min_value=start, max_value=_MAX_LINE).map(
            lambda end: (start, end)
        )
    )


def relative_module_paths() -> st.SearchStrategy[str]:
    """
    Generate forward-slash module paths that are stable under normalization.

    Segments are drawn from a conservative alphabet so the result never
    contains a colon, whitespace, backslash, ``.``/``..`` segment, or duplicate
    or trailing slash. This keeps both ``Path`` normalization and the
    colon-delimited spec parser predictable.
    """
    segment = st.text(
        alphabet="abcdefghijklmnopqrstuvwxyz0123456789_",
        min_size=1,
        max_size=8,
    )
    return st.lists(segment, min_size=1, max_size=4).map("/".join)


def line_range_tokens() -> st.SearchStrategy[tuple[str, _SourceLineRange]]:
    """Generate a raw range token paired with the range it should parse to."""
    singles = st.integers(min_value=1, max_value=_MAX_LINE).map(
        lambda n: (str(n), _SourceLineRange(start=n, end=n))
    )
    spans = source_line_ranges().map(
        lambda pair: (
            f"{pair[0]}-{pair[1]}",
            _SourceLineRange(start=pair[0], end=pair[1]),
        )
    )
    return st.one_of(singles, spans)


class TestParseSourceLineRangeProperties:
    """Properties of _parse_source_line_range."""

    @given(pair=source_line_ranges())
    def test_parses_inclusive_range(self, pair: tuple[int, int]) -> None:
        """Parse ``START-END`` back into the range it spells out."""
        start, end = pair
        assert _parse_source_line_range(f"{start}-{end}") == _SourceLineRange(
            start=start, end=end
        )

    @given(line=st.integers(min_value=1, max_value=_MAX_LINE))
    def test_parses_single_line(self, line: int) -> None:
        """Parse a bare line number into a single-line range."""
        assert _parse_source_line_range(str(line)) == _SourceLineRange(
            start=line, end=line
        )

    @given(line=st.integers(max_value=0))
    def test_rejects_non_positive_line(self, line: int) -> None:
        """Reject any line number below 1."""
        with pytest.raises(ValueError, match="positive"):
            _parse_source_line_range(str(line))

    @given(
        pair=st.integers(min_value=2, max_value=_MAX_LINE).flatmap(
            lambda end: st.integers(min_value=end + 1, max_value=_MAX_LINE + 1).map(
                lambda start: (start, end)
            )
        )
    )
    def test_rejects_reversed_range(self, pair: tuple[int, int]) -> None:
        """Reject a range whose end precedes its start."""
        start, end = pair
        with pytest.raises(ValueError, match="greater than or equal"):
            _parse_source_line_range(f"{start}-{end}")


class TestSourceLineRangeContainsProperties:
    """Properties of _SourceLineRange.contains."""

    @given(pair=source_line_ranges(), line=st.integers())
    def test_contains_matches_interval_definition(
        self, pair: tuple[int, int], line: int
    ) -> None:
        """Include exactly the lines within the inclusive interval."""
        start, end = pair
        source_line_range = _SourceLineRange(start=start, end=end)

        assert source_line_range.contains(line) == (start <= line <= end)


class TestNormalizeModulePathProperties:
    """Properties of _normalize_module_path."""

    @given(module_path=relative_module_paths())
    def test_is_idempotent(self, module_path: str) -> None:
        """Re-normalizing an already-normalized path is a no-op."""
        once = _normalize_module_path(module_path)

        assert _normalize_module_path(once) == once

    @given(module_path=relative_module_paths())
    def test_produces_forward_slash_relative_path(self, module_path: str) -> None:
        """Strip any ``./`` prefix and use forward slashes only."""
        normalized = _normalize_module_path(f"./{module_path}")

        assert not normalized.startswith("./")
        assert "\\" not in normalized


class TestModulePathMatchesProperties:
    """Properties of _module_path_matches."""

    @given(spec_path=relative_module_paths())
    def test_exact_path_matches(self, spec_path: str) -> None:
        """A spec matches the identical module path."""
        assert _module_path_matches(spec_path, Path(spec_path))

    @given(prefix=relative_module_paths(), spec_path=relative_module_paths())
    def test_segment_suffix_matches(self, prefix: str, spec_path: str) -> None:
        """A spec matches any module path that has it as a segment suffix."""
        assert _module_path_matches(spec_path, Path(f"{prefix}/{spec_path}"))

    @given(spec_path=relative_module_paths())
    def test_partial_segment_does_not_match(self, spec_path: str) -> None:
        """A spec glued onto a longer leading segment is not a match."""
        assert not _module_path_matches(spec_path, Path(f"x{spec_path}"))


class TestParseLineRangeSpecProperties:
    """Properties of parse_line_range_spec."""

    @given(
        module_path=relative_module_paths(),
        tokens=st.lists(line_range_tokens(), min_size=1, max_size=5),
    )
    def test_round_trips_file_and_ranges(
        self, module_path: str, tokens: list[tuple[str, _SourceLineRange]]
    ) -> None:
        """Parse a ``FILE:RANGES`` string back into its file path and ranges."""
        raw_ranges = ",".join(raw for raw, _ in tokens)
        spec = parse_line_range_spec(f"{module_path}:{raw_ranges}")

        assert spec.module_path == module_path
        assert spec.ranges == tuple(expected for _, expected in tokens)


class TestIsInLineRangeProperties:
    """Properties of is_in_line_range."""

    @given(
        module_path=relative_module_paths(),
        line=st.integers(min_value=1, max_value=_MAX_LINE),
    )
    def test_empty_specs_never_match(self, module_path: str, line: int) -> None:
        """No location matches when there are no specs at all."""
        assert not is_in_line_range(Path(module_path), line, ())

    @given(
        module_path=relative_module_paths(),
        pair=source_line_ranges(),
        line=st.integers(min_value=1, max_value=_MAX_LINE),
    )
    def test_spec_covering_location_matches(
        self, module_path: str, pair: tuple[int, int], line: int
    ) -> None:
        """A spec whose path and a range cover the location reports a match."""
        start, end = pair
        covering = _SourceLineRange(start=min(start, line), end=max(end, line))
        spec = LineRangeSpec(module_path=module_path, ranges=(covering,))

        assert is_in_line_range(Path(module_path), line, (spec,))

    @given(
        module_path=relative_module_paths(),
        line=st.integers(min_value=1, max_value=_MAX_LINE),
        specs_data=st.lists(
            st.tuples(relative_module_paths(), source_line_ranges()), max_size=4
        ),
    )
    def test_equivalent_to_any_spec_match(
        self,
        module_path: str,
        line: int,
        specs_data: list[tuple[str, tuple[int, int]]],
    ) -> None:
        """Match exactly when at least one spec matches the path and line."""
        specs = tuple(
            LineRangeSpec(
                module_path=path,
                ranges=(_SourceLineRange(start=pair[0], end=pair[1]),),
            )
            for path, pair in specs_data
        )
        path = Path(module_path)

        assert is_in_line_range(path, line, specs) == any(
            spec.matches(path, line) for spec in specs
        )


class TestFilterLineRangesProperties:
    """Properties of filter_line_ranges."""

    @given(
        module_path=relative_module_paths(),
        line=st.integers(min_value=1, max_value=_MAX_LINE),
        specs_data=st.lists(
            st.tuples(relative_module_paths(), source_line_ranges()), max_size=4
        ),
    )
    def test_keeps_mutation_when_file_matches_no_spec(
        self,
        module_path: str,
        line: int,
        specs_data: list[tuple[str, tuple[int, int]]],
    ) -> None:
        """A mutation whose file matches no spec path is never skipped."""
        path = Path(module_path)
        specs = tuple(
            LineRangeSpec(
                module_path=spec_path,
                ranges=(_SourceLineRange(start=pair[0], end=pair[1]),),
            )
            for spec_path, pair in specs_data
            if not _module_path_matches(spec_path, path)
        )
        db = FakeWorkDB([make_item(make_mutation(module_path, line))])

        filter_line_ranges(db, specs)

        assert db.results == {}
