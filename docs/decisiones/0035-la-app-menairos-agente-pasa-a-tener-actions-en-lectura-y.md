# ADR 0035 — La App menairos-agente pasa a tener Actions en lectura y escritura

- **Estado:** Aceptada
- **Fecha:** 2026-12-15
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-20-D11, cierre del hito 1

## Contexto

```text
La API de «Create a workflow dispatch event» exige el permiso «Actions» de repositorio en escritura. Subirlo y aceptarlo en cada instalación lo hace Pedro en la web
```

## Decisión

```text
La App menairos-agente pasa a tener Actions en lectura y escritura. Con ese permiso puede lanzar cualquier workflow de los repos donde está instalada. El token dura el job, pide solo ese permiso y solo para el repo que lo pide
```

## Alternativas consideradas

```text
- Un dispatch con la cuenta de Pedro, que no es automático
```

## Consecuencias

Las de la decisión T-20-D11, en su registro: [T-20.yaml](../specs/hito-1/decisiones/T-20.yaml).
