"""The screenshots of a web project's closing report (hito-2.md, T-16).

The browser tests take them (``captura()`` of the template ``typescript-node``),
only when ``MENAIROS_CAPTURAS`` names a folder: ``menairos informe N
--capturas`` sets it, once, at the closing. They end in a **public** repository
and a model session makes them, so the same rules hold for the CLI, for the step
of the workflow that copies them out of the sandbox and for the publisher:

* **only PNG**, known by its content: the signature, then exactly ``IHDR``,
  ``IDAT`` (one after another) and ``IEND``, each with its CRC, and nothing
  after. Any other chunk (``tEXt``, ``iTXt``, ``zTXt``, ``eXIf``…) is rejected,
  not removed: what goes up is, byte for byte, what was checked. Playwright
  writes no other chunk;
* RGB or RGBA of 8 bits, not interlaced, at most :data:`MAX_WIDTH` ×
  :data:`MAX_HEIGHT`; the zlib stream holds exactly the rows the header says,
  each with a filter from 0 to 4, and nothing after its end. It is inflated with
  a bound, so a small file cannot grow without limit;
* at most :data:`MAX_BYTES` each and :data:`MAX_COUNT` in all (by name), with a
  name of :data:`NAME`, which is safe to print: a name that does not match is
  never printed, only counted;
* read from a folder opened with no link at any point of its path, and only
  regular files (:mod:`menairos.safe_read`).

A capture that breaks a rule is rejected on its own: the others still count.
"""

import os
import re
import stat
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from menairos.safe_read import open_folder_no_follow

MAX_BYTES = 1_048_576
"""1 MiB: twice the densest full page measured (545 464 B), and 38 % of a raw
RGB screen of 1280×720, so a screen of noise does not fit (T-16)."""
MAX_COUNT = 10
"""At most five key flows, two screens each (the smoke rule of ``test:e2e``)."""
MAX_WIDTH = 1920
MAX_HEIGHT = 4320
"""It bounds the inflated data: RGBA 1920×4320 is 33 181 920 bytes."""
MAX_ENTRIES = 100
"""More entries than this in the folder and nothing is taken."""
NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?\.png")
"""The name of a capture; ``captura.ts`` of the template uses the same."""
VARIABLE = "MENAIROS_CAPTURAS"
"""The folder where the tests leave them; without it they take none."""

SIGNATURE = b"\x89PNG\r\n\x1a\n"
_HEADER = struct.Struct(">IIBBBBB")
_PIXEL_BYTES = {2: 3, 6: 4}
_MAX_CHUNK = 2**31 - 1

REASONS = {
    "nombre": "el nombre no es válido (minúsculas, dígitos y guiones, y .png)",
    "no-regular": "no es un fichero normal",
    "grande": "pasa de 1 MiB",
    "sobran": f"pasa de {MAX_COUNT} capturas",
    "no-png": "no es un PNG",
    "bloque": "lleva bloques que no son IHDR, IDAT e IEND, o bytes de más",
    "crc": "un bloque no cuadra con su CRC",
    "cabecera": "no es RGB ni RGBA de 8 bits sin entrelazar",
    "dimensiones": f"pasa de {MAX_WIDTH}×{MAX_HEIGHT} píxeles",
    "datos": "los datos de la imagen no cuadran con su cabecera",
    "demasiadas": f"la carpeta tiene más de {MAX_ENTRIES} entradas",
    "sin-enlace": "el informe no la enlaza",
    "commit": "no se pudo hacer el commit de las capturas: la rama sube sin ellas",
}
"""Why a capture is rejected, by its code, in Spanish."""


@dataclass(frozen=True)
class Capture:
    """A capture that keeps every rule."""

    name: str
    data: bytes


@dataclass(frozen=True)
class Rejected:
    """A capture that breaks a rule; ``name`` is ``None`` if it is not valid."""

    name: str | None
    reason: str

    def text(self) -> str:
        """``«x.png»: why``, or how many invalid names, in Spanish."""
        who = f"«{self.name}»" if self.name is not None else "un fichero"
        return f"{who}: {REASONS[self.reason]}"


@dataclass(frozen=True)
class Folder:
    """What a folder of captures holds: the good ones, in name order, and the rest."""

    accepted: tuple[Capture, ...] = ()
    rejected: tuple[Rejected, ...] = ()


def check_png(data: bytes) -> str | None:
    """The code of the first rule ``data`` breaks, or ``None`` if it keeps them all."""
    if len(data) > MAX_BYTES:
        return "grande"
    if not data.startswith(SIGNATURE):
        return "no-png"
    chunks: list[tuple[bytes, bytes]] = []
    position = len(SIGNATURE)
    while position < len(data):
        if position + 12 > len(data):
            return "bloque"
        length = int.from_bytes(data[position : position + 4])
        kind = data[position + 4 : position + 8]
        end = position + 12 + length
        if length > _MAX_CHUNK or end > len(data):
            return "bloque"
        body = data[position + 8 : end - 4]
        if zlib.crc32(kind + body) != int.from_bytes(data[end - 4 : end]):
            return "crc"
        chunks.append((kind, body))
        position = end
        if kind == b"IEND":
            break
    kinds = [kind for kind, _ in chunks]
    if (
        position != len(data)
        or len(kinds) < 3
        or kinds[0] != b"IHDR"
        or kinds[-1] != b"IEND"
        or any(kind != b"IDAT" for kind in kinds[1:-1])
        or chunks[-1][1]
    ):
        return "bloque"
    header = chunks[0][1]
    if len(header) != _HEADER.size:
        return "cabecera"
    width, height, depth, color, compression, method, interlace = _HEADER.unpack(header)
    if depth != 8 or color not in _PIXEL_BYTES or compression or method or interlace:
        return "cabecera"
    if not (1 <= width <= MAX_WIDTH and 1 <= height <= MAX_HEIGHT):
        return "dimensiones"
    stride = 1 + width * _PIXEL_BYTES[color]
    expected = height * stride
    inflater = zlib.decompressobj()
    try:
        rows = inflater.decompress(
            b"".join(body for _, body in chunks[1:-1]), expected + 1
        )
    except zlib.error:
        return "datos"
    if (
        len(rows) != expected
        or not inflater.eof
        or inflater.unused_data
        or inflater.unconsumed_tail
        or any(rows[row * stride] > 4 for row in range(height))
    ):
        return "datos"
    return None


def read_folder(path: Path) -> Folder:
    """The captures of ``path``; an empty :class:`Folder` if it does not exist.

    Raises :class:`menairos.safe_read.NotReadable` if ``path`` goes through a
    link or something that is not a folder.
    """
    try:
        folder = open_folder_no_follow(path)
    except FileNotFoundError:
        return Folder()
    try:
        with os.scandir(folder) as entries:
            names: list[str] = []
            for entry in entries:
                names.append(entry.name)
                if len(names) > MAX_ENTRIES:
                    return Folder((), (Rejected(None, "demasiadas"),))
        accepted: list[Capture] = []
        rejected: list[Rejected] = []
        for name in sorted(names):
            if not NAME.fullmatch(name):
                rejected.append(Rejected(None, "nombre"))
                continue
            data, reason = _read(folder, name)
            if reason is None and data is not None:
                reason = check_png(data)
            if reason is None and len(accepted) == MAX_COUNT:
                reason = "sobran"
            if reason is not None or data is None:
                rejected.append(Rejected(name, reason or "no-regular"))
            else:
                accepted.append(Capture(name, data))
        return Folder(tuple(accepted), tuple(rejected))
    finally:
        os.close(folder)


def _read(folder: int, name: str) -> tuple[bytes | None, str | None]:
    """The bytes of ``name`` in ``folder``, or why not (not a regular file, too big)."""
    try:
        file = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except OSError:
        # A link, a folder, a socket, one that went away or cannot be read: it
        # is that capture's problem, not the others'.
        return None, "no-regular"
    try:
        status = os.fstat(file)
        if not stat.S_ISREG(status.st_mode):
            return None, "no-regular"
        if status.st_size > MAX_BYTES:
            return None, "grande"
        with os.fdopen(file, "rb", closefd=False) as reader:
            data = reader.read(MAX_BYTES + 1)
        return data, ("grande" if len(data) > MAX_BYTES else None)
    finally:
        os.close(file)


def write_folder(path: Path, captures: tuple[Capture, ...]) -> None:
    """Leave exactly ``captures`` in ``path``, creating it.

    Only files with a valid name are removed first: anything else in the folder
    stays as it is.
    """
    path.mkdir(parents=True, exist_ok=True)
    for old in path.iterdir():
        if NAME.fullmatch(old.name) and (old.is_file() or old.is_symlink()):
            old.unlink()
    for capture in captures:
        (path / capture.name).write_bytes(capture.data)
