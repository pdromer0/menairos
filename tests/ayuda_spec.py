"""Ayudas de los tests de /crear-spec: un proyecto con sus documentos y sus fases.

`proyecto` escribe lo mismo que `menairos spec nuevo` (las plantillas, el borrador
de menairos.toml y el estado) y `rellenar` hace lo que haría cada fase: sustituir
el comentario de cada sección por texto. Datos sintéticos.
"""

import re
import tomllib
from pathlib import Path

from menairos import spec_new, spec_phases, spec_state, templates

TOML = """\
[menairos]
version = "3.0.0-dev"

[proyecto]
nombre = "ejemplo"
repo = "pendiente/ejemplo"

[stack]
plantillas = ["base"]
"""

ADR = """\
# ADR 0001 — Pila de ejemplo

- **Estado:** Aceptada
- **Tipo:** stack
"""

TAREAS = """\
hito: 1
titulo: "Primer hito"
tareas:
  - id: T-01
    titulo: "Primera tarea"
    rama: feat/h1-primera
    depende_de: []
    area: general
    especificacion: ["hito-1.md#objetivo"]
    criterios_aceptacion:
      - "Algo que se pueda comprobar"
"""

VALIDACION = "- ✅ La primera funciona — `uv run pytest`\n- 👁 La segunda se ve bien.\n"

_COMENTARIO = r"<!--.*?-->"


def proyecto(raiz: Path) -> Path:
    """La carpeta de un proyecto recién creado, sin git."""
    raiz.mkdir(parents=True, exist_ok=True)
    (raiz / "menairos.toml").write_text(TOML, encoding="utf-8")
    valores = templates.values(
        tomllib.loads(TOML),
        {"fecha": "2026-11-30", "hito.numero": 1, "hito.titulo": "Primer hito"},
    )
    destinos = {
        "producto.md": "docs/producto.md",
        "diseno.md": "docs/diseno.md",
        "hitos.md": "docs/hitos.md",
        "abiertas.md": "docs/abiertas.md",
        "hito-N.md": "docs/specs/hito-1.md",
        "hito-N.tareas.yaml": "docs/specs/hito-1.tareas.yaml",
    }
    for plantilla, destino in destinos.items():
        ruta = raiz / destino
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(templates.render(plantilla, valores), encoding="utf-8")
    indice = raiz / spec_new.ADR_DIR_README
    indice.parent.mkdir(parents=True, exist_ok=True)
    indice.write_text(spec_new.ADR_INDEX, encoding="utf-8")
    spec_state.write(raiz, spec_state.new_state())
    return raiz


def _llenar(ruta: Path, encabezado: str, texto: str) -> None:
    contenido = ruta.read_text(encoding="utf-8")
    patron = re.compile(
        rf"(^#{{2,3}} {re.escape(encabezado)}\n\n){_COMENTARIO}",
        re.DOTALL | re.MULTILINE,
    )
    nuevo, cambios = patron.subn(lambda m: m[1] + texto, contenido, count=1)
    assert cambios == 1, f"{ruta.name}: no hay un comentario bajo «{encabezado}»"
    ruta.write_text(nuevo, encoding="utf-8")


def rellenar(raiz: Path, fase: int) -> None:
    """Escribe lo que la fase tiene que escribir, con textos mínimos pero reales."""
    for secciones in spec_phases.SECTIONS[fase]:
        ruta = raiz / secciones.file
        for nombre in secciones.headings:
            texto = f"Texto de «{nombre}».\n"
            if nombre == "Validación funcional":
                texto = VALIDACION
            _llenar(ruta, nombre, texto)
    if fase == 4:
        carpeta = raiz / "docs" / "decisiones"
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "0001-pila.md").write_text(ADR, encoding="utf-8")
    if fase == 8:
        (raiz / "docs/specs/hito-1.tareas.yaml").write_text(TAREAS, encoding="utf-8")
