"""Excepción de los tests del repo para un hito aún sin su primer cierre de fase 8."""

from pathlib import Path

from menairos import spec_state


def sin_primer_cierre(root: Path, milestone: int | None = None) -> bool:
    """An unreadable, legacy, reopened or previously published state is not exempt."""
    try:
        state = spec_state.read(root)
    except spec_state.StateError:
        return False
    milestone = state.specifying if milestone is None else milestone
    phase = state.phases[8]
    mark = state.mark(milestone)
    return (
        state.specifying == milestone
        and phase.state == spec_state.PENDING
        and not phase.summary
        and not phase.previous_summary
        and not mark.approved
        and not mark.published
    )
