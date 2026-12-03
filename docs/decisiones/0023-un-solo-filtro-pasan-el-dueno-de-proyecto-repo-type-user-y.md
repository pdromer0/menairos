# ADR 0023 — Un solo filtro: pasan el dueño de proyecto.repo (type User) y…

- **Estado:** Aceptada
- **Fecha:** 2026-12-03
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-19-D1, cierre del hito 0

## Contexto

```text
El texto de cualquiera podría dar instrucciones al modelo (punto 18, ADR 0014). El login es único en GitHub, y el tipo distingue a una persona de una App
```

## Decisión

```text
Un solo filtro: pasan el dueño de proyecto.repo (type User) y menairos-agente[bot] (type Bot), con el login entero, sin distinguir mayúsculas y en ASCII. De los comentarios ignorados solo sale cuántos son
```

## Alternativas consideradas

```text
- Mirar author_association
- Pasar los comentarios ajenos marcados como no fiables
```

## Consecuencias

Las de la decisión T-19-D1, en su registro: [T-19.yaml](../specs/hito-0/decisiones/T-19.yaml).
