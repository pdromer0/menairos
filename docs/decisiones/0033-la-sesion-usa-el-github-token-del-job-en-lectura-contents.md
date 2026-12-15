# ADR 0033 — La sesión usa el GITHUB\_TOKEN del job en lectura (contents, issues y…

- **Estado:** Aceptada
- **Fecha:** 2026-12-15
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-06-D10, cierre del hito 1

## Contexto

```text
Para emitir el token de lectura de la App, su clave privada estaría en el mismo job que unos hooks que corren fuera del sandbox, y con ella se emiten tokens de escritura. Cambia el «token de la App, de solo lectura» de §1.6
```

## Decisión

```text
La sesión usa el GITHUB_TOKEN del job en lectura (contents, issues y pull-requests en read), sin id-token; la clave privada de la App no entra en ese job (P0, b)
```

## Alternativas consideradas

```text
- El token de la App en lectura, con la clave en el job
```

## Consecuencias

Las de la decisión T-06-D10, en su registro: [T-06.yaml](../specs/hito-1/decisiones/T-06.yaml).
