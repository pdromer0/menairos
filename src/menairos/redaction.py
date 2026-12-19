"""What can be kept of a denied order: redacted, cut, on one line (H2, T-01).

``metricas.json`` keeps what the session was refused, and the artifact of a
public repository can be downloaded by anyone signed in to GitHub. The text is
the model's, so it may carry a credential in any format. :func:`clean` hides
first and cuts **after**: cutting first could leave half a key that no pattern
knows. It hides too much rather than too little: a full git SHA goes too.

First the text goes on one line, with no unprintable character (a control, a
lone surrogate, a change of direction), so it can be neither a workflow command
nor a character UTF-8 cannot write. Then, in order: private keys in PEM, the
credentials of a URL, ``-u user:password``, the value after a name such as
``Authorization``, ``token`` or ``password``, ``Bearer`` and ``Basic``, the known
prefixes, and long runs that mix letters and digits. Every step takes linear
time: the order is the model's, and a slow one would delay the delivery.

**Not covered**: a key cut in pieces on purpose, or a short password with no
name before it (``-phunter2``, ``sshpass -p hunter2``).

:func:`program` is the only part of an order that leaves the artifact: its
first word, for the metrics comment, which is permanent. Anything that is not
the plain name of a program is :data:`OTHER`. An assignment (``TOKEN=… npm``)
too: looking for the word after it could take a piece of its value.
"""

import re
from collections.abc import Mapping
from typing import Any

HIDDEN = "[oculto]"
ORDER_MAX = 200
"""Characters of an order kept in ``metricas.json``."""
READ_MAX = 4000
"""Characters of an order that are looked at."""
OTHER = "otro"
"""The program of an order whose first word is not a plain name."""

_WORD = r"""(?:"(?:\\.|[^"\\])*+"?|'[^']*+'?|\\.|[^\s'"\\])++"""
"""A word of the shell: its quoted parts, with their spaces, and what is glued."""
_PEM = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)"
)
_URL = re.compile(r"(?i)(?<![a-z0-9+.-])([a-z][a-z0-9+.-]*+://)[^\s/'\"]*@")
_USER = re.compile(
    rf"(?<![\w-])(-[A-Za-z]*u|--user|--proxy-user)(?:['\"]?[\s=])?({_WORD})"
)
_NAME = re.compile(r"""(?<![\w.-])([\w.-]++)(\\*['"]?(?:\s?[=:]\s?|\s))""")
"""A name and what separates it from its value."""
_SECRET = re.compile(
    r"(?i:secret|token|passw|passphrase|pwd|api[_-]?key|credential|auth|cookie|signature"
    r"|clave|contrase|(?:^|[_.-])(?:key$|pass(?:$|[_.-])))|[a-z](?:Key|Pass)$"
)
"""What the name of a credential has."""
_VALUE = re.compile(_WORD)
_SCHEME = re.compile(rf"(?i)(?<![\w.-])(?:bearer|basic)\s{_WORD}")
_PREFIX = re.compile(
    r"(?:gh[pousr]_|github_pat_|sk-|xox[a-z]-|AKIA|ASIA|AIza|glpat-|npm_|pypi-|eyJ)"
    r"[A-Za-z0-9_.=/+-]{6,}"
)
_BASE64 = re.compile(r"[A-Za-z0-9+/=_-]{32,}")
_RUN = re.compile(r"[A-Za-z0-9_-]{20,}")
_LOWER, _UPPER, _DIGIT, _LETTER = (
    re.compile(pattern) for pattern in ("[a-z]", "[A-Z]", "[0-9]", "[A-Za-z]")
)
_PROGRAM = re.compile(r"[A-Za-z][A-Za-z0-9._+-]{0,29}")

_DETAILS = (
    "file_path",
    "notebook_path",
    "path",
    "url",
    "pattern",
    "query",
    "skill",
)
"""The keys of ``tool_input`` that say what was asked, the first one present.
Never the content of a file (``content``, ``new_string``) nor a prompt."""


def clean(text: str) -> str:
    """``text`` with its credentials hidden, on one line and cut to
    :data:`ORDER_MAX` characters."""
    if len(text) > READ_MAX:
        # Without its last word, which the limit may have split.
        head = text[:READ_MAX].rsplit(None, 1)
        text = head[0] if len(head) == 2 else HIDDEN
    # A line of the shell may go on in the next one, after a backslash.
    text = text.replace("\\\n", " ").replace("\\\r\n", " ")
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    text = _PEM.sub(HIDDEN, text)
    text = _URL.sub(rf"\1{HIDDEN}@", text)
    text = _USER.sub(lambda m: f"{m[1]} {HIDDEN}" if ":" in m[2] else m[0], text)
    text = _hide_named(text)
    text = _SCHEME.sub(HIDDEN, text)
    text = _PREFIX.sub(HIDDEN, text)
    text = _BASE64.sub(lambda m: _hide(m[0], _LOWER, _UPPER, _DIGIT), text)
    text = _RUN.sub(lambda m: _hide(m[0], _LETTER, _DIGIT), text)
    return text if len(text) <= ORDER_MAX else text[: ORDER_MAX - 1] + "…"


def _hide_named(text: str) -> str:
    """``text`` without the values that follow the name of a credential.

    A name right after a quote that its separator does not close is a header or
    the like (``"X-Api-Key: …"``): the value is the rest of the quoted word.
    ``Authorization`` anywhere else takes all that follows, as its value has
    several words. If what follows is another such name, the value is that one's.
    """
    out: list[str] = []
    done = at = 0
    while (name := _NAME.search(text, at)) is not None:
        at = name.end()
        if _SECRET.search(name[1]) is None:
            continue
        following = _NAME.match(text, at)
        if following is not None and _SECRET.search(following[1]) is not None:
            continue
        quote = text[name.start() - 1] if name.start() else ""
        start = at
        if quote in ("'", '"') and quote not in name[2]:
            value = _VALUE.match(text, name.start() - 1)
            end = value.end() if value is not None else len(text)
        elif name[1].lower().endswith("authorization"):
            end = len(text)
        else:
            value = _VALUE.match(text, at)
            end = value.end() if value is not None else at
        if end > start:
            out += [text[done:start], HIDDEN]
            done = at = end
    return "".join([*out, text[done:]])


def _hide(run: str, *kinds: re.Pattern[str]) -> str:
    """:data:`HIDDEN` if ``run`` has a character of every kind."""
    return HIDDEN if all(kind.search(run) for kind in kinds) else run


def asked(tool: str, tool_input: Any) -> str:
    """What a refused call asked for, not cleaned: the order of ``Bash`` or the
    path, address, pattern, search or skill of another tool; ``""`` if none."""
    if not isinstance(tool_input, Mapping):
        return ""
    for key in ("command",) if tool == "Bash" else _DETAILS:
        value: Any = tool_input.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if isinstance(value, str) and value.strip():
            return value
    return ""


def program(order: str) -> str:
    """The program of an order of ``Bash``, without its path, or :data:`OTHER`."""
    words = order[:READ_MAX].split(None, 1)
    if not words or "=" in words[0]:
        return OTHER
    name = words[0].rsplit("/", 1)[-1]
    return name if is_program(name) else OTHER


def is_program(name: str) -> bool:
    """Whether ``name`` is the plain name of a program, and not a credential."""
    return _PROGRAM.fullmatch(name) is not None and clean(name) == name
