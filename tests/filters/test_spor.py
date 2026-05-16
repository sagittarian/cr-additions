"""Tests for cr_additions.filters.spor."""

import json
import logging
import subprocess
from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cr_additions.filters.spor import (
    _all_no_mutate_anchors,
    _AnchorRange,
    _file_line_char_offsets,
    _no_mutate_anchors,
    _position_to_char_offset,
    filter_spor,
    is_mutation_anchored,
)
from tests.filters.conftest import (
    FakeWorkDB,
    assert_not_skipped,
    assert_skipped,
    make_item,
    make_mutation,
)


@pytest.fixture(autouse=True)
def _clear_spor_caches() -> Generator[None, None, None]:
    """
    Clear the project-wide spor anchor cache around every test.

    ``_all_no_mutate_anchors`` is cached on its empty argument list, so a
    previous test's mocked subprocess output would otherwise leak into the
    next test's lookup.
    """
    _all_no_mutate_anchors.cache_clear()
    yield
    _all_no_mutate_anchors.cache_clear()


def write(path: Path, source: str) -> Path:
    """Write ``source`` to ``path`` and return the path."""
    path.write_text(source, encoding="utf-8")
    return path


def make_spor_record(
    file_path: str,
    *,
    offset: int = 0,
    topic: str = "x",
    mutate: bool = False,
) -> dict[str, object]:
    """Build a spor record dict representing a single anchor."""
    return {
        "anchor": {
            "file_path": file_path,
            "metadata": {"mutate": mutate},
            "context": {"offset": offset, "topic": topic},
        }
    }


def patch_spor_with_records(mocker: MagicMock, records: list[object]) -> None:
    """Patch subprocess.run to emit ``records`` as spor's JSON output."""
    mock_result = MagicMock()
    mock_result.stdout = json.dumps(records)
    mocker.patch("cr_additions.filters.spor.subprocess.run", return_value=mock_result)


def patch_spor_with_json(mocker: MagicMock, output: object) -> None:
    """Patch subprocess.run to emit ``output`` as spor's decoded JSON shape."""
    mock_result = MagicMock()
    mock_result.stdout = json.dumps(output)
    mocker.patch("cr_additions.filters.spor.subprocess.run", return_value=mock_result)


def assert_malformed_spor_warning(
    caplog: pytest.LogCaptureFixture,
    expected_reason: str,
) -> None:
    """Assert that the spor filter warned about a malformed record shape."""
    assert any(
        record.levelno == logging.WARNING and expected_reason in record.message
        for record in caplog.records
    )


class TestFileLineCharOffsets:
    """Tests for _file_line_char_offsets."""

    def test_single_line(self, tmp_path: Path) -> None:
        """Single-line file has one offset at character 0."""
        src = write(tmp_path / "m.py", "hello\n")
        offsets = _file_line_char_offsets(src)
        assert offsets[0] == 0

    def test_two_lines(self, tmp_path: Path) -> None:
        """Two-line file includes a trailing offset past the final newline."""
        src = write(tmp_path / "m.py", "ab\ncd\n")
        offsets = _file_line_char_offsets(src)
        assert offsets == (0, 3, 6)

    def test_three_lines(self, tmp_path: Path) -> None:
        """Three-line file accumulates offsets correctly with trailing sentinel."""
        src = write(tmp_path / "m.py", "a\nbb\nccc\n")
        offsets = _file_line_char_offsets(src)
        assert offsets == (0, 2, 5, 9)

    def test_tab_is_not_treated_as_line_ending(self, tmp_path: Path) -> None:
        """A tab character does not trigger a new line offset entry."""
        src = write(tmp_path / "m.py", "a\tb\n")
        assert _file_line_char_offsets(src) == (0, 4)

    def test_non_ascii_uses_character_count(self, tmp_path: Path) -> None:
        """Non-ASCII characters count as one each, not as multiple UTF-8 bytes."""
        src = write(tmp_path / "m.py", "héllo\nwörld\n")
        assert _file_line_char_offsets(src) == (0, 6, 12)


class TestPositionToCharOffset:
    """Tests for _position_to_char_offset."""

    @pytest.mark.parametrize(
        ("source", "line", "col", "expected"),
        [
            pytest.param("hello\n", 1, 0, 0, id="column_0_line_1_is_char_0"),
            pytest.param("hello\n", 1, 3, 3, id="column_3_line_1_is_char_3_ascii"),
            pytest.param("ab\ncd\n", 2, 0, 3, id="line_2_starts_after_first_newline"),
            pytest.param("x\n", 999, 0, 2, id="line_past_eof_returns_file_size"),
            pytest.param("ab\ncd", 2, 0, 3, id="last_line_no_trailing_newline"),
            pytest.param("ab\ncd\n", 4, 0, 6, id="line_past_all_offsets"),
            pytest.param("ab\ncd\n", 3, 0, 6, id="line_3_of_2_line_file"),
            pytest.param("ab\ncd\nef\n", 2, 5, 6, id="col_past_line_end_clamps"),
            pytest.param("ab\ncd\nef\n", 4, 0, 9, id="line_equal_to_offset_count"),
            pytest.param("ab\ncd\n", 2, 2, 5, id="line_start_plus_prefix_chars"),
            pytest.param(
                "héllo\nwörld\n",
                2,
                3,
                9,
                id="non_ascii_columns_are_characters_not_bytes",
            ),
        ],
    )
    def test_position_maps_to_char_offset(
        self,
        tmp_path: Path,
        source: str,
        line: int,
        col: int,
        expected: int,
    ) -> None:
        """Converts a (line, column) position to the correct character offset."""
        src = write(tmp_path / "m.py", source)
        assert _position_to_char_offset(src, line, col) == expected


class TestNoMutateAnchors:
    """Tests for _no_mutate_anchors."""

    @pytest.fixture
    def src(self, tmp_path: Path) -> Path:
        """Write a minimal Python source file for the test."""
        return write(tmp_path / "m.py", "x = 1\n")

    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(FileNotFoundError, id="spor_not_on_path"),
            pytest.param(
                subprocess.CalledProcessError(1, "spor", stderr="not a repo"),
                id="spor_exits_nonzero",
            ),
            pytest.param(
                subprocess.TimeoutExpired("spor", 1.0),
                id="spor_times_out",
            ),
        ],
    )
    def test_returns_empty_when_subprocess_fails(
        self, src: Path, mocker: MagicMock, error: object
    ) -> None:
        """Returns empty tuple when the spor process cannot be started or fails."""
        mocker.patch("cr_additions.filters.spor.subprocess.run", side_effect=error)
        assert _no_mutate_anchors(src) == ()

    def test_subprocess_called_with_timeout(self, src: Path, mocker: MagicMock) -> None:
        """subprocess.run is invoked with a non-None timeout so spor cannot hang."""
        mock_run = mocker.patch(
            "cr_additions.filters.spor.subprocess.run",
            side_effect=FileNotFoundError,
        )
        _no_mutate_anchors(src)
        assert mock_run.call_args.kwargs["timeout"] is not None

    @pytest.mark.parametrize(
        "stdout",
        [
            pytest.param("not json", id="invalid_json"),
            pytest.param("", id="empty_output"),
        ],
    )
    def test_returns_empty_when_output_is_unparseable(
        self, src: Path, mocker: MagicMock, stdout: str
    ) -> None:
        """Returns empty tuple when spor output is empty or not valid JSON."""
        mock_result = MagicMock()
        mock_result.stdout = stdout
        mocker.patch(
            "cr_additions.filters.spor.subprocess.run", return_value=mock_result
        )
        assert _no_mutate_anchors(src) == ()

    def test_returns_anchor_for_no_mutate_record(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """Returns an anchor range for a record with mutate=false."""
        patch_spor_with_records(
            mocker, [make_spor_record(str(src.resolve()), offset=0, topic="x =")]
        )
        anchors = _no_mutate_anchors(src)
        assert len(anchors) == 1
        assert anchors[0] == _AnchorRange(start=0, end=3)

    def test_skips_anchor_with_mutate_true(self, src: Path, mocker: MagicMock) -> None:
        """Skips anchors whose metadata has mutate=true."""
        patch_spor_with_records(
            mocker, [make_spor_record(str(src.resolve()), mutate=True)]
        )
        assert _no_mutate_anchors(src) == ()

    @pytest.mark.parametrize(
        "wrong_path",
        [
            pytest.param("/other/file.py", id="different_path"),
            pytest.param("/zzz/other.py", id="path_sorts_after_target"),
        ],
    )
    def test_skips_anchor_for_wrong_file_path(
        self, src: Path, mocker: MagicMock, wrong_path: str
    ) -> None:
        """Skips anchors whose file_path does not resolve to the target module."""
        patch_spor_with_records(mocker, [make_spor_record(wrong_path)])
        assert _no_mutate_anchors(src) == ()

    def test_skips_record_with_non_dict_anchor(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Skips records where the anchor value is not a dict and warns."""
        patch_spor_with_records(mocker, [{"anchor": "not-a-dict"}])
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == ()
        assert_malformed_spor_warning(caplog, "anchor is not an object")

    def test_skips_anchor_with_non_dict_context(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Skips anchors where the context value is not a dict and warns."""
        record = {
            "anchor": {
                "file_path": str(src.resolve()),
                "metadata": {"mutate": False},
                "context": "not-a-dict",
            }
        }
        patch_spor_with_records(mocker, [record])
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == ()
        assert_malformed_spor_warning(caplog, "context is not an object")

    def test_skips_anchor_with_missing_offset(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Skips anchors whose context is missing an offset and warns."""
        record = {
            "anchor": {
                "file_path": str(src.resolve()),
                "metadata": {"mutate": False},
                "context": {"topic": "x"},
            }
        }
        patch_spor_with_records(mocker, [record])
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == ()
        assert_malformed_spor_warning(caplog, "offset is not an integer")

    def test_skips_anchor_with_non_dict_metadata(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Skips anchors whose metadata value is not a dict and warns."""
        record = {
            "anchor": {
                "file_path": str(src.resolve()),
                "metadata": "not-a-dict",
                "context": {"offset": 0, "topic": "x"},
            }
        }
        patch_spor_with_records(mocker, [record])
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == ()
        assert_malformed_spor_warning(caplog, "metadata is not an object")

    def test_skips_anchor_with_non_string_file_path(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Skips anchors whose file path value is not a string and warns."""
        record = {
            "anchor": {
                "file_path": 123,
                "metadata": {"mutate": False},
                "context": {"offset": 0, "topic": "x"},
            }
        }
        patch_spor_with_records(mocker, [record])
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == ()
        assert_malformed_spor_warning(caplog, "file_path is not a string")

    @pytest.mark.parametrize(
        "offset",
        [
            pytest.param("0", id="string_offset"),
            pytest.param(True, id="boolean_offset"),
        ],
    )
    def test_skips_anchor_with_invalid_offset(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
        offset: object,
    ) -> None:
        """Skips anchors whose offset is not a non-bool integer and warns."""
        record = {
            "anchor": {
                "file_path": str(src.resolve()),
                "metadata": {"mutate": False},
                "context": {"offset": offset, "topic": "x"},
            }
        }
        patch_spor_with_records(mocker, [record])
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == ()
        assert_malformed_spor_warning(caplog, "offset is not an integer")

    @pytest.mark.parametrize(
        "context",
        [
            pytest.param({"offset": 0}, id="missing_topic"),
            pytest.param({"offset": 0, "topic": 123}, id="non_string_topic"),
        ],
    )
    def test_skips_anchor_with_invalid_topic(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
        context: dict[str, object],
    ) -> None:
        """Skips anchors whose topic is missing or not a string and warns."""
        record = {
            "anchor": {
                "file_path": str(src.resolve()),
                "metadata": {"mutate": False},
                "context": context,
            }
        }
        patch_spor_with_records(mocker, [record])
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == ()
        assert_malformed_spor_warning(caplog, "topic is not a string")

    def test_skips_anchor_with_absent_mutate_key(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """Skips anchors with no 'mutate' key; absent key defaults to mutate=True."""
        record = {
            "anchor": {
                "file_path": str(src.resolve()),
                "metadata": {},
                "context": {"offset": 0, "topic": "x"},
            }
        }
        patch_spor_with_records(mocker, [record])
        assert _no_mutate_anchors(src) == ()

    def test_anchor_end_is_offset_plus_topic_char_length(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """The anchor end is offset + char length of topic, not a bitwise XOR."""
        patch_spor_with_records(
            mocker,
            [make_spor_record(str(src.resolve()), offset=5, topic="xyz")],
        )
        anchors = _no_mutate_anchors(src)
        assert len(anchors) == 1
        assert anchors[0] == _AnchorRange(start=5, end=8)

    def test_anchor_end_uses_character_count_for_non_ascii_topic(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """Anchor end counts characters in topic, not UTF-8 bytes."""
        patch_spor_with_records(
            mocker,
            [make_spor_record(str(src.resolve()), offset=0, topic="héllo")],
        )
        anchors = _no_mutate_anchors(src)
        assert anchors == (_AnchorRange(start=0, end=5),)

    def test_top_level_json_object_is_treated_as_no_anchors(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Treat non-list spor JSON output as no anchors and warn."""
        patch_spor_with_json(mocker, {"anchor": make_spor_record(str(src.resolve()))})
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == ()
        assert_malformed_spor_warning(caplog, "spor output is not a list")

    def test_mixed_valid_and_malformed_records_return_valid_anchors(
        self,
        src: Path,
        mocker: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Malformed records do not prevent valid no-mutate anchors from loading."""
        valid_record = make_spor_record(str(src.resolve()), offset=1, topic=" =")
        patch_spor_with_records(
            mocker,
            [
                {
                    "anchor": {
                        "file_path": str(src.resolve()),
                        "metadata": {"mutate": False},
                        "context": {"offset": "bad", "topic": "x"},
                    }
                },
                valid_record,
            ],
        )
        caplog.set_level(logging.WARNING)

        assert _no_mutate_anchors(src) == (_AnchorRange(start=1, end=3),)
        assert_malformed_spor_warning(caplog, "offset is not an integer")

    def test_subprocess_called_with_capture_and_text_flags(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """subprocess.run is invoked with capture_output=True and text=True."""
        mock_run = mocker.patch(
            "cr_additions.filters.spor.subprocess.run",
            side_effect=FileNotFoundError,
        )
        _no_mutate_anchors(src)
        assert mock_run.call_args.kwargs["capture_output"] is True
        assert mock_run.call_args.kwargs["text"] is True

    def test_subprocess_invoked_once_for_multiple_lookups(
        self, tmp_path: Path, mocker: MagicMock
    ) -> None:
        """Looking up anchors for many files runs ``spor list`` only once."""
        first = write(tmp_path / "a.py", "x = 1\n")
        second = write(tmp_path / "b.py", "y = 2\n")
        third = write(tmp_path / "c.py", "z = 3\n")
        mock_run = mocker.patch(
            "cr_additions.filters.spor.subprocess.run",
            side_effect=FileNotFoundError,
        )

        for module in (first, second, third):
            _no_mutate_anchors(module)

        assert mock_run.call_count == 1

    def test_subprocess_invoked_with_dot_argument(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """The project listing is requested with ``.`` rather than a per-file path."""
        mock_run = mocker.patch(
            "cr_additions.filters.spor.subprocess.run",
            side_effect=FileNotFoundError,
        )
        _no_mutate_anchors(src)
        assert mock_run.call_args.args[0] == ["spor", "list", "--json", "."]

    def test_anchor_keyed_to_correct_file_in_project_listing(
        self, tmp_path: Path, mocker: MagicMock
    ) -> None:
        """A project-wide listing returns anchors only for files that have them."""
        with_anchor = write(tmp_path / "anchored.py", "x = 1\n")
        without_anchor = write(tmp_path / "plain.py", "y = 2\n")
        patch_spor_with_records(
            mocker,
            [make_spor_record(str(with_anchor.resolve()), offset=0, topic="x")],
        )

        assert _no_mutate_anchors(with_anchor) == (_AnchorRange(start=0, end=1),)
        assert _no_mutate_anchors(without_anchor) == ()


class TestIsMutationAnchored:
    """Tests for is_mutation_anchored."""

    @pytest.fixture
    def src(self, tmp_path: Path) -> Path:
        """Write a minimal Python source file for the test."""
        return write(tmp_path / "m.py", "x = 1\n")

    def test_mutation_inside_anchor_is_anchored(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """A mutation fully within an anchor is reported as anchored."""
        mocker.patch(
            "cr_additions.filters.spor._no_mutate_anchors",
            return_value=(_AnchorRange(start=0, end=5),),
        )
        assert is_mutation_anchored(src, (1, 0), (1, 1))

    def test_mutation_outside_anchor_is_not_anchored(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """A mutation outside all anchors is not anchored."""
        mocker.patch(
            "cr_additions.filters.spor._no_mutate_anchors",
            return_value=(_AnchorRange(start=0, end=1),),
        )
        assert not is_mutation_anchored(src, (1, 2), (1, 3))

    def test_no_anchors_means_not_anchored(self, src: Path, mocker: MagicMock) -> None:
        """When there are no anchors, no mutation is anchored."""
        mocker.patch(
            "cr_additions.filters.spor._no_mutate_anchors",
            return_value=(),
        )
        assert not is_mutation_anchored(src, (1, 0), (1, 1))

    def test_partial_overlap_is_not_anchored(
        self, src: Path, mocker: MagicMock
    ) -> None:
        """A mutation only partially overlapping an anchor is not anchored."""
        mocker.patch(
            "cr_additions.filters.spor._no_mutate_anchors",
            return_value=(_AnchorRange(start=0, end=2),),
        )
        assert not is_mutation_anchored(src, (1, 1), (1, 3))

    def test_mutation_starting_inside_anchor_not_at_boundary(
        self, tmp_path: Path, mocker: MagicMock
    ) -> None:
        """A mutation starting inside an anchor (past anchor.start) is anchored."""
        src = write(tmp_path / "m.py", "hello world\n")
        mocker.patch(
            "cr_additions.filters.spor._no_mutate_anchors",
            return_value=(_AnchorRange(start=0, end=10),),
        )
        assert is_mutation_anchored(src, (1, 2), (1, 3))


class TestFilterSpor:
    """Tests for filter_spor."""

    @pytest.fixture
    def src(self, tmp_path: Path) -> Path:
        """Write a minimal Python source file for the test."""
        return write(tmp_path / "m.py", "x = 1\n")

    def test_skips_anchored_mutation(self, src: Path, mocker: MagicMock) -> None:
        """Mutation covered by a no-mutate anchor is skipped."""
        mocker.patch(
            "cr_additions.filters.spor._no_mutate_anchors",
            return_value=(_AnchorRange(start=0, end=10),),
        )
        item = make_item(make_mutation(str(src), 1, start_col=0))
        db = FakeWorkDB([item])

        filter_spor(db)

        assert_skipped(db)

    def test_keeps_unanchored_mutation(self, src: Path, mocker: MagicMock) -> None:
        """Mutation not covered by any anchor is kept."""
        mocker.patch(
            "cr_additions.filters.spor._no_mutate_anchors",
            return_value=(),
        )
        item = make_item(make_mutation(str(src), 1, start_col=0))
        db = FakeWorkDB([item])

        filter_spor(db)

        assert_not_skipped(db)
