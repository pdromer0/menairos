# ADR 0026 — Se prohíben las fusiones con gh api (pulls/N/merge, merge-async y…

- **Estado:** Aceptada
- **Fecha:** 2026-12-03
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-25-D3, cierre del hito 0

## Contexto

```text
Solo estaba prohibido gh pr merge: por REST se podía fusionar. La barrera del cliente cubre la CLI y el deny cubre las órdenes del agente
```

## Decisión

```text
Se prohíben las fusiones con gh api (pulls/N/merge, merge-async y repos/…/merges) en la plantilla y en este repo, y el cliente de GitHub rechaza toda fusión salvo, con allow_merge, un squash de un PR con su commit (P3)
```

## Alternativas consideradas

```text
- Solo la barrera del cliente, que no frena un gh api a mano
```

## Consecuencias

Las de la decisión T-25-D3, en su registro: [T-25.yaml](../specs/hito-0/decisiones/T-25.yaml).
