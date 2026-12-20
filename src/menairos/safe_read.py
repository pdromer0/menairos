"""Reading a file the model may have planted: no link, no FIFO, one read (T-06).

After a session in GitHub Actions, steps outside the sandbox read files the
session could write (its ``salida.json`` in the project, the execution file in
``$RUNNER_TEMP``). They are opened without following a link at any point of
their path and without blocking, must be regular files, and are read once, up
to a limit.
"""

import errno
import os
import stat
from pathlib import Path


class NotReadable(Exception):
    """The file cannot be read this way; the message is in Spanish."""


def read_no_follow(path: Path, limit: int) -> bytes:
    """Read at most ``limit`` bytes of ``path``, with no link on its way."""
    absolute = Path(os.path.abspath(path))
    parts = absolute.parts
    folder = _open_folder(absolute, parts[:-1])
    try:
        try:
            file = os.open(
                parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder
            )
        except OSError as error:
            raise NotReadable(_why(absolute, error)) from None
    finally:
        os.close(folder)
    try:
        if not stat.S_ISREG(os.fstat(file).st_mode):
            raise NotReadable(f"«{absolute}» no es un fichero normal")
        with os.fdopen(file, "rb", closefd=False) as reader:
            return reader.read(limit)
    finally:
        os.close(file)


def open_folder_no_follow(path: Path) -> int:
    """A descriptor of the folder ``path``, with no link at any point of it.

    The caller closes it. Raises :class:`NotReadable`, and :class:`FileNotFoundError`
    if a part of the path does not exist.
    """
    absolute = Path(os.path.abspath(path))
    return _open_folder(absolute, absolute.parts, missing=True)


def _open_folder(absolute: Path, parts: tuple[str, ...], missing: bool = False) -> int:
    """Open the folders of ``parts`` (from ``/``) one by one, never through a link."""
    try:
        folder = os.open(parts[0], os.O_RDONLY | os.O_DIRECTORY)
    except OSError as error:
        raise NotReadable(f"no se puede abrir «/»: {error.strerror}") from None
    for part in parts[1:]:
        try:
            inner = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=folder
            )
        except OSError as error:
            os.close(folder)
            if missing and error.errno == errno.ENOENT:
                raise FileNotFoundError(str(absolute)) from None
            raise NotReadable(_why(absolute, error)) from None
        os.close(folder)
        folder = inner
    return folder


def _why(path: Path, error: OSError) -> str:
    if error.errno == errno.ENOENT:
        return f"«{path}» no existe"
    if error.errno in (errno.ELOOP, errno.ENOTDIR):
        return f"«{path}» pasa por un enlace o por algo que no es una carpeta"
    return f"no se puede abrir «{path}»: {error.strerror}"
