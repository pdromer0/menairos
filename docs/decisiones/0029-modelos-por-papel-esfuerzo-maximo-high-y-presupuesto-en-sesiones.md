# ADR 0029 — Modelos por papel, esfuerzo máximo `high` y presupuesto en sesiones

- **Estado:** Aceptada
- **Fecha:** 2026-12-05
- **Tipo:** proceso
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** temas 1, 6.2 y 9 de `specs/hito-1-preparacion.md`. Sustituye al ADR 0013

## Contexto

El ADR 0013 fijó los modelos por papel y unos guardarraíles que frenan el consumo sin progreso. T-26
vio que el `execution_file` da los tokens de cada sesión, pero no el porcentaje de la cuota de Max,
así que un presupuesto en tokens no se puede comparar con lo que importa; y el esfuerzo `xhigh` no
mejora lo que ya da el proceso.

## Decisión

- Primero lo determinista (scripts sin tokens); sesiones cortas y nuevas por tarea; `AGENTS.md`
  corto; revisores con lo justo; una sola N3.
- **Modelos por papel**, configurables: Opus para `/crear-spec`, los revisores y las críticas;
  Sonnet para el plan y la implementación normales y para el informe; Codex para `/validar-spec`.
  Codex como segunda opinión en las críticas, aplazado (en el piloto, las críticas pasan por Pedro).
- **Esfuerzo máximo `high`:** la CLI rebaja a `high` lo que pase de `high` y avisa; `xhigh` y `max`
  se quitan del enum en la próxima versión mayor.
- **Reintento antes de escalar:** sesión nueva con el resumen de lo intentado y un escalón más de
  modelo (Sonnet `high` → Opus `high`); si ya iba con Opus `high`, otro enfoque. Si también falla,
  `necesita-pedro`.
- **El presupuesto se cuenta en sesiones**; los tokens se apuntan para informar. **El tope diario de
  sesiones actúa desde el principio**, también en modo observación: al llegar, no se lanza ninguna
  `implementar` más ese día y se avisa en el issue de seguimiento, sin escribir `MENAIROS_PAUSA`.
- **Guardarraíles que frenan el consumo sin progreso**, no el consumo en sí: topes duros siempre
  activos (tiempo por job, turnos, anti-bucle y tope diario) y guardarraíles suaves por sesión,
  tarea, día e hito, que en el primer hito automático solo registran, para calibrarlos con datos.

## Alternativas consideradas

- Limitar el consumo en sí (topes bajos): descartado, porque corta trabajo legítimo y va contra la
  autonomía.
- Un presupuesto en tokens: no se puede relacionar con la cuota de Max.
- Subir a `xhigh` en el reintento: descartado; la calidad la pone el proceso.

## Consecuencias

- Todos los umbrales viven en `menairos.toml`; el consumo se mide por sesión, se publica en un
  comentario de la App y se agrega en el informe del hito.
- Para el criterio de cuota del piloto, Pedro anota el uso de Max al empezar y al acabar el hito.
