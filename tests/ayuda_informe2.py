"""Ayudas de los tests del informe de /validar-spec en formato 2: informes sintéticos.

Los textos se escriben aquí a mano, sin usar el escritor de la CLI, para que un test
del lector no dependa de él. Datos sintéticos.
"""

from pathlib import Path

INFORME = "docs/specs/revision-hito-1.md"
ANTERIOR = "docs/specs/revision-hito-1-anterior.md"
DOCUMENTO = "docs/specs/hito-1.md"
CLASES_DE_PEDRO = (
    "contradice-pedro",
    "alcance-coste-autonomia",
    "riesgo",
    "opciones",
    "duda",
)
ORDEN_DE_CLASES = (
    "ya-cubierto",
    "detalle",
    "refuerza",
    "contradiccion-interna",
    "jurisprudencia",
    "mejora",
    *CLASES_DE_PEDRO,
    "no-converge",
)
SECCIONES = ("Resumen", "De Pedro", "Resuelto", "Sin resolver")
_SECCION_DE = {
    "abierto": "Sin resolver",
    "sin-resolver": "Sin resolver",
    "de-pedro": "De Pedro",
    "aparcado": "De Pedro",
    "resuelto": "Resuelto",
    "descartado": "Resuelto",
}
CABECERA = (
    "> **Formato:** 2. **Validaciones:** {n}. **En curso:** {curso}. "
    "**Actualizado:** 2026-12-19."
)


def hallazgo(
    validacion: int = 1,
    numero: int = 1,
    estado: str = "abierto",
    *,
    clase: str = "refuerza",
    caso: str = "no",
    decidido: str | None = None,
    visto: str | None = None,
    depende: tuple[str, ...] = (),
    documento: str = DOCUMENTO,
) -> str:
    """Un hallazgo con todos sus campos; de Pedro, con opciones y recomendación."""
    cerrado = estado in ("resuelto", "descartado")
    decidido = decidido or ("solucionador" if cerrado else "sin-decidir")
    if visto is None and decidido == "solucionador":
        visto = "no"
    final = "descartado: ya está cubierto" if estado == "descartado" else estado
    lineas = [
        f"- **V{validacion}-R-{numero:02d}** · `{documento}` § Objetivo",
        f"  **Clase:** {clase}",
        f"  **Bloqueante:** {caso}",
        "  **Qué pasa:** Algo no cuadra.",
        "  **Cambio:** Decirlo igual en los dos sitios.",
    ]
    if clase in CLASES_DE_PEDRO or estado == "de-pedro":
        lineas += [
            "  **Opciones:**",
            "  - **a)** Dejarlo así. **Consecuencia:** sigue como está",
            "  - **b)** Cambiarlo. **Consecuencia:** hay que repasar la tarea",
            "  **Recomendación:** b",
        ]
    lineas += [
        "  **Apoyo:** La regla 3 de las reglas de contenido.",
        f"  **Depende de:** {', '.join(depende) or 'ninguno'}",
        f"  **Decidido por:** {decidido}",
    ]
    if visto is not None:
        lineas.append(f"  **Revisión completa:** {visto}")
    marcas = [
        m
        for m, vale in (("B3", caso == "B3"), ("sin revisión completa", visto == "no"))
        if vale
    ]
    if decidido == "solucionador" and marcas:
        lineas.append(f"  **Mirar:** {', '.join(marcas)}")
    lineas.append(f"  **Estado:** {final}")
    return "\n".join(lineas)


def _campo(texto: str, etiqueta: str) -> str:
    for linea in texto.splitlines():
        if linea.strip().startswith(f"**{etiqueta}:**"):
            return linea.split(f"**{etiqueta}:**", 1)[1].strip()
    return ""


def _estado(texto: str) -> str:
    return _campo(texto, "Estado").split(":")[0].strip()


def agrupar(textos: list[str]) -> str:
    """Lo resuelto, agrupado por clase como lo escribe la CLI (a mano, sin ella)."""
    # Lo que no tiene una clase válida (un informe a medio escribir) va sin grupo.
    sueltos = [t for t in textos if _campo(t, "Clase") not in ORDEN_DE_CLASES]
    partes = ["\n".join(sueltos)] if sueltos else []
    for clase in ORDEN_DE_CLASES:
        suyos = [t for t in textos if _campo(t, "Clase") == clase]
        if suyos:
            partes.append(f"### {clase}\n\n" + "\n".join(suyos))
    return "\n\n".join(partes)


def informe2(
    *hallazgos: str | tuple[str, str],
    validaciones: int = 1,
    en_curso: str = "no",
    resumen: str = "Una validación, sin más.",
) -> str:
    """El fichero del informe: cada hallazgo va a la sección de su estado.

    Un hallazgo dado como (sección, texto) va a esa sección, sea cual sea su estado.
    """
    puestos = [
        h if isinstance(h, tuple) else (_SECCION_DE.get(_estado(h), "Sin resolver"), h)
        for h in hallazgos
    ]
    partes = [
        "# Revisión del hito 1 — Primer hito",
        "",
        CABECERA.format(n=validaciones, curso=en_curso),
        "",
        "## Resumen",
        "",
        resumen,
    ]
    for seccion in SECCIONES[1:]:
        suyos = [texto for donde, texto in puestos if donde == seccion]
        cuerpo = agrupar(suyos) if seccion == "Resuelto" else "\n".join(suyos)
        partes += ["", f"## {seccion}", "", cuerpo or "Ninguno."]
    return "\n".join(partes) + "\n"


def escribir2(raiz: Path, texto: str) -> Path:
    ruta = raiz / INFORME
    ruta.write_text(texto, encoding="utf-8")
    return ruta
