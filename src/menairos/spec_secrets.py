"""``menairos spec secretos``: gitleaks over the whole history of an MVP (4.2).

Phase 0 of the MVP mode of ``/crear-spec`` has to know whether the history of the
MVP holds a key before anything is touched, because a demo made in a hurry may have
one in an old commit, and what is deleted later is still published. gitleaks scans
every commit of every branch, not just the tree.

gitleaks is not in the ``PATH`` of most machines: pre-commit compiles it in its own
cache when a project with the ``gitleaks`` hook runs it for the first time, so the
binary is looked for there too. Its report is read from the standard output, in
JSON, with ``--redact``; only the rule, the file, the line and the commit are kept,
so a key (or the name and email of an author) never leaves this module.

Messages are in Spanish, because they are shown to the user.
"""

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from menairos import spec_state
from menairos.environment import core
from menairos.environment.core import System

EXIT_LEAKS = 42
"""What gitleaks exits with when it finds keys: not 1, which it also uses for errors."""
TIMEOUT = 900
COMMIT_SHOWN = 8
CONFIG_VARIABLES = ("GITLEAKS_CONFIG", "GITLEAKS_CONFIG_TOML")
"""Variables that replace the configuration of gitleaks, and so may hide findings."""
IGNORE_FILES = (".gitleaksignore", ".gitleaks.toml")
"""Files of the MVP that can hide findings: the scan says so when it sees them."""
INSTALL = (
    "gitleaks no está instalado: instálalo (`brew install gitleaks` o "
    "`go install github.com/gitleaks/gitleaks/v8@v8.30.1`) o lanza pre-commit una "
    "vez en un proyecto con su hook, que lo compila en su caché"
)


class UsageError(Exception):
    """The scan cannot run: a wrong path, no git or no gitleaks (exit 2)."""


@dataclass(frozen=True)
class Leak:
    """One finding: the rule that fired and where, never the key."""

    rule: str
    file: str
    line: int
    commit: str


@dataclass(frozen=True)
class Scan:
    """What the scan of a repo found."""

    root: Path
    program: str | None
    """The gitleaks that ran; ``None`` if the repo had no commits to scan."""
    commits: int
    leaks: tuple[Leak, ...]
    warnings: tuple[str, ...] = ()
    unreliable: bool = False
    """Something may hide keys from the scan (an ignore file, a shallow clone)."""

    @property
    def clean(self) -> bool:
        """No keys were found (see :attr:`state` before trusting it)."""
        return not self.leaks

    @property
    def state(self) -> str:
        """What the state of ``/crear-spec`` records: ``con_hallazgos`` if there are
        keys, ``no_comprobado`` if there are none but the scan cannot be trusted, and
        ``limpio`` only when nothing could have hidden them."""
        if self.leaks:
            return spec_state.WITH_FINDINGS
        return spec_state.NOT_CHECKED if self.unreliable else spec_state.CLEAN


def cache_folder(
    environ: Mapping[str, str] | None = None, home: Path | None = None
) -> Path:
    """The cache of pre-commit: its own variable, ``XDG_CACHE_HOME`` or ``~/.cache``."""
    env = os.environ if environ is None else environ
    if env.get("PRE_COMMIT_HOME"):
        return Path(env["PRE_COMMIT_HOME"])
    base = env.get("XDG_CACHE_HOME") or str((home or Path.home()) / ".cache")
    return Path(base) / "pre-commit"


def find_gitleaks(system: System, cache: Path | None = None) -> str | None:
    """The gitleaks to run: the one in the ``PATH`` or, failing that, the newest that
    pre-commit compiled in its cache; ``None`` if there is none."""
    found = system.which("gitleaks")
    if found:
        return found
    folder = cache if cache is not None else cache_folder(home=system.home())
    try:
        binaries = [
            p
            for p in folder.glob("repo*/golangenv-default/bin/gitleaks")
            if p.is_file() and os.access(p, os.X_OK)
        ]
    except OSError:
        return None
    if not binaries:
        return None
    return str(max(binaries, key=lambda p: (p.stat().st_mtime, str(p))))


def scan(root: Path, system: System | None = None, cache: Path | None = None) -> Scan:
    """Scan the whole history of the git repo at ``root`` (its top level)."""
    machine = system if system is not None else core.default_system()
    if not root.is_dir():
        raise UsageError(f"«{root}» no existe o no es una carpeta")
    # gitleaks runs inside the repo, so a relative path would no longer exist there
    root = machine.resolve(root)
    top = machine.run(["git", "rev-parse", "--show-toplevel"], root)
    if top.code != 0:
        raise UsageError(
            f"«{root}» no es un repo de git: gitleaks necesita su historia. "
            "Si el MVP no tiene git, no hay historia que comprobar: "
            "haz «git init» y un commit antes de empezar"
        )
    if machine.resolve(Path(top.out.strip())) != machine.resolve(root):
        raise UsageError(
            f"«{root}» está dentro del repo «{top.out.strip()}», no es su raíz: "
            "indica la raíz del MVP"
        )
    hiding = tuple(name for name in IGNORE_FILES if (root / name).is_file())
    warnings = tuple(
        f"el MVP tiene {name}: lo que ignora puede esconder claves, y el resultado "
        "queda sin comprobar"
        for name in hiding
    )
    for name in CONFIG_VARIABLES:
        if os.environ.get(name):
            hiding += (name,)
            warnings += (
                f"la variable {name} cambia la configuración de gitleaks y puede "
                "esconder claves: el resultado queda sin comprobar",
            )
    shallow = machine.run(["git", "rev-parse", "--is-shallow-repository"], root)
    if shallow.out.strip() == "true":
        hiding += ("clon superficial",)
        warnings += (
            "el MVP es un clon superficial: gitleaks solo ve los commits que hay, la "
            "historia completa puede tener claves que no ve y el resultado queda sin "
            "comprobar",
        )
    counted = machine.run(["git", "rev-list", "--all", "--count"], root)
    if counted.code != 0 or not counted.out.strip().isdigit():
        raise UsageError(
            f"git no pudo contar los commits de «{root}» ({counted.tail()}): sin saber "
            "si hay historia, no se da por limpia"
        )
    commits = int(counted.out)
    if commits == 0:
        return Scan(root, None, 0, (), warnings)
    program = find_gitleaks(machine, cache)
    if program is None:
        raise UsageError(INSTALL)
    argv = [
        program,
        "git",
        "--no-banner",
        "--no-color",
        "--redact",
        "--ignore-gitleaks-allow",
        "-l",
        "error",
        "--report-format",
        "json",
        "--report-path",
        "-",
        "--exit-code",
        str(EXIT_LEAKS),
        str(root),
    ]
    done = machine.run(argv, root, TIMEOUT)
    if done.code == 0:
        return Scan(root, program, commits, (), warnings, bool(hiding))
    if done.code != EXIT_LEAKS:
        detail = "\n".join(done.err.strip().splitlines()[-3:]) or f"código {done.code}"
        raise UsageError(f"gitleaks falló: {detail}")
    return Scan(root, program, commits, _leaks(done.out), warnings, bool(hiding))


def _leaks(report: str) -> tuple[Leak, ...]:
    """The findings of a gitleaks JSON report, without anything that could be a key."""
    try:
        data: Any = json.loads(report)
    except ValueError:
        raise UsageError(
            "gitleaks encontró claves, pero su informe no se entiende"
        ) from None
    if not isinstance(data, list) or not data:
        raise UsageError("gitleaks encontró claves, pero su informe no se entiende")
    leaks: list[Leak] = []
    for item in data:
        if not isinstance(item, dict):
            raise UsageError("gitleaks encontró claves, pero su informe no se entiende")
        rule, file = item.get("RuleID"), item.get("File")
        line, commit = item.get("StartLine"), item.get("Commit")
        if not (isinstance(rule, str) and isinstance(file, str)):
            raise UsageError("gitleaks encontró claves, pero su informe no se entiende")
        leaks.append(
            Leak(
                _plain(rule),
                _plain(file),
                line if isinstance(line, int) and not isinstance(line, bool) else 0,
                _plain(commit[:COMMIT_SHOWN]) if isinstance(commit, str) else "",
            )
        )
    return tuple(sorted(leaks, key=lambda x: (x.file, x.line, x.rule, x.commit)))


def _plain(text: str) -> str:
    """``text`` without control characters, which a file name may carry."""
    return "".join(c if c.isprintable() else "?" for c in text)
