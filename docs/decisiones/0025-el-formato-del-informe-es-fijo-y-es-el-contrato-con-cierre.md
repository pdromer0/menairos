# ADR 0025 — El formato del informe es fijo y es el contrato con «cierre --aprobar» (T-25)…

- **Estado:** Aceptada
- **Fecha:** 2026-12-03
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-24-D3, cierre del hito 0

## Contexto

```text
T-25 lee lo que Pedro marca: si el formato se mueve después, cada informe antiguo deja de leerse. Fijarlo ahora, con lo que ya se imprime, es lo barato
```

## Decisión

```text
El formato del informe es fijo y es el contrato con «cierre --aprobar» (T-25): cada decisión marcada es un «### T-05-D1» seguido de una línea «Veredicto: pendiente»; cada comprobación es un elemento «- [ ]», marcado con «[x]» si funciona y con «[!]» y «fallo: …» si no
```

## Alternativas consideradas

```text
- Un YAML o un JSON aparte para los veredictos
- Un formato libre que T-25 interprete
```

## Consecuencias

Las de la decisión T-24-D3, en su registro: [T-24.yaml](../specs/hito-0/decisiones/T-24.yaml).
