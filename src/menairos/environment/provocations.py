"""What ``menairos entorno comprobaciones`` provokes (hito-0.md 3.6).

The manifests say *what* must be caught (``[[comprobaciones]]``: a name, what is
provoked, who catches it and with which message). This module says *how* it is
provoked: the file that goes wrong, its wrong text and its right one (the
control). It is a table of the code, by template, as the one of T-11 for what a
language template prepares: when a second language template arrives, it moves to
the manifest.

Every faulty file is inside what its tool looks at (a type error outside the
``include`` of pyright would not fail anything: lesson of T-02).

The fake key is made up on every run and has the format of a real provider. Its
prefix and its body live apart, so that neither the code nor the tests carry a
whole key (gitleaks would flag the source).
"""

import math
import secrets
import string
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

KEY_PREFIX = "ghp_"
KEY_LENGTH = 36
"""``ghp_`` and 36 letters or digits: the ``github-pat`` rule of gitleaks."""
KEY_MIN_ENTROPY = 3.0
"""What gitleaks asks of that rule (v8.30.1); a random body is always above."""
_ALPHABET = string.ascii_letters + string.digits
HIDDEN = "«clave falsa»"


@dataclass(frozen=True)
class Fault:
    """One fault: its file, its wrong text, its right text and what to hide.

    ``evidence`` is a text that the output of the tool has to carry: the
    provoked file or test, for the tools that name it (the N3).
    """

    path: str
    bad: str
    good: str
    secret: str | None = None
    evidence: str | None = None


@dataclass(frozen=True)
class Runner:
    """How the tools of a language template are launched in the temporary copy.

    ``prepare`` leaves it ready to run them (``uv`` makes its own ``.venv``);
    ``pre_commit`` runs the hooks of pre-commit on the files that follow it.
    """

    prepare: tuple[str, ...]
    pre_commit: tuple[str, ...]


RUNNERS: Mapping[str, Runner] = {
    "python-uv": Runner(
        prepare=("uv", "sync", "--frozen"),
        pre_commit=("uv", "run", "--frozen", "pre-commit", "run", "--files"),
    )
}


def fake_key() -> str:
    """A key with the format of a real provider, made up now and never stored.

    It is made again if its entropy is below the one gitleaks asks of the rule,
    which a random body practically never is.
    """
    while True:
        key = KEY_PREFIX + "".join(secrets.choice(_ALPHABET) for _ in range(KEY_LENGTH))
        if entropy(key) >= KEY_MIN_ENTROPY:
            return key


def entropy(text: str) -> float:
    """Shannon entropy of ``text``, in bits per character."""
    total = len(text)
    return -sum(n / total * math.log2(n / total) for n in Counter(text).values())


def _fake_key_fault() -> Fault:
    key = fake_key()
    return Fault(
        "comprobacion_clave_falsa.txt",
        bad=f'clave = "{key}"\n',
        good='clave = "sin-secretos"\n',
        secret=key,
    )


FAULTS: Mapping[tuple[str, str], Callable[[], Fault]] = {
    ("base", "clave-falsa"): _fake_key_fault,
    ("python-uv", "formato"): lambda: Fault(
        "src/comprobacion_formato.py",
        bad='valor = {  "a":1 }\n',
        good='valor = {"a": 1}\n',
    ),
    ("python-uv", "tipos"): lambda: Fault(
        "src/comprobacion_tipos.py",
        bad='numero: int = "uno"\n',
        good="numero: int = 1\n",
    ),
    ("python-uv", "test-que-falla"): lambda: Fault(
        "tests/test_comprobacion.py",
        bad="def test_comprobacion() -> None:\n    assert 1 + 1 == 3\n",
        good="def test_comprobacion() -> None:\n    assert 1 + 1 == 2\n",
        evidence="FAILED tests/test_comprobacion.py::test_comprobacion",
    ),
}
"""``(template, check)`` → the fault that provokes it; a key is new on every call."""


def fault_for(template: str, check: str) -> Fault | None:
    """The fault of ``check`` of ``template``, or ``None`` if the table lacks it."""
    make = FAULTS.get((template, check))
    return make() if make is not None else None


def hide(text: str, values: Sequence[str]) -> str:
    """``text`` without any of ``values``: it is what is shown or written out."""
    for value in values:
        text = text.replace(value, HIDDEN)
    return text
