---
paso: conflicto
fecha: '2026-12-22T14:43:33Z'
commit_demo: 839c5111b801387ce03f7e002baa4ffccaf772c1
commit_menairos: 37c8b1e1953a7d9594b9121eb05b8850399eb3e6
resultado: pasa
enlaces:
- https://github.com/pdromer0/menairos-demo-h2/pull/15
- https://github.com/pdromer0/menairos-demo-h2/pull/14
- https://github.com/pdromer0/menairos-demo-h2/actions/runs/51058607043
- https://github.com/pdromer0/menairos-demo-h2/commit/92c835d9a3c939392cd3cb1e7d8efb6da704007a
datos:
  intentos:
  - '#13'
  - '#15'
  nacio_en_conflicto: false
  pr_tarea_abierto: '2026-12-22T11:18:28Z'
  pr_pedro_fusionado: '2026-12-22T11:52:24Z'
  ejecuciones_sin_sesion_entre_medias: 5
  despertada_por: workflow_dispatch de Pedro
  ejecucion_correccion: 51058607043
  decidir: '2026-12-22T12:35:04Z'
  sesion: '2026-12-22T12:35:08Z'
---

- El #13 no provocó conflicto: T-04 no tocó la misma línea.
- El PR de T-04 (#14) se abrió antes de fusionarse el #15 y entró en conflicto después.
- Ejecuciones con sesión posible sin arrancar ninguna, entre el conflicto y la corrección: 5.
- La corrección la despertó un workflow_dispatch de Pedro (#190).
- La fusión de T-04 conserva los dos cambios.
