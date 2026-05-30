"""
Property-based tests for the offset functions in cr_additions.utils.spor.

``_file_line_char_offsets`` and ``_position_to_char_offset`` translate between
``(line, column)`` positions and Unicode code-point offsets. Their correctness
rests on invariants -- monotonic, clamped offsets that stay in character space
-- that hold for arbitrary source text, which generated input exercises far
more thoroughly than fixed examples.
"""

from itertools import pairwise
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from cr_additions.utils.spor import (
    _file_line_char_offsets,
    _position_to_char_offset,
    _read_file_text,
)

_MAX_COLUMN = 10_000
"""Upper bound for generated column offsets, well past any realistic line."""

# ``tmp_path`` is a function-scoped fixture reused across all generated examples
# in a test; that is intentional here since each example rewrites the file and
# clears the offset caches first, so suppress Hypothesis's fixture-reuse check.
reuses_tmp_path = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])


def source_texts() -> st.SearchStrategy[str]:
    r"""
    Generate arbitrary source text excluding carriage returns.

    ``Path.read_text`` applies universal-newline translation, so a ``"\r"`` in
    the written text would not survive the round trip and would desync the
    generated string from what the functions under test actually read. Excluding
    it keeps the generated text and the read text identical while still covering
    newlines and non-ASCII code points.
    """
    return st.text(alphabet=st.characters(codec="utf-8", exclude_characters="\r"))


def write_source(module_path: Path, text: str) -> None:
    """Write ``text`` to ``module_path`` after clearing the offset caches."""
    _read_file_text.cache_clear()
    _file_line_char_offsets.cache_clear()
    module_path.write_text(text, encoding="utf-8")


def line_end_offset(offsets: tuple[int, ...], line: int, text_length: int) -> int:
    """Return the exclusive end offset of 1-based ``line`` within the text."""
    return offsets[line] if line < len(offsets) else text_length


class TestFileLineCharOffsetsProperties:
    """Properties of _file_line_char_offsets."""

    @given(text=source_texts())
    @reuses_tmp_path
    def test_offsets_form_valid_line_index(self, tmp_path: Path, text: str) -> None:
        """Produce strictly increasing in-bounds offsets, one per line."""
        module_path = tmp_path / "module.py"
        write_source(module_path, text)

        offsets = _file_line_char_offsets(module_path)

        assert offsets[0] == 0
        assert len(offsets) == text.count("\n") + 1
        assert all(earlier < later for earlier, later in pairwise(offsets))
        assert all(0 <= offset <= len(text) for offset in offsets)

    @given(text=source_texts())
    @reuses_tmp_path
    def test_each_line_start_follows_a_newline(self, tmp_path: Path, text: str) -> None:
        """Every line after the first starts immediately after a newline."""
        module_path = tmp_path / "module.py"
        write_source(module_path, text)

        offsets = _file_line_char_offsets(module_path)

        assert all(text[offset - 1] == "\n" for offset in offsets[1:])


class TestPositionToCharOffsetProperties:
    """Properties of _position_to_char_offset."""

    @given(text=source_texts(), data=st.data())
    @reuses_tmp_path
    def test_non_decreasing_in_column(
        self, tmp_path: Path, text: str, data: st.DataObject
    ) -> None:
        """A larger column never yields a smaller offset on the same line."""
        module_path = tmp_path / "module.py"
        write_source(module_path, text)
        offsets = _file_line_char_offsets(module_path)

        line = data.draw(st.integers(min_value=1, max_value=len(offsets)))
        lower = data.draw(st.integers(min_value=0, max_value=_MAX_COLUMN))
        higher = data.draw(st.integers(min_value=lower, max_value=_MAX_COLUMN))

        assert _position_to_char_offset(
            module_path, line, lower
        ) <= _position_to_char_offset(module_path, line, higher)

    @given(text=source_texts(), data=st.data())
    @reuses_tmp_path
    def test_offset_stays_within_line(
        self, tmp_path: Path, text: str, data: st.DataObject
    ) -> None:
        """An offset never crosses past the end of its own line."""
        module_path = tmp_path / "module.py"
        write_source(module_path, text)
        offsets = _file_line_char_offsets(module_path)

        line = data.draw(st.integers(min_value=1, max_value=len(offsets)))
        column = data.draw(st.integers(min_value=0, max_value=_MAX_COLUMN))

        assert _position_to_char_offset(module_path, line, column) <= line_end_offset(
            offsets, line, len(text)
        )

    @given(text=source_texts(), data=st.data())
    @reuses_tmp_path
    def test_within_line_round_trip(
        self, tmp_path: Path, text: str, data: st.DataObject
    ) -> None:
        """A column inside a line maps to that exact offset from the line start."""
        module_path = tmp_path / "module.py"
        write_source(module_path, text)
        offsets = _file_line_char_offsets(module_path)

        line_index = data.draw(st.integers(min_value=0, max_value=len(offsets) - 1))
        line = line_index + 1
        line_start = offsets[line_index]
        line_end = line_end_offset(offsets, line, len(text))
        column = data.draw(st.integers(min_value=0, max_value=line_end - line_start))

        assert (
            _position_to_char_offset(module_path, line, column) == line_start + column
        )

    @given(text=source_texts(), data=st.data())
    @reuses_tmp_path
    def test_out_of_range_line_clamps_to_end_of_file(
        self, tmp_path: Path, text: str, data: st.DataObject
    ) -> None:
        """A line past the last line maps to the end-of-file offset."""
        module_path = tmp_path / "module.py"
        write_source(module_path, text)
        offsets = _file_line_char_offsets(module_path)

        line = data.draw(
            st.integers(min_value=len(offsets) + 1, max_value=len(offsets) + 50)
        )
        column = data.draw(st.integers(min_value=0, max_value=_MAX_COLUMN))

        assert _position_to_char_offset(module_path, line, column) == len(text)
