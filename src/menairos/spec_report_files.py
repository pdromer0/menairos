"""The report file of ``/validar-spec`` and the two formats it can have (H2).

``docs/specs/revision-hito-N.md`` is read by :mod:`menairos.spec_review` if it is of the
format from before the H2, and by :mod:`menairos.spec_report` if it is of format 2. A
report of the old format is valid as it was and is never converted or deleted.

:func:`start_validation` begins a validation:

* with no report, the file starts in format 2, with prefix ``V1``;
* with a report of the old format, that file is kept apart as it is, byte for byte, in
  ``docs/specs/revision-hito-N-anterior.md`` (it counts as ``V1``), and the new one
  starts in the usual place, in format 2, with prefix ``V2``;
* with a report of format 2, the same file goes on with the next prefix, and what it
  already says does not change.

Messages are in Spanish, because they are shown to the user.
"""

import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from menairos import spec_report, spec_review, spec_state
from menairos.spec_report_states import TransitionRefused, begin_validation


class ReportError(Exception):
    """The validation cannot start; ``problems`` has one line each, in Spanish."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(problems))


@dataclass(frozen=True)
class Started:
    """What :func:`start_validation` left written."""

    milestone: int
    file: str
    validation: int
    """The number of the validation that begins: its findings are ``V<this>-R-NN``."""
    set_aside: str | None = None
    """Where the report of the old format went, if there was one."""
    withdrawn: bool = False
    """Whether an approval of the milestone, now out of date, was removed."""


def previous_file(milestone: int) -> str:
    """Where the report of the old format is kept when a new validation starts."""
    return f"{spec_review.SPECS_DIR}/revision-hito-{milestone}-anterior.md"


def read_format2(
    root: Path, milestone: int
) -> tuple[spec_report.Report, list[str]] | None:
    """The report of format 2 as it is on disk, with its problems.

    ``None`` if there is no report, it cannot be read or it is of the old format: the
    reader of that one says what is wrong with the file, if anything.
    """
    text = _text(root / spec_review.report_file(milestone))
    if text is None or not spec_report.is_format2(text):
        return None
    return _parse(text, milestone, root)


def start_validation(
    root: Path, milestone: int, today: date, title: str | None = None
) -> Started:
    """Begin a validation in the report of the milestone; see the module's docstring.

    ``title`` is the title of the report when there is none yet. Raises
    :class:`ReportError` without writing anything if the report cannot be read, a
    validation is still running or something waits to be decided, or the file where
    the old report would go already exists.
    """
    file = spec_review.report_file(milestone)
    path = root / file
    text = _text(path) if path.exists() else None
    if path.exists() and text is None:
        raise ReportError([f"no se puede leer «{file}»"])
    set_aside = None
    if text is None:
        base = spec_report.empty_report(_title(title, None), today)
    elif spec_report.is_format2(text):
        base, problems = _parse(text, milestone, root)
        if problems:
            raise ReportError([f"«{file}» no cumple el formato: {p}" for p in problems])
    else:
        _check_old(text, root, milestone, file)
        base = spec_report.empty_report(_title(title, text), today, validations=1)
        set_aside = previous_file(milestone)
    try:
        started = begin_validation(base, today)
    except TransitionRefused as error:
        raise ReportError([str(error)]) from None
    # Before the report: if the state cannot be written, nothing is.
    withdrawn = withdraw_approval(root, milestone)
    _write_new(root, path, spec_report.render(started), set_aside)
    return Started(milestone, file, started.validations, set_aside, withdrawn)


def withdraw_approval(root: Path, milestone: int) -> bool:
    """Remove the approval of a milestone not published: a new report replaces what
    was approved. A state that cannot be read is left to ``spec validar`` (A05)."""
    try:
        state = spec_state.read(root)
    except spec_state.StateError:
        return False
    withdrawn = spec_state.withdraw(state, milestone)
    if withdrawn == state:
        return False
    spec_state.write(root, withdrawn)
    return True


def write_text(path: Path, text: str) -> None:
    """Atomically: a failure leaves the previous file as it was."""
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError, OSError:
        return None


def _parse(
    text: str, milestone: int, root: Path
) -> tuple[spec_report.Report, list[str]]:
    allowed = (
        *spec_review.documents(milestone, root),
        spec_review.report_file(milestone),
    )
    return spec_report.parse(text, allowed)


def _title(given: str | None, old: str | None) -> str:
    """The title of a report that starts: the old one's, or the one given."""
    if old is not None:
        first = old.removeprefix("﻿").splitlines()[:1]
        if first and first[0].startswith("# ") and first[0][2:].strip():
            return first[0][2:].strip()
    if given and given.strip():
        return " ".join(given.split())
    raise ReportError(["falta el título del informe: «Revisión del hito N — …»"])


def _check_old(text: str, root: Path, milestone: int, file: str) -> None:
    """The report of the old format can be set aside: it is readable, nothing that
    stops publishing is open in it, and its place is free."""
    allowed = (*spec_review.documents(milestone, root), file)
    review, problems = spec_review.parse(text, allowed, title=True)
    problems = [f"«{file}» no cumple el formato: {p}" for p in problems]
    pending = [*spec_review.open_blockers(review), *spec_review.open_stops(review)]
    if pending:
        listed = ", ".join(item.id for item in pending)
        problems.append(
            f"quedan hallazgos abiertos en «{file}» ({listed}): cada uno tiene que "
            "estar «resuelto» o «descartado: motivo» antes de otra validación"
        )
    apart = previous_file(milestone)
    if os.path.lexists(root / apart):
        problems.append(
            f"ya existe «{apart}»: no se pisa. Muévelo o bórralo (queda en la "
            "historia de git) para apartar este informe"
        )
    if problems:
        raise ReportError(problems)


def _write_new(root: Path, path: Path, text: str, set_aside: str | None) -> None:
    """Write the report; with ``set_aside``, the old file goes there first, unchanged,
    and comes back if the new one cannot be written."""
    if set_aside is None:
        write_text(path, text)
        return
    new = path.with_name(path.name + ".new")
    apart = root / set_aside
    try:
        new.write_text(text, encoding="utf-8", newline="\n")
        os.replace(path, apart)
        try:
            os.replace(new, path)
        except OSError:
            os.replace(apart, path)
            raise
    except OSError:
        new.unlink(missing_ok=True)
        raise
