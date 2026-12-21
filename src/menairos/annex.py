"""Where the annex entry of a task goes, and the annex files of a milestone.

A new milestone has a file for each task, ``docs/specs/hito-N/anexo/T-XX.md``,
so that tasks in parallel do not write in the same place (#185). A milestone
that already has entries in «Anexo» of ``hito-N.md`` keeps them there until it
ends. ``menairos contexto`` gives the path, and ``menairos informe`` reads both.
"""

import re
from pathlib import Path

from menairos import markdown
from menairos.spec_validation import SPECS_DIR, read_markdown

ENTRY = re.compile(r"(T-[0-9]{2,3})\b")
"""How the heading of an entry begins: the id of its task."""

_SECTION = re.compile(r"(?:[0-9]+\. )?Anexo")
_TASK_FILE = re.compile(r"T-([0-9]+)")


def entry_file(root: Path, milestone: int, task: str) -> str:
    """The file for the entry of ``task``, relative to the root.

    ``hito-N.md`` only if it already has entries and there is no ``T-XX.md`` yet:
    once there is one, a stray entry in the old place changes nothing.
    """
    single = f"{SPECS_DIR}/hito-{milestone}.md"
    if not any(_TASK_FILE.fullmatch(p.stem) for p in task_files(root, milestone)):
        document = read_markdown(root / single)
        if not isinstance(document, str) and _has_entries(document):
            return single
    return f"{_folder(milestone)}/{task}.md"


def task_files(root: Path, milestone: int) -> tuple[Path, ...]:
    """The annex files of the milestone, by task number (``T-11`` before ``T-100``).

    A file with another name counts too, after them: nothing written is lost.
    """
    found = (p for p in (root / _folder(milestone)).glob("*.md") if p.is_file())
    return tuple(sorted(found, key=_order))


def _folder(milestone: int) -> str:
    return f"{SPECS_DIR}/hito-{milestone}/anexo"


def _order(path: Path) -> tuple[bool, int, str]:
    task = _TASK_FILE.fullmatch(path.stem)
    return (task is None, int(task[1]) if task else 0, path.name)


def _has_entries(document: markdown.Document) -> bool:
    """True if a level-3 heading of «Anexo» starts with a task id."""
    inside = False
    for heading in document.headings:
        if heading.level <= 2:
            inside = heading.level == 2 and _SECTION.fullmatch(heading.text) is not None
        elif inside and heading.level == 3 and ENTRY.match(heading.text):
            return True
    return False
