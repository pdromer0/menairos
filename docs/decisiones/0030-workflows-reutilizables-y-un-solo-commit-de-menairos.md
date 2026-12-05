# ADR 0030 — Workflows reutilizables y un solo commit de Menairos

- **Estado:** Aceptada
- **Fecha:** 2026-12-05
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** tema 3 de `specs/hito-1-preparacion.md` y `specs/hito-1.md` §1.7. Sustituye al ADR 0017

## Contexto

El ADR 0017 fijó los workflows reutilizables, llamados desde ficheros finos fijados por SHA. T-26
vio que en Actions el plugin llega por la URL del marketplace, que no admite referencia y sale de la
rama por defecto: workflow, CLI y plugin podían ser de commits distintos.

## Decisión

- Los workflows viven en el repo de Menairos como *reusable workflows*; cada proyecto solo tiene
  ficheros finos que los llaman, **fijados por SHA**, y que genera `menairos entorno` con el SHA de
  la etiqueta `v<versión>` de `menairos.toml`. Cambiar de versión es regenerarlos.
- **Un solo commit de Menairos para todo:** el workflow clona Menairos en `job.workflow_sha`,
  instala la CLI desde esa copia, pasa la carpeta a la acción como marketplace local y comprueba que
  el SHA es el de la etiqueta de la versión; si no, falla. Con una versión `-dev` acepta cualquier
  SHA y avisa.
- Tras cada sesión, el job falla si el `init` del `execution_file` no trae el plugin y la skill
  pedida.

## Alternativas consideradas

- Copiar el YAML a cada proyecto: descartado, porque las mejoras no llegarían sin copiarlas a mano.
- Instalar la CLI por etiqueta y el plugin por la URL del marketplace: el plugin saldría de `main`,
  distinto de la CLI.

## Consecuencias

- Una mejora del orquestador llega con `/actualizar-menairos`.
- Los workflows comprueban primero el autor del evento; `MENAIROS_PAUSA` solo para lo que lanzan el
  orquestador y el repaso (ADR 0027).
- Respaldo: el plan B de T-04 (copia del plugin en `.claude/` del proyecto).
