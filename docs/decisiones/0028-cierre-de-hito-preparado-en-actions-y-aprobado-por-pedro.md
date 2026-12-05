# ADR 0028 — Cierre de hito preparado en Actions y aprobado por Pedro

- **Estado:** Aceptada
- **Fecha:** 2026-12-05
- **Tipo:** proceso
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** temas 1 y 10 de `specs/hito-1-preparacion.md`; R-36 y R-04 de la 3.ª validación de `specs/hito-1.md`. Sustituye al ADR 0012

## Contexto

El ADR 0012 fijó el cierre con un informe y un solo comando, `/cerrar-hito N --aprobar`. En modo
automático el informe tiene que prepararse sin Pedro, pero la versión, la fusión del PR de cierre y
los ajustes de autonomía siguen siendo decisiones suyas.

## Decisión

- Un informe del hito, casi entero con scripts: decisiones marcadas con su veredicto, validación
  funcional (✅ el agente, 👁 Pedro), métricas de consumo, disparos de los guardarraíles,
  desviaciones y pendientes, y disparadores de los módulos. El resumen de aprendizaje queda
  aplazado (`hitos.md`, «Más adelante»).
- **En modo automático lo prepara Actions:** al cerrarse la última tarea, el workflow `cerrar` lanza
  una sesión que ejecuta las ✅ y escribe el informe, y el publicador abre el PR de cierre.
- **`/cerrar-hito N --aprobar` lo lanza siempre Pedro**, en local o en la nube, nunca un workflow:
  comprueba el informe y los checks, fusiona el PR de cierre por REST, etiqueta, publica la Release,
  crea issues y ADRs y crea el mini-hito N.1.
- **N.1 automático:** cada comprobación funcional que falla es una tarea del N.1, en modo automático,
  con la propia comprobación como criterio; las que Pedro marca «al siguiente hito» no entran.
- **Ajustes de `menairos.toml`:** un script sin modelo los propone con reglas fijas; Pedro acepta o
  rechaza cada uno, y los aceptados entran con el PR de cierre, de modo que el N.1 ya arranca con
  ellos.
- Lo no bloqueante entra en la especificación del hito siguiente; las lecciones del método, como
  issues en el repo de Menairos.

## Alternativas consideradas

- Que `--aprobar` lo lance un workflow: la versión y la fusión del cierre son de Pedro.
- Que `--aprobar` aplique los ajustes tras fusionar: haría falta otra escritura en `main`.

## Consecuencias

- El informe propone cambios de autonomía con datos; decide Pedro.
- En un repo en modo manual, como Menairos en el H1, el PR de cierre lo prepara `/cerrar-hito` en
  local, como en el H0.
- El detalle, en `specs/hito-1.md` §5.
