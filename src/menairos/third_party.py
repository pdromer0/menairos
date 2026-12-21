"""Third-party plugins pinned to a commit (T-13 of milestone 2).

``plugins_terceros`` of ``menairos.toml`` lists plugins of other people, each
from a public GitHub repo at a full commit, with the folder (``ruta``) of the
plugin or of a loose skill, the modes it loads in and, when it brings code that
runs outside the sandbox, the commit Pedro authorised (``codigo_revisado``).

The admission table of ``hito-2.md`` («Plugins de terceros»), for a plugin whose
list has the session's mode (in any other mode it is skipped):

* with its commit and nothing outside the sandbox, or with its code authorised
  for that very commit: it loads;
* with its commit and code not authorised (or authorised for another commit),
  or when its commit cannot be had: an automatic session does not start, and a
  manual or didactic one does not get it; both say which and why.

What counts as code outside the sandbox (decision of Pedro, P2): hooks (also in
the frontmatter of a skill, a command or an agent), MCP and LSP servers and
monitors; ``allowed-tools`` in a frontmatter, which widens the permissions, counts
too, and so do the executables of ``bin/``: they go into the PATH of Bash, where a
``bin/git`` would stand in for an allowed order (decision of Pedro, after the
review). ``dependencies`` (other plugins, not pinned) and a ``settings.json`` at the
root of the plugin (its ``agent`` replaces the main thread: a whole workflow) are
never admitted. Injected ``!`…``` orders run through Bash, inside the sandbox and
the permissions: they are only reported.

How a plugin is had: a new empty repository fetches the exact commit with no
blobs, checks ``FETCH_HEAD`` is that commit and that it is an ancestor of the
default branch (GitHub also serves by SHA the objects of the forks, P10), lists
the folder and fetches its blobs in one go. git runs with an environment of its
own: no global or system configuration, no credentials or prompts, no hooks, no
LFS and only ``https``. Nothing is checked out: links, submodules and anything
that is not a regular file are refused.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from menairos.schemas import apply_defaults, validate

GITHUB_URL = "https://github.com/"
"""Where every plugin comes from. Tests replace it, and :data:`PROTOCOL`, with
a local repository; nothing else does."""
PROTOCOL = "https"
"""The only protocol git may use."""
MARKETPLACE = "menairos-terceros"
"""The marketplace the automatic session gets the plugins from."""
MARK = ".menairos-terceros.json"
"""What a materialised plugin came from, with the hash of each of its files."""
MODES = ("automatico", "manual", "didactico")
LOCAL_MODES = ("manual", "didactico")
FILES_MAX = 2000
BYTES_MAX = 20 * 1024 * 1024
GIT_TIMEOUT = 120
"""Seconds for each git order."""
OIDS_PER_FETCH = 500

LOAD = "carga"
SKIP = "omitido"
BLOCK = "bloqueado"

PLUGIN_MANIFEST = ".claude-plugin/plugin.json"
SKILL_FILE = "SKILL.md"
_FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_TOP_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)[ \t]*:", re.MULTILINE)
_INJECTED = re.compile(r"!`[^`\n]+`")
_REGULAR = {"100644": False, "100755": True}
_BAD_PARTS = frozenset({"", ".", "..", ".git"})
"""Parts of a path a plugin may not have: it could write outside its folder."""

# What needs codigo_revisado, by its name in the messages.
HOOKS = "hooks"
MCP = "servidores MCP"
LSP = "servidores LSP"
MONITORS = "monitores"
ALLOWED_TOOLS = "allowed-tools"
BIN = "ejecutables en bin/"
# Only reported: they run through Bash.
INJECTED = "órdenes !`…`"


class Unobtainable(Exception):
    """The commit of a plugin cannot be had; the message says why, in Spanish."""


@dataclass(frozen=True)
class Plugin:
    """An entry of ``plugins_terceros`` (or ``plugins_recomendados``)."""

    name: str
    repo: str
    commit: str
    path: str
    modes: tuple[str, ...]
    reviewed: str | None = None

    @classmethod
    def from_entry(cls, entry: Mapping[str, Any]) -> Plugin:
        return cls(
            name=entry["nombre"],
            repo=entry["repo"],
            commit=entry["commit"],
            path=entry["ruta"],
            modes=tuple(entry["modos"]),
            reviewed=entry.get("codigo_revisado"),
        )

    @property
    def where(self) -> str:
        """``repo@commit`` and the folder, as the messages show it."""
        folder = "" if self.path == "." else f" ({self.path})"
        return f"{self.repo}@{self.commit}{folder}"

    @property
    def fingerprint(self) -> str:
        """What tells two copies apart: repo, commit and folder."""
        text = f"{self.repo}\n{self.commit}\n{self.path}"
        return hashlib.sha256(text.encode()).hexdigest()[:16]


def plugins(config: Mapping[str, Any]) -> tuple[Plugin, ...]:
    """The plugins of a valid ``menairos.toml``."""
    return tuple(Plugin.from_entry(e) for e in config.get("plugins_terceros", ()))


@dataclass(frozen=True)
class File:
    """A regular file of a plugin."""

    data: bytes
    executable: bool = False


type Files = dict[str, File]
"""A plugin's files by their path inside it, with ``/``."""


@dataclass(frozen=True)
class Contents:
    """What a plugin brings, laid out as it loads."""

    code: tuple[str, ...]
    """What runs outside the sandbox or widens the permissions."""
    refused: tuple[str, ...]
    """Why it is never admitted."""
    reported: tuple[str, ...]
    """What runs inside the sandbox: only said."""


@dataclass(frozen=True)
class Decision:
    """What happens to a plugin in a mode."""

    outcome: str
    reason: str = ""


# ── git ─────────────────────────────────────────────────────────────────────


def git_env(home: Path) -> dict[str, str]:
    """The environment of git: only what it needs, nothing of the user's."""
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(home),
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ASKPASS": "",
        "SSH_ASKPASS": "",
        "GIT_LFS_SKIP_SMUDGE": "1",
    }


def git_config() -> tuple[str, ...]:
    """The ``-c`` options of every git order."""
    return (
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "credential.helper=",
        "-c",
        "protocol.allow=never",
        "-c",
        f"protocol.{PROTOCOL}.allow=always",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "fetch.recurseSubmodules=false",
        "-c",
        "transfer.fsckObjects=true",
    )


@dataclass
class _Git:
    repo: Path
    env: dict[str, str]

    def __call__(
        self, *args: str, stdin: bytes | None = None, lazy: bool = True
    ) -> bytes:
        env = self.env if lazy else {**self.env, "GIT_NO_LAZY_FETCH": "1"}
        try:
            done = subprocess.run(
                ["git", *git_config(), "-C", str(self.repo), *args],
                input=stdin,
                capture_output=True,
                env=env,
                timeout=GIT_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise Unobtainable(f"git {args[0]} tardó más de {GIT_TIMEOUT} s") from None
        except OSError as error:
            raise Unobtainable(f"no se pudo lanzar git: {error.strerror}") from None
        if done.returncode != 0:
            raise _GitFailed(args[0], done.returncode, done.stderr)
        return done.stdout


class _GitFailed(Unobtainable):
    def __init__(self, order: str, code: int, stderr: bytes) -> None:
        self.code = code
        lines = stderr.decode("utf-8", "replace").strip().splitlines()
        last = lines[-1].strip() if lines else f"salió con {code}"
        super().__init__(f"git {order}: {last[:200]}")


def fetch(plugin: Plugin, work: Path) -> Files:
    """The files of ``plugin``'s folder at its commit; ``work`` is an empty folder.

    Raises :class:`Unobtainable` with the reason when the commit cannot be had,
    is not of the default branch, or the folder is missing or not allowed.
    """
    url = f"{GITHUB_URL}{plugin.repo}.git"
    repo = work / "repo"
    home = work / "casa"
    home.mkdir(parents=True, exist_ok=True)
    git = _Git(work, git_env(home))
    try:
        git("init", "-q", str(repo))
    except _GitFailed as error:
        raise Unobtainable(f"no se pudo preparar el repositorio: {error}") from None
    git = _Git(repo, git.env)
    git("remote", "add", "origin", url)
    try:
        git(
            "fetch",
            "-q",
            "--depth",
            "1",
            "--no-tags",
            "--filter=blob:none",
            "origin",
            plugin.commit,
        )
    except _GitFailed as error:
        raise Unobtainable(
            f"no se pudo obtener el commit {plugin.commit} de {plugin.repo} ({error})"
        ) from None
    got = git("rev-parse", "--verify", "FETCH_HEAD^{commit}").decode().strip()
    if got != plugin.commit:
        raise Unobtainable(f"git trajo {got[:40]}, no el commit {plugin.commit}")
    _check_ancestor(git, plugin)
    entries = _entries(git, plugin)
    return _read(git, plugin, entries)


def _check_ancestor(git: _Git, plugin: Plugin) -> None:
    """The commit has to be in the history of the repo's default branch."""
    try:
        git("fetch", "-q", "--no-tags", "--filter=tree:0", "origin", "HEAD")
    except _GitFailed as error:
        raise Unobtainable(
            f"no se pudo leer la rama por defecto de {plugin.repo} ({error})"
        ) from None
    try:
        git(
            "merge-base",
            "--is-ancestor",
            plugin.commit,
            "FETCH_HEAD",
            lazy=False,
        )
    except _GitFailed as error:
        if error.code != 1:
            raise
        raise Unobtainable(
            f"el commit {plugin.commit} no está en la rama por defecto de "
            f"{plugin.repo}: puede ser de un fork"
        ) from None


def _entries(git: _Git, plugin: Plugin) -> list[tuple[str, bool, str]]:
    """``(path inside the folder, executable, blob)`` of each file of the folder."""
    spec = () if plugin.path == "." else ("--", plugin.path)
    out = git("ls-tree", "-r", "-z", "--full-tree", plugin.commit, *spec)
    prefix = "" if plugin.path == "." else plugin.path + "/"
    entries: list[tuple[str, bool, str]] = []
    for raw in out.split(b"\0"):
        if not raw:
            continue
        try:
            record = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise Unobtainable(
                "un nombre de fichero no es UTF-8: no se admite"
            ) from None
        meta, _, full = record.partition("\t")
        mode, kind, oid = meta.split(" ")
        if not full.startswith(prefix):
            continue
        inside = full[len(prefix) :]
        if any(part.casefold() in _BAD_PARTS for part in inside.split("/")):
            raise Unobtainable(f"«{inside}» no es una ruta admitida")
        if kind != "blob" or mode not in _REGULAR:
            what = (
                "un enlace simbólico"
                if mode == "120000"
                else "un submódulo"
                if mode == "160000"
                else "algo que no es un fichero normal"
            )
            raise Unobtainable(f"«{inside}» es {what}: no se admite")
        entries.append((inside, _REGULAR[mode], oid))
    if not entries:
        raise Unobtainable(
            f"la carpeta «{plugin.path}» no está en el commit {plugin.commit}"
        )
    if len(entries) > FILES_MAX:
        raise Unobtainable(
            f"la carpeta tiene {len(entries)} ficheros; el máximo es {FILES_MAX}"
        )
    return entries


def _read(git: _Git, plugin: Plugin, entries: list[tuple[str, bool, str]]) -> Files:
    """Fetch the blobs in one go, then read them with no lazy fetch."""
    oids = sorted({oid for _, _, oid in entries})
    for start in range(0, len(oids), OIDS_PER_FETCH):
        try:
            git(
                "fetch",
                "-q",
                "--no-tags",
                "--no-write-fetch-head",
                "origin",
                *oids[start : start + OIDS_PER_FETCH],
            )
        except _GitFailed as error:
            raise Unobtainable(
                f"no se pudieron obtener los ficheros de {plugin.repo} ({error})"
            ) from None
    sizes = git(
        "cat-file", "--batch-check", stdin="\n".join(oids).encode(), lazy=False
    ).decode()
    total = 0
    for line in sizes.splitlines():
        parts = line.split()
        if len(parts) != 3 or parts[1] != "blob":
            raise Unobtainable(f"falta un fichero del commit: {line[:80]}")
        total += int(parts[2])
    if total > BYTES_MAX:
        raise Unobtainable(f"la carpeta ocupa {total} bytes; el máximo es {BYTES_MAX}")
    blobs = _blobs(
        git("cat-file", "--batch", stdin="\n".join(oids).encode(), lazy=False)
    )
    return {path: File(blobs[oid], executable) for path, executable, oid in entries}


def _blobs(out: bytes) -> dict[str, bytes]:
    blobs: dict[str, bytes] = {}
    at = 0
    while at < len(out):
        end = out.index(b"\n", at)
        oid, kind, size = out[at:end].decode().split(" ")
        if kind != "blob":
            raise Unobtainable(f"el objeto {oid} no es un fichero")
        start = end + 1
        blobs[oid] = out[start : start + int(size)]
        at = start + int(size) + 1
    return blobs


# ── What a plugin brings ───────────────────────────────────────────────────


def layout(plugin: Plugin, files: Files) -> Files:
    """The files as they load: a loose skill goes inside a plugin of its name.

    A folder with ``.claude-plugin/plugin.json`` is a plugin; one with a
    ``SKILL.md`` at its root, a skill. Anything else raises :class:`Unobtainable`.
    """
    if PLUGIN_MANIFEST in files:
        return dict(files)
    if SKILL_FILE in files:
        manifest = {
            "name": plugin.name,
            "description": (
                f"La skill de {plugin.where}, en un plugin que genera Menairos."
            ),
        }
        wrapped: Files = {
            PLUGIN_MANIFEST: File(
                (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
            )
        }
        for path, file in files.items():
            wrapped[f"skills/{plugin.name}/{path}"] = file
        return wrapped
    raise Unobtainable(
        f"«{plugin.path}» no es un plugin ({PLUGIN_MANIFEST}) ni una skill "
        f"({SKILL_FILE} en su raíz)"
    )


def inspect(plugin: Plugin, files: Files) -> Contents:
    """What the plugin laid out by :func:`layout` brings."""
    code: list[str] = []
    refused: list[str] = []
    reported: list[str] = []
    manifest = _manifest(files.get(PLUGIN_MANIFEST))
    if manifest is None:
        refused.append(f"{PLUGIN_MANIFEST} no es un objeto JSON")
        manifest = {}
    elif manifest.get("name") != plugin.name:
        refused.append(
            f"su plugin.json se llama «{_short(manifest.get('name'))}», no "
            f"«{plugin.name}»"
        )
    # Case folded: on a filesystem that ignores case (macOS), Claude Code
    # opening hooks/hooks.json would also find Hooks/Hooks.json.
    paths = {path.casefold() for path in files}
    frontmatter_keys: set[str] = set()
    for path, file in files.items():
        if path.casefold().endswith(".md"):
            keys = _frontmatter_keys(file.data)
            if keys is None:
                refused.append(f"el frontmatter de «{path}» no se puede leer")
            else:
                frontmatter_keys |= keys
    experimental = manifest.get("experimental")
    checks = (
        (
            HOOKS,
            "hooks/hooks.json" in paths
            or "hooks" in manifest
            or "hooks" in frontmatter_keys,
        ),
        (MCP, ".mcp.json" in paths or "mcpServers" in manifest),
        (LSP, ".lsp.json" in paths or "lspServers" in manifest),
        (
            MONITORS,
            "monitors/monitors.json" in paths
            or "monitors" in manifest
            or (isinstance(experimental, dict) and "monitors" in experimental),
        ),
        (ALLOWED_TOOLS, bool({"allowed-tools", "allowed_tools"} & frontmatter_keys)),
        (BIN, any(path.startswith("bin/") for path in paths)),
    )
    code = [name for name, found in checks if found]
    if "dependencies" in manifest:
        refused.append("declara dependencies: instalaría otros plugins sin fijar")
    if "settings.json" in paths:
        refused.append(
            "trae settings.json en su raíz: cambia el hilo principal de la sesión"
        )
    if any(
        _INJECTED.search(f.data.decode("utf-8", "replace"))
        for p, f in files.items()
        if p.endswith(".md")
    ):
        reported.append(INJECTED)
    return Contents(tuple(code), tuple(refused), tuple(reported))


def _manifest(file: File | None) -> dict[str, Any] | None:
    if file is None:
        return None
    try:
        value = json.loads(file.data.decode("utf-8-sig"))
    except UnicodeDecodeError, ValueError:
        return None
    return value if isinstance(value, dict) else None  # pyright: ignore[reportUnknownVariableType]


def _frontmatter_keys(data: bytes) -> set[str] | None:
    """The top keys of a Markdown frontmatter; ``None`` if it cannot be read.

    Read as YAML, as Claude Code does (a quoted key or a flow mapping is a key
    too), plus any line that looks like one, in case a laxer reader sees it.
    A frontmatter that is not a YAML mapping cannot be judged: ``None``.
    """
    text = data.decode("utf-8", "replace").lstrip("\ufeff")
    found = _FRONTMATTER.match(text)
    if found is None:
        return set()
    lines = {m.group(1) for m in _TOP_KEY.finditer(found.group(1))}
    try:
        parsed = yaml.safe_load(found.group(1))
    except yaml.YAMLError:
        return None
    if parsed is None:
        return lines
    if not isinstance(parsed, dict):
        return None
    return lines | {str(key) for key in parsed}  # pyright: ignore[reportUnknownVariableType]


def _short(value: object) -> str:
    return str(value)[:60]


def admit(plugin: Plugin, state: Contents | Unobtainable, mode: str) -> Decision:
    """The cell of the admission table for ``plugin`` in a session of ``mode``."""
    if mode not in plugin.modes:
        return Decision(SKIP, f"{mode} no está en sus modos")
    if isinstance(state, Unobtainable):
        return Decision(BLOCK, f"sin poder obtener su commit: {state}")
    if state.refused:
        return Decision(BLOCK, "no se admite: " + "; ".join(state.refused))
    if state.code:
        brings = _join(state.code)
        if plugin.reviewed is None:
            return Decision(BLOCK, f"trae {brings} y no tiene codigo_revisado")
        if plugin.reviewed != plugin.commit:
            return Decision(
                BLOCK,
                f"trae {brings} y su codigo_revisado ({plugin.reviewed}) es de otro "
                "commit",
            )
    return Decision(LOAD)


def _join(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " y " + items[-1]


def obtain(
    plugin: Plugin, parent: Path | None = None
) -> tuple[Files, Contents] | Unobtainable:
    """Fetch, lay out and inspect ``plugin`` in a temporary folder.

    ``parent`` is where the temporary folder goes (by default, the system's).
    """
    with tempfile.TemporaryDirectory(prefix="menairos-terceros-", dir=parent) as tmp:
        try:
            files = layout(plugin, fetch(plugin, Path(tmp)))
        except Unobtainable as error:
            return error
    return files, inspect(plugin, files)


# ── Materialise ─────────────────────────────────────────────────────────────


def blob_hash(data: bytes) -> str:
    """The SHA-1 git gives a file with this content."""
    return hashlib.sha1(
        b"blob %d\0" % len(data) + data, usedforsecurity=False
    ).hexdigest()


def write_plugin(plugin: Plugin, files: Files, target: Path) -> None:
    """Write the plugin into ``target``, a folder that must not exist yet."""
    target.mkdir(parents=True)
    for path, file in sorted(files.items()):
        full = target.joinpath(*path.split("/"))
        full.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(
            full,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o755 if file.executable else 0o644,
        )
        with os.fdopen(descriptor, "wb") as out:
            out.write(file.data)
    mark = {
        "repo": plugin.repo,
        "commit": plugin.commit,
        "ruta": plugin.path,
        "ficheros": {path: blob_hash(f.data) for path, f in sorted(files.items())},
    }
    (target / MARK).write_text(
        json.dumps(mark, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def write_marketplace(loaded: Sequence[tuple[Plugin, Files]], target: Path) -> None:
    """The marketplace of the automatic session, in ``target`` (new)."""
    target.mkdir(parents=True)
    for plugin, files in loaded:
        write_plugin(plugin, files, target / plugin.name)
    manifest = {
        "name": MARKETPLACE,
        "owner": {"name": "Menairos"},
        "plugins": [
            {"name": plugin.name, "source": f"./{plugin.name}"} for plugin, _ in loaded
        ],
    }
    folder = target / ".claude-plugin"
    folder.mkdir()
    (folder / "marketplace.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def read_copy(plugin: Plugin, folder: Path) -> Files | None:
    """The files of a materialised copy, if it is exactly what its mark says.

    ``None`` if the mark is of another repo, commit or folder, or a file is
    missing, changed, extra or not a regular one.
    """
    try:
        mark = json.loads((folder / MARK).read_text(encoding="utf-8"))
    except OSError, UnicodeDecodeError, ValueError:
        return None
    if not isinstance(mark, dict) or (
        mark.get("repo"),  # pyright: ignore[reportUnknownMemberType]
        mark.get("commit"),  # pyright: ignore[reportUnknownMemberType]
        mark.get("ruta"),  # pyright: ignore[reportUnknownMemberType]
    ) != (plugin.repo, plugin.commit, plugin.path):
        return None
    expected = mark.get("ficheros")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not isinstance(expected, dict):
        return None
    files: Files = {}
    for path in _walk(folder):
        if path is None:
            return None
        if path == MARK:
            continue
        full = folder.joinpath(*path.split("/"))
        try:
            data = full.read_bytes()
        except OSError:
            return None
        files[path] = File(data, os.access(full, os.X_OK))
    if {p: blob_hash(f.data) for p, f in files.items()} != expected:
        return None
    return files


def _walk(folder: Path) -> Iterable[str | None]:
    """Relative paths of the regular files; ``None`` for anything else."""
    for current, dirs, names in os.walk(folder):
        base = Path(current)
        for name in dirs:
            if (base / name).is_symlink():
                yield None
        for name in names:
            full = base / name
            if full.is_symlink() or not full.is_file():
                yield None
                continue
            yield full.relative_to(folder).as_posix()


# ── The three uses ──────────────────────────────────────────────────────────


def for_session(config: Mapping[str, Any], role: str) -> list[Any]:
    """The entries of ``plugins_terceros`` an automatic session of ``role`` loads.

    ``revisar`` loads none (P5): a review only reads, and its barrier is the
    narrowest one.
    """
    if role == "revisar":
        return []
    return [
        entry
        for entry in config.get("plugins_terceros", ())
        if "automatico" in entry["modos"]
    ]


@dataclass(frozen=True)
class SessionPlugins:
    """What the automatic session loads, or why it does not start."""

    loaded: tuple[Plugin, ...]
    blocked: tuple[tuple[Plugin, str], ...]
    skipped: tuple[Plugin, ...]


def prepare_session(
    config: Mapping[str, Any],
    target: Path,
    obtain_plugin: Callable[[Plugin], tuple[Files, Contents] | Unobtainable] = obtain,
) -> SessionPlugins:
    """The plugins of an automatic session, written as a marketplace in ``target``.

    Nothing is written if one is blocked (the session does not start) or none
    loads. ``target`` must not exist.
    """
    loaded: list[tuple[Plugin, Files]] = []
    blocked: list[tuple[Plugin, str]] = []
    skipped: list[Plugin] = []
    for plugin in plugins(config):
        if "automatico" not in plugin.modes:
            skipped.append(plugin)
            continue
        got = obtain_plugin(plugin)
        state = got if isinstance(got, Unobtainable) else got[1]
        decision = admit(plugin, state, "automatico")
        if decision.outcome == BLOCK:
            blocked.append((plugin, decision.reason))
        elif not isinstance(got, Unobtainable):
            loaded.append((plugin, got[0]))
    if loaded and not blocked:
        write_marketplace(loaded, target)
    return SessionPlugins(
        tuple(p for p, _ in loaded) if not blocked else (),
        tuple(blocked),
        tuple(skipped),
    )


def cache_root(home: Path) -> Path:
    """Where the copies of the manual and didactic sessions live."""
    return home / ".cache" / "menairos" / "terceros"


def cache_folder(plugin: Plugin, root: Path) -> Path:
    """The plugin's copy: what ``--plugin-dir`` gets."""
    return root / f"{plugin.name}-{plugin.fingerprint}"


@dataclass(frozen=True)
class Report:
    """One plugin: what it brings (or why it cannot be had) and each of its modes."""

    plugin: Plugin
    state: Contents | Unobtainable
    decisions: Mapping[str, Decision] = field(default_factory=dict[str, Decision])
    written: bool = False

    @property
    def blocked(self) -> list[str]:
        """The modes it is blocked in (all of its list, or none)."""
        return [m for m, d in self.decisions.items() if d.outcome == BLOCK]


def prepare_local(
    config: Mapping[str, Any],
    root: Path,
    write: bool,
    obtain_plugin: Callable[[Plugin], tuple[Files, Contents] | Unobtainable] = obtain,
) -> list[Report]:
    """Every plugin with the decision in each of its modes (``entorno repo``).

    A plugin of the manual or didactic mode with a right copy in ``root`` is not
    fetched again. With ``write``, an admitted one without it gets its copy; a
    blocked one never does, and an old copy of it stays where it is:
    :func:`local_dirs` checks it again before giving it to a session. Without
    ``write`` (``--comprobar``) nothing is written.
    """
    reports: list[Report] = []
    for plugin in plugins(config):
        local = any(m in plugin.modes for m in LOCAL_MODES)
        folder = cache_folder(plugin, root)
        copy = read_copy(plugin, folder) if local else None
        got: tuple[Files, Contents] | Unobtainable
        got = (
            (copy, inspect(plugin, copy)) if copy is not None else obtain_plugin(plugin)
        )
        state = got if isinstance(got, Unobtainable) else got[1]
        decisions = {m: admit(plugin, state, m) for m in plugin.modes}
        written = False
        if (
            write
            and local
            and copy is None
            and not isinstance(got, Unobtainable)
            and all(d.outcome == LOAD for d in decisions.values())
        ):
            _replace_copy(plugin, got[0], folder)
            written = True
        reports.append(Report(plugin, state, decisions, written))
    return reports


def _replace_copy(plugin: Plugin, files: Files, folder: Path) -> None:
    """Write the copy next to ``folder`` and put it in its place."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{plugin.name}-", dir=folder.parent))
    try:
        staging.rmdir()
        write_plugin(plugin, files, staging)
        if folder.exists() or folder.is_symlink():
            if folder.is_symlink() or not folder.is_dir():
                folder.unlink()
            else:
                shutil.rmtree(folder)
        staging.rename(folder)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def local_dirs(
    config: Mapping[str, Any], mode: str, root: Path
) -> tuple[list[Path], list[str]]:
    """The ``--plugin-dir`` of a session of ``mode``, and why the rest are not.

    No network: only copies that are exactly what their mark says count, and
    they are inspected again.
    """
    folders: list[Path] = []
    warnings: list[str] = []
    for plugin in plugins(config):
        if mode not in plugin.modes:
            continue
        folder = cache_folder(plugin, root)
        files = read_copy(plugin, folder)
        if files is None:
            warnings.append(
                f"{plugin.name} ({plugin.where}) no se habilita: sin preparar "
                "(«menairos entorno repo» deja su copia)"
            )
            continue
        decision = admit(plugin, inspect(plugin, files), mode)
        if decision.outcome == LOAD:
            folders.append(folder)
        else:
            warnings.append(f"{plugin.name} no se habilita: {decision.reason}")
    return folders, warnings


MAIN_CONFIG = "origin/main:menairos.toml"
"""What ``git show`` reads: the configuration that went through Pedro."""


MAIN_REF = "refs/remotes/origin/main"
NO_FILE = ""
"""What :func:`read_main` gives when ``origin/main`` exists without the file."""


def read_main(git: Callable[..., tuple[int, str]]) -> str | None:
    """The text of :data:`MAIN_CONFIG`; ``None`` only if there is no ``origin/main``.

    ``git`` runs git in the project and gives its exit code and output. With
    ``origin/main`` but no file to read (any failure of ``git show``), it is
    :data:`NO_FILE`: then no plugin counts, never the disk's.
    """
    code, _ = git("rev-parse", "-q", "--verify", f"{MAIN_REF}^{{commit}}")
    if code != 0:
        return None
    code, out = git("show", MAIN_CONFIG)
    return out if code == 0 else NO_FILE


def git_in(root: Path) -> Callable[..., tuple[int, str]]:
    """``git`` for :func:`read_main`, in ``root``, with ``subprocess``."""

    def run(*args: str) -> tuple[int, str]:
        try:
            done = subprocess.run(
                ["git", "-C", str(root), *args],
                capture_output=True,
                timeout=GIT_TIMEOUT,
                check=False,
            )
        except OSError, subprocess.TimeoutExpired:
            return 1, ""
        return done.returncode, done.stdout.decode("utf-8", "replace")

    return run


def main_config(
    shown: str | None, disk: Mapping[str, Any]
) -> tuple[Mapping[str, Any], list[str]]:
    """The ``plugins_terceros`` that count in local: those of ``origin/main``.

    ``shown`` is what :func:`read_main` gives and
    ``disk`` the ``menairos.toml`` of the working copy, with its defaults. Only
    ``main`` went through Pedro (it is a protected path), so a branch cannot
    authorise code (P9). Without ``origin/main`` (a project not pushed yet) the
    disk counts, with a warning; with a ``menairos.toml`` there that is not
    valid, no plugin does.
    """
    if shown is None:
        return disk, [
            "no hay origin/main: los plugins de terceros salen del menairos.toml del "
            "disco"
        ]
    if shown == NO_FILE:
        return {"plugins_terceros": []}, [
            "origin/main no tiene un menairos.toml que se pueda leer: no se habilita "
            "ningún plugin de terceros"
        ]
    try:
        document = tomllib.loads(shown.removeprefix("\ufeff"))
    except tomllib.TOMLDecodeError as error:
        return {"plugins_terceros": []}, [
            f"el menairos.toml de origin/main no se puede leer ({error}): no se "
            "habilita ningún plugin de terceros"
        ]
    if validate("menairos", document):
        return {"plugins_terceros": []}, [
            "el menairos.toml de origin/main no es válido: no se habilita ningún "
            "plugin de terceros"
        ]
    main = apply_defaults("menairos", document)
    warnings: list[str] = []
    if main["plugins_terceros"] != disk.get("plugins_terceros", []):
        warnings.append(
            "plugins_terceros del disco no es el de origin/main: vale el de main"
        )
    return main, warnings
