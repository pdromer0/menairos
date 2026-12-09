"""The plan's quota ran out: the signal in an ``execution_file`` (T-16, 9.1).

A session cut because the Max plan has no quota left is an infrastructure
failure: it does not spend an attempt (hito-1.md 4.3, R-19 of the 2nd
validation). This module recognises it in what claude-code-action leaves, which
is every message of the SDK in a JSON array (``base-action/src/execution-file.ts``
of ``d305b0f``, v1.0.296). The signal was read in the code of the versions we
pin (claude-agent-sdk ``0.3.337``, whose Claude Code is ``2.1.337``): see the
annex of T-16 in ``docs/specs/hito-1.md`` for file, version and offset.

It takes **both** of these, and neither alone:

1. **The refusal of the plan.** A ``rate_limit_event`` whose ``rate_limit_info``
   has ``status: rejected`` and a ``rateLimitType`` that is a window of the plan
   (:data:`WINDOWS`), or an ``assistant`` message with ``error: rate_limit``
   whose ``api_error_params.rate_limit_info`` says the same (Claude Code writes
   it with ``api_error: usage_limit_reached`` when the 429 names a plan limit).
   An ``allowed_warning``, an ``overage`` or a 429 with no plan window is not it.
2. **The turn ended on it.** The last ``result`` has ``is_error: true`` and
   ``api_error_status: 429``. A session that went on after a refusal (another
   model, a retry that worked) ends without it.

No message at all, or a ``result`` that is missing, is not a quota: it fails as
an ordinary attempt. Whoever can write the execution file (the session can write
``$RUNNER_TEMP``) can only gain free retries, bounded by the daily cap of
sessions (§3.1).

The workflow records the window in ``cuota.json`` next to ``salida.json``
(:func:`flag`), in the folder only the workflow writes, and the publisher reads
it (:func:`read_flag`) to write the failure with the reason
:data:`~menairos.app_comments.QUOTA_REASON`.
"""

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from menairos.safe_read import NotReadable, read_no_follow

QUOTA_FILE = "cuota.json"
WINDOWS = (
    "five_hour",
    "seven_day",
    "seven_day_opus",
    "seven_day_sonnet",
    "seven_day_overage_included",
)
"""The windows of the plan's quota (``rateLimitType`` of Claude Code 2.1.337)."""
SIZE_MAX = 1024
"""The flag is tiny; a bigger file is not ours."""
_KEYS = {"cuota_agotada", "ventana"}


def exhausted(messages: Iterable[Any]) -> str | None:
    """The window of the quota that ran out, or ``None``; see the module."""
    window: str | None = None
    result: Mapping[str, Any] | None = None
    for message in messages:
        if not isinstance(message, dict):
            continue
        kind = message.get("type")  # pyright: ignore[reportUnknownMemberType]
        if kind == "rate_limit_event":
            window = window or _rejected(message.get("rate_limit_info"))  # pyright: ignore[reportUnknownMemberType]
        elif kind == "assistant" and message.get("error") == "rate_limit":  # pyright: ignore[reportUnknownMemberType]
            params = message.get("api_error_params")  # pyright: ignore[reportUnknownMemberType]
            if isinstance(params, dict):
                window = window or _rejected(params.get("rate_limit_info"))  # pyright: ignore[reportUnknownMemberType]
        elif kind == "result":
            result = message  # pyright: ignore[reportUnknownVariableType]
    if window is None or result is None:
        return None
    ended = result.get("is_error") is True and result.get("api_error_status") == 429
    return window if ended else None


def _rejected(info: Any) -> str | None:
    """The plan window of a refused ``rate_limit_info``, or ``None``."""
    if not isinstance(info, dict) or info.get("status") != "rejected":  # pyright: ignore[reportUnknownMemberType]
        return None
    kind = info.get("rateLimitType")  # pyright: ignore[reportUnknownMemberType]
    return kind if isinstance(kind, str) and kind in WINDOWS else None


def flag(window: str) -> dict[str, Any]:
    """What the workflow writes in ``cuota.json``."""
    return {"cuota_agotada": True, "ventana": window}


def read_flag(folder: Path) -> str | None:
    """The window of ``cuota.json`` in ``folder``, or ``None``.

    Strict: a regular file, no link, up to :data:`SIZE_MAX` bytes, a JSON object
    with exactly ``cuota_agotada: true`` and a known ``ventana``. Anything else,
    or no file, is no quota.
    """
    try:
        raw = read_no_follow(folder / QUOTA_FILE, SIZE_MAX + 1)
    except NotReadable:
        return None
    if len(raw) > SIZE_MAX:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError, ValueError:
        return None
    if not isinstance(data, dict) or set(data) != _KEYS:  # pyright: ignore[reportUnknownArgumentType]
        return None
    window = data.get("ventana")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if data.get("cuota_agotada") is not True or window not in WINDOWS:  # pyright: ignore[reportUnknownMemberType]
        return None
    return str(window)  # pyright: ignore[reportUnknownArgumentType]
