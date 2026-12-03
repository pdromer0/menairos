# ADR 0024 — El envoltorio de GitHub permite un segundo DELETE: quitar la etiqueta…

- **Estado:** Aceptada
- **Fecha:** 2026-12-03
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-23-D1, cierre del hito 0

## Contexto

```text
Quitar una marca no borra datos, y 5.6 pide que sincronizar la quite. El agente sigue sin poder lanzar un DELETE por su cuenta: solo lo hace la CLI, con un patrón exacto y su test
```

## Decisión

```text
El envoltorio de GitHub permite un segundo DELETE: quitar la etiqueta «en-curso» de un issue (DELETE repos/DUEÑO/REPO/issues/N/labels/en-curso, con fullmatch, sin consulta y sin otro nombre de etiqueta). Es la segunda excepción, como la de «blocked by» de T-07. La regla de .claude/settings.json que prohíbe gh api DELETE al agente y AGENTS.md no cambian
```

## Alternativas consideradas

```text
- Que Pedro quite la etiqueta a mano tras cada fusión
- Un PATCH de las etiquetas del issue (reescribe todas y puede pisar un cambio hecho a la vez)
```

## Consecuencias

Las de la decisión T-23-D1, en su registro: [T-23.yaml](../specs/hito-0/decisiones/T-23.yaml).
