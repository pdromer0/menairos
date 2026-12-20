"""Las provocaciones de ``menairos entorno comprobaciones`` (T-13, hito-0.md 3.6).

La clave falsa tiene el formato de un proveedor real, es nueva en cada llamada y
no está entera en el código; y la tabla de fallos cubre justo las comprobaciones
de los manifiestos que se provocan (las de GitHub se leen).
"""

import re
from pathlib import Path

import pytest

from menairos import stacks
from menairos.environment import provocations
from menairos.environment.provocations import FAULTS, fake_key, fault_for, hide

LOCALES = ("pre-commit", "n3")
FORMATO_GITLEAKS = re.compile(r"ghp_[0-9a-zA-Z]{36}")


def _comprobaciones() -> list[tuple[str, stacks.Check]]:
    return [
        (nombre, comprobacion)
        for nombre in stacks.available()
        for comprobacion in stacks.load(nombre).checks
    ]


def test_la_clave_tiene_el_formato_de_la_regla_github_pat() -> None:
    assert FORMATO_GITLEAKS.fullmatch(fake_key())


def test_la_clave_se_inventa_en_cada_llamada() -> None:
    assert len({fake_key() for _ in range(50)}) == 50


def test_la_clave_supera_la_entropia_que_pide_gitleaks() -> None:
    entropias = [provocations.entropy(fake_key()) for _ in range(500)]
    assert min(entropias) > provocations.KEY_MIN_ENTROPY


def test_el_codigo_no_lleva_una_clave_entera() -> None:
    """Gitleaks marcaría el propio código: el prefijo y el cuerpo van aparte."""
    codigo = Path(provocations.__file__).read_text(encoding="utf-8")
    assert not re.search(r"ghp_[0-9a-zA-Z]{20,}", codigo)
    assert FORMATO_GITLEAKS.search(codigo) is None


def test_cada_clave_falsa_cae_en_el_fichero_y_se_oculta() -> None:
    fallo = fault_for("base", "clave-falsa")
    assert fallo is not None and fallo.secret is not None
    assert fallo.secret in fallo.bad and fallo.secret not in fallo.good
    otra = fault_for("base", "clave-falsa")
    assert otra is not None and otra.secret != fallo.secret
    visto = hide(f"hallado {fallo.secret} y {fallo.secret}", [fallo.secret])
    assert fallo.secret not in visto and provocations.HIDDEN in visto


def test_la_tabla_cubre_las_comprobaciones_locales_de_los_manifiestos() -> None:
    locales = {
        (plantilla, c.name)
        for plantilla, c in _comprobaciones()
        if c.caught_by in LOCALES
    }
    assert locales == set(FAULTS)


def test_las_de_github_no_se_provocan() -> None:
    remotas = {c.name for _, c in _comprobaciones() if c.caught_by == "github"}
    assert remotas == {"check-obligatorio", "push-a-main"}
    assert not any(nombre in remotas for _, nombre in FAULTS)


def test_una_comprobacion_sin_entrada_no_tiene_fallo() -> None:
    assert fault_for("base", "no-existe") is None
    assert fault_for("no-existe", "formato") is None


@pytest.mark.parametrize("clave", sorted(FAULTS))
def test_cada_fallo_cambia_el_texto_y_cae_dentro_de_lo_que_mira_su_herramienta(
    clave: tuple[str, str],
) -> None:
    fallo = fault_for(*clave)
    assert fallo is not None
    assert fallo.bad != fallo.good
    assert not fallo.path.startswith(("/", "../")) and ".." not in fallo.path.split("/")
    if clave[0] != "python-uv":
        return  # las de typescript-node, en test_typescript_node.py
    if clave[1] in ("formato", "tipos"):
        assert fallo.path.startswith("src/")  # el include de pyright
    if clave[1] == "test-que-falla":
        assert fallo.path.startswith("tests/")
        assert fallo.evidence == f"FAILED {fallo.path}::test_comprobacion"


def test_toda_plantilla_de_lenguaje_con_comprobaciones_locales_tiene_su_runner() -> (
    None
):
    for plantilla in {p for p, _ in FAULTS}:
        if stacks.load(plantilla).kind == "lenguaje":
            assert plantilla in provocations.RUNNERS


def test_una_clave_de_poca_entropia_se_vuelve_a_inventar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un cuerpo casi repetido no lo marcaría gitleaks: se rehace hasta que pase."""
    repartidas = iter("a" * provocations.KEY_LENGTH)
    reales = provocations.secrets.choice

    def elegir(alfabeto: str) -> str:
        return next(repartidas, None) or reales(alfabeto)

    monkeypatch.setattr(provocations.secrets, "choice", elegir)
    clave = fake_key()
    assert clave != provocations.KEY_PREFIX + "a" * provocations.KEY_LENGTH
    assert provocations.entropy(clave) >= provocations.KEY_MIN_ENTROPY
