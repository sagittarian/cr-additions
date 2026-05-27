"""Spor filter: skip mutations covered by a no-mutate spor anchor."""

from pathlib import Path

from cosmic_ray.work_item import MutationSpec

from cr_additions.utils.spor import is_mutation_anchored
from cr_additions.utils.work_db import WorkDBLike, apply_mutation_filter


def filter_spor(work_db: WorkDBLike) -> None:
    """Skip mutations covered by a spor anchor with ``{"mutate": false}``."""

    def _predicate(mutation: MutationSpec) -> bool:
        """Return True when the mutation falls inside a no-mutate spor anchor."""
        return is_mutation_anchored(
            Path(mutation.module_path),
            mutation.start_pos,
            mutation.end_pos,
        )

    apply_mutation_filter(work_db, _predicate, "Filtered by spor")
