"""Tests del filtro de las órdenes denegadas (T-01 del hito 2).

Las claves son falsas y se montan al ejecutar: ninguna está escrita entera en el
fichero, para que el propio escáner de secretos del repo no salte.
"""

import base64
import hashlib
import string
import time

import pytest

from menairos import redaction
from menairos.redaction import HIDDEN, ORDER_MAX, OTHER, asked, clean, program

ALFA = string.ascii_letters + string.digits


def _azar(semilla: str, n: int, alfabeto: str = ALFA) -> str:
    """``n`` caracteres de ``alfabeto``, siempre los mismos para una semilla."""
    digest = hashlib.shake_256(semilla.encode()).digest(n)
    return "".join(alfabeto[b % len(alfabeto)] for b in digest)


CLAVES = {
    "github": "ghp_" + _azar("a", 36),
    "github-fina": "github_pat_" + _azar("b", 22) + "_" + _azar("c", 59),
    "actions": "ghs_" + _azar("d", 36),
    "anthropic": "sk-ant-" + "oat01-" + _azar("e", 80),
    "openai": "sk-" + "proj-" + _azar("f", 48),
    "aws-id": "AKIA" + _azar("g", 16, string.ascii_uppercase + string.digits),
    "aws-secreta": _azar("h", 18) + "/" + _azar("i", 12) + "+" + _azar("j", 8),
    "google": "AIza" + _azar("k", 35),
    "slack": "xoxb-" + _azar("l", 12, string.digits) + "-" + _azar("m", 24),
    "jwt": f"eyJ{_azar('n', 20)}.eyJ{_azar('o', 30)}.{_azar('p', 43)}",
    "hexadecimal": hashlib.sha256(b"q").hexdigest(),
    "base64": base64.b64encode(hashlib.sha384(b"r").digest()).decode(),
}
CORTA = "hunter2"

CON_NOMBRE = [
    "curl -H 'Authorization: Bearer {}' https://ejemplo.org",
    'curl -H "X-Api-Key: {}" https://ejemplo.org',
    "export API_KEY={}",
    "MI_TOKEN='{}' npm publish",
    "git clone https://u:{}@example.com/a/b",
    "herramienta --password {}",
    "herramienta --password={} --otra",
    "curl " + "-u usuario:{} https://ejemplo.org",
    'curl -d \'{{"password": "{}"}}\' https://ejemplo.org',
    'curl -d "{{\\"password\\": \\"{}\\"}}" https://ejemplo.org',
    "curl 'https://ejemplo.org/?key={}'",
    "echo //registry.example.org/:_authToken={} >> .npmrc",
    # Los de la revisión: la palabra que se ocultaba no era la clave.
    'curl -H "Authorization: ApiKey {}" https://ejemplo.org',
    'curl -H \'Authorization: Digest username="u", response="{}"\' https://a.org',
    "curl -H Authorization:\\ ApiKey\\ {} https://ejemplo.org",
    'curl -d \'{{"Authorization": "ApiKey {}"}}\' https://ejemplo.org',
    'bash -c "curl -H \\"Authorization: ApiKey {}\\" https://ejemplo.org"',
    'curl -H "X-Api-Key: una {}" https://ejemplo.org',
    "http --auth-type basic --password {} ejemplo.org",
    "herramienta --token --password {}",
    "echo 'Bearer {}'",
    "echo Authorization: Digest {} >> cabeceras",
    'curl -H "Cookie: sesion={}" https://ejemplo.org',
    "curl -sSu " + "admin:{} https://ejemplo.org",
    "curl " + "-uadmin:{} https://ejemplo.org",
    "curl " + '-u "admin:una {}" https://ejemplo.org',
    "DB_PASS={} npm test",
    "mysql --pass={}",
    "mysql --pass '{}'",
    "programa --dbPass {0} --accessKey={0}",
    'herramienta --password "una clave {}" x',
    "herramienta --password una\\ {}",
    "herramienta --password \\\n  {}",
    "herramienta --password   \t {}",
    "herramienta --password 'una'\"{}\"",
]
SIN_NOMBRE = [
    "printf '%s' {} | base64",
    "echo " + "y " * 92 + "{}",  # el recorte cae dentro de la clave
    "echo \x1b[31m{}\x1b[0m",
]


def _trozos(clave: str, n: int = 8) -> set[str]:
    return {clave[i : i + n] for i in range(max(1, len(clave) - n + 1))}


@pytest.mark.parametrize("formato", CLAVES)
@pytest.mark.parametrize("orden", CON_NOMBRE + SIN_NOMBRE)
def test_ninguna_clave_sale_ni_en_parte(formato: str, orden: str) -> None:
    clave = CLAVES[formato]
    limpia = clean(orden.format(clave))
    assert not [t for t in _trozos(clave) if t in limpia]
    assert len(limpia) <= ORDER_MAX


@pytest.mark.parametrize("orden", CON_NOMBRE)
def test_con_un_nombre_delante_tampoco_sale_una_corta(orden: str) -> None:
    assert CORTA not in clean(orden.format(CORTA))


@pytest.mark.parametrize("cierre", ["-----END RSA PRIVATE KEY-----' > k", ""])
def test_una_clave_pem_desaparece_entera(cierre: str) -> None:
    cuerpo = "\n".join(_azar(str(n), 64) for n in range(5))
    pem = f"-----BEGIN RSA PRIVATE KEY-----\n{cuerpo}\n"
    limpia = clean(f"echo '{pem}{cierre}")
    assert limpia.startswith(f"echo '{HIDDEN}")
    assert "PRIVATE" not in limpia and cuerpo[:8] not in limpia


@pytest.mark.parametrize(
    "orden",
    [
        "python3 -c 'print(1)'",
        "npm install --save-dev vitest",
        "cat docs/specs/hito-2.tareas.yaml | head -50",
        "uv run pytest tests/test_hechos_sesion.py -k denegaciones",
        "find . -name '*.py' -exec wc -l {} +",
        "curl -s https://docs.python.org/3/library/re.html",
    ],
)
def test_una_orden_corriente_se_lee_entera(orden: str) -> None:
    assert clean(orden) == orden


def test_va_en_una_linea_y_sin_caracteres_que_no_se_imprimen() -> None:
    limpia = clean("ls\n::error::x\r\n\ud83d\x1b[31m\u202eb\t c")
    assert limpia == "ls ::error::x [31m b c"
    limpia.encode("utf-8")


def test_se_recorta_a_doscientos_caracteres() -> None:
    assert clean("a " * 100) == ("a " * 100).strip()
    larga = clean("á " * 300)
    assert len(larga) == ORDER_MAX and larga.endswith("…")


def test_una_clave_partida_por_el_limite_de_lectura_no_sale() -> None:
    """Lo de antes se oculta entero, así que el límite queda a la vista."""
    relleno = "TOKEN='" + "x" * (redaction.READ_MAX - 20) + "' "
    clave = CLAVES["github"]
    assert len(relleno) < redaction.READ_MAX < len(relleno + clave)
    limpia = clean(relleno + clave)
    assert not [t for t in _trozos(clave, 4) if t in limpia]
    assert clean("x" * 5000) == HIDDEN


@pytest.mark.parametrize("cola", ["", " " * 2000, "=" * 2000, "'", " x"])
@pytest.mark.parametrize(
    "trozo",
    ["a", "a.", "a-", "token", "token-", "token ", "token=", "key=", "-u", "-u ", "u:"]
    + ["'", '"', "\\", '\\"', "'\"", "://", "a://", "authorization:", "basic "]
    + ["-----BEGIN ", "-----BEGIN PRIVATE KEY", "sk-", "pass_", "A1", "\\\n"],
)
def test_una_orden_enorme_no_tarda(trozo: str, cola: str) -> None:
    """El texto es del modelo, y la entrega espera a que se filtre."""
    inicio = time.monotonic()
    clean(trozo * 100_000)
    justo = redaction.READ_MAX - len(cola)
    clean((trozo * redaction.READ_MAX)[:justo] + cola)
    assert time.monotonic() - inicio < 0.5


def test_lo_que_no_es_la_clave_se_sigue_leyendo() -> None:
    assert clean("curl -sSu a:hunter2 https://a.org") == (
        f"curl -sSu {HIDDEN} https://a.org"
    )
    assert clean('curl -H "X-Api-Key: uno dos" https://a.org') == (
        f'curl -H "X-Api-Key: {HIDDEN} https://a.org'
    )
    assert clean("http --auth-type basic --password hunter2 a.org") == (
        f"http --auth-type {HIDDEN} --password {HIDDEN} a.org"
    )
    assert clean("sort -u a.txt b.txt") == "sort -u a.txt b.txt"


# ── Qué se pidió ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("herramienta", "entrada", "esperado"),
    [
        ("Bash", {"command": "ls", "description": "d"}, "ls"),
        ("Write", {"file_path": "/a", "content": "secreto"}, "/a"),
        ("Edit", {"file_path": "/a", "new_string": "secreto"}, "/a"),
        ("NotebookEdit", {"notebook_path": "/n", "new_source": "secreto"}, "/n"),
        ("WebFetch", {"url": "https://a.org", "prompt": "secreto"}, "https://a.org"),
        ("Grep", {"pattern": "x"}, "x"),
        ("WebSearch", {"query": "q"}, "q"),
        ("Skill", {"skill": "s", "args": "secreto"}, "s"),
        ("Agent", {"prompt": "secreto"}, ""),
        ("Bash", {"file_path": "/a"}, ""),
        ("Bash", {"command": 3}, ""),
        ("Bash", "ls", ""),
        ("Bash", None, ""),
    ],
)
def test_de_cada_herramienta_solo_lo_que_se_pidio(
    herramienta: str, entrada: object, esperado: str
) -> None:
    assert asked(herramienta, entrada) == esperado


# ── El programa ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("orden", "esperado"),
    [
        ("npm install x", "npm"),
        ("  curl -s https://a.org", "curl"),
        ("/usr/bin/curl -s x", "curl"),
        ("./scripts/n1.sh tests", "n1.sh"),
        ("python3.14 -c 1", "python3.14"),
        ("g++ a.cc", "g++"),
        ("TOKEN=abc npm i", OTHER),
        ('P="a hunter2 b" npm i', OTHER),
        ("X=$(echo hunter2 x) npm", OTHER),
        (CLAVES["github"], OTHER),
        ("sk-ant-" + "oat01-abc1 x", OTHER),
        ("$(cat k)", OTHER),
        ("(cd a && npm i)", OTHER),
        ("https://u:clave@a.org", OTHER),
        ("\x1b[31mnpm", OTHER),
        ("n" * 31, OTHER),
        ("ñu", OTHER),
        ("npm\x00", OTHER),
        ("", OTHER),
        ("  ", OTHER),
    ],
)
def test_el_programa_es_la_primera_palabra_y_nada_mas(
    orden: str, esperado: str
) -> None:
    assert program(orden) == esperado
