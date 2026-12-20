"""The Codex reviewer of ``/validar-spec``: ``codex exec``, read only (4.3).

The options were checked in T-18 against ``codex exec --help`` (codex-cli 0.166.0)
and OpenAI's documentation (annex of ``hito-0.md``):

* ``--sandbox read-only``: what the model runs cannot change the project;
* ``--ephemeral``: no session file is kept;
* ``--ignore-user-config``: the user's ``config.toml`` (model, MCP servers…) is
  not loaded; the login of ``CODEX_HOME`` still is;
* ``-c approval_policy="never"``: nothing waits for an approval;
* ``--cd``, ``--output-last-message`` and ``-``: the project, the file where the
  last message goes and the prompt on standard input.

The prompt (:func:`menairos.spec_review_rounds.prompt` and the encargo) goes in a
file of a temporary folder, and so does the answer: nothing is written in the
project but the report. A report that is not valid is asked for once more.

The real run with Codex is still pending (``docs/abiertas.md``): the tests use a
double.

Messages are in Spanish, because they are shown to the user.
"""

import os
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

from menairos import spec_review_rounds
from menairos.environment.core import environment_for_children
from menairos.spec_review_rounds import ReviewRefused, Saved

TIMEOUT = 1200.0
"""Seconds a review may take."""
LOGIN_TIMEOUT = 60.0
_TAIL = 10


class CodexUnavailable(Exception):
    """Codex could not review: not there, no session, no quota or no answer."""


class CodexReportInvalid(Exception):
    """Codex returned twice a report that is not valid; ``report`` is the second."""

    def __init__(self, problems: Sequence[str], report: str) -> None:
        self.problems = tuple(problems)
        self.report = report
        super().__init__("\n".join(problems))


def command(root: Path, answer: Path) -> list[str]:
    """The call that reviews; the prompt goes on standard input."""
    return [
        "codex",
        "exec",
        "--sandbox",
        "read-only",
        "--ephemeral",
        "--ignore-user-config",
        "-c",
        'approval_policy="never"',
        "--cd",
        str(root),
        "--output-last-message",
        str(answer),
        "-",
    ]


def review(root: Path, milestone: int | None = None) -> Saved:
    """Run the next round with Codex and keep its report.

    Raises :class:`menairos.spec_validation.UsageError` and
    :class:`~menairos.spec_review_rounds.ReviewRefused` as ``prepare`` does,
    :class:`CodexUnavailable` if Codex cannot review and
    :class:`CodexReportInvalid` if its report is wrong twice.
    """
    assignment = spec_review_rounds.prepare(root, milestone)
    root = root.resolve()
    _check_login(root)
    instructions = f"{spec_review_rounds.prompt()}\n## Encargo\n\n{assignment.text}"
    with tempfile.TemporaryDirectory(prefix="menairos-revision-") as folder:
        first = _ask(root, Path(folder), instructions, 1)
        try:
            return spec_review_rounds.save(root, assignment.milestone, first)
        except ReviewRefused as refusal:
            if refusal.reason != "formato":
                raise
            retry = _retry(instructions, refusal.problems, first)
        second = _ask(root, Path(folder), retry, 2)
        try:
            return spec_review_rounds.save(root, assignment.milestone, second)
        except ReviewRefused as refusal:
            if refusal.reason != "formato":
                raise
            raise CodexReportInvalid(refusal.problems, second) from None


def review_with[T](
    root: Path, encargo: str, keep: Callable[[str], T], invalid: type[Exception]
) -> T:
    """Ask Codex with the reviewer's prompt and ``encargo``, and keep its report
    with ``keep``; if ``keep`` raises ``invalid`` (with ``problems``), ask once more.

    The loop of ``/validar-spec`` (T-07) uses it with its own encargo and its own way
    of saving. Raises :class:`CodexUnavailable` and :class:`CodexReportInvalid`.
    """
    root = root.resolve()
    _check_login(root)
    instructions = f"{spec_review_rounds.prompt()}\n## Encargo\n\n{encargo}"
    with tempfile.TemporaryDirectory(prefix="menairos-revision-") as folder:
        first = _ask(root, Path(folder), instructions, 1)
        try:
            return keep(first)
        except invalid as refusal:
            problems: Sequence[str] = getattr(refusal, "problems", (str(refusal),))
            retry = _retry(instructions, problems, first)
        second = _ask(root, Path(folder), retry, 2)
        try:
            return keep(second)
        except invalid as refusal:
            problems = getattr(refusal, "problems", (str(refusal),))
            raise CodexReportInvalid(problems, second) from None


def _retry(instructions: str, problems: Sequence[str], report: str) -> str:
    listed = "\n".join(f"- {problem}" for problem in problems)
    return (
        f"{instructions}\n## Tu informe anterior no cumple el formato\n\n{listed}\n\n"
        f"Esto es lo que devolviste:\n\n{report}\n\n"
        "Devuelve el informe entero, corregido, y solo el informe.\n"
    )


def _check_login(root: Path) -> None:
    """``codex login status`` exits with 0 when there are credentials."""
    done = _run(["codex", "login", "status"], root, LOGIN_TIMEOUT)
    if done.returncode != 0:
        raise CodexUnavailable(
            f"no tiene sesión (codex login status salió con {done.returncode}): "
            f"{_tail(done)}"
        )


def _ask(root: Path, folder: Path, instructions: str, attempt: int) -> str:
    """One run of Codex: its last message."""
    prompt = folder / f"prompt-{attempt}.md"
    answer = folder / f"informe-{attempt}.md"
    prompt.write_text(instructions, encoding="utf-8")
    with prompt.open("rb") as stdin:
        done = _run(command(root, answer), root, TIMEOUT, stdin=stdin.fileno())
    if done.returncode != 0:
        raise CodexUnavailable(
            f"codex exec salió con {done.returncode} (sin sesión, sin cuota u otro "
            f"error): {_tail(done)}"
        )
    try:
        text = answer.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        text = ""
    if not text.strip():
        raise CodexUnavailable(
            f"codex exec terminó sin escribir ningún informe: {_tail(done)}"
        )
    return text


def _run(
    argv: Sequence[str], cwd: Path, timeout: float, stdin: int = subprocess.DEVNULL
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            list(argv),
            cwd=cwd,
            env=environment_for_children(os.environ, argv[0]),
            stdin=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError:
        raise CodexUnavailable("no está instalado (no se encuentra «codex»)") from None
    except subprocess.TimeoutExpired:
        raise CodexUnavailable(
            f"«codex {argv[1]}» no terminó en {timeout:g} s"
        ) from None
    except OSError as error:
        raise CodexUnavailable(f"no se pudo ejecutar: {error.strerror}") from None


def _tail(done: subprocess.CompletedProcess[str]) -> str:
    """The last lines of what it said, for the message."""
    lines = (done.stdout + "\n" + done.stderr).strip().splitlines()
    return "\n".join(lines[-_TAIL:]) or "sin más detalle"
