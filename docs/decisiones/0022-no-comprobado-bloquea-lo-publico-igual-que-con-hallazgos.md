# ADR 0022 — \`no\_comprobado\` bloquea lo público igual que \`con\_hallazgos\` (fase 6 y \`entorno…

- **Estado:** Aceptada
- **Fecha:** 2026-12-03
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-16-D22, cierre del hito 0

## Contexto

```text
Publicar no se deshace; una historia sin comprobar puede tener claves. Antes solo bloqueaba `con_hallazgos`
```

## Decisión

```text
`no_comprobado` bloquea lo público igual que `con_hallazgos` (fase 6 y `entorno github`): para publicar en abierto hace falta `limpio`. Vale también para `--sin-secretos`, que dejaba de ser «solo si será privado» sin que nadie lo hiciera cumplir (segunda ronda de ajustes)
```

## Alternativas consideradas

```text
- Bloquear solo `con_hallazgos`, como en D17
```

## Consecuencias

Las de la decisión T-16-D22, en su registro: [T-16.yaml](../specs/hito-0/decisiones/T-16.yaml).
