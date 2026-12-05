# ADR 0027 — Orquestador determinista y entornos de ejecución por modo (H1)

- **Estado:** Aceptada
- **Fecha:** 2026-12-05
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** temas 6 y 9.1 de `specs/hito-1-preparacion.md`; R-01 y R-17/R-18 de la 3.ª validación de `specs/hito-1.md`. Sustituye al ADR 0009

## Contexto

El ADR 0009 fijó un orquestador determinista que lanza `implementar` y se para con `MENAIROS_PAUSA`.
Al preparar el H1 se vio que lanzar la sesión con `workflow_dispatch` exige `actions: write` a la App,
que escribir `MENAIROS_PAUSA` al agotar el presupuesto exige un permiso de variables que la App no
tiene, y que una pausa que pare todos los workflows dejaría a medias los PR abiertos.

## Decisión

- **El estado vive en GitHub** (issues, etiquetas, «blocked by», PRs y comentarios estructurados de
  la App); no hay base de datos aparte.
- **Un script determinista elige la siguiente tarea** (`menairos siguiente`), sin tokens, respetando
  dependencias, paralelismo y si la tarea necesita el portátil.
- **La sesión se lanza en la misma ejecución del orquestador**, como un job más que llama al workflow
  reutilizable (elegir, sesión, publicar), no con `workflow_dispatch`: la App no necesita
  `actions: write`.
- El orquestador se despierta con eventos (PR fusionado, `necesita-pedro` quitada por Pedro), con un
  repaso programado (cada 3 h por defecto) y con `workflow_dispatch` lanzado por Pedro, para arrancar
  un hito recién publicado o reanudar tras quitar la pausa.
- **`MENAIROS_PAUSA` solo la escribe Pedro** y solo para lo que lanzan el orquestador y el repaso
  (`implementar`, la corrección tras una respuesta de Pedro, las recuperaciones y la red de seguridad
  de la fusión). `ci`, `revisar`, `politica`, el job de fusión y `cerrar` siguen, para terminar lo
  empezado. No es un freno de emergencia: para eso, Pedro desactiva los workflows en Actions o
  suspende la App.
- **Presupuesto agotado:** el orquestador no lanza más `implementar` ese día y avisa en el issue de
  seguimiento del hito, sin escribir `MENAIROS_PAUSA` (ADR 0029).
- **Tareas `donde: local`:** no se lanzan; se asignan a Pedro con un aviso y se sigue con las que no
  dependen de ellas.
- **Entornos por modo:** sesiones en la nube de Claude Code para manual y didáctico, GitHub Actions
  para automático y local (WSL2) solo para las tareas `donde: local`. Son entornos por defecto, no
  una restricción.
- Paralelismo 1 en el piloto; con más, solo tareas sin dependencias entre sí y de `area` distinta.

## Alternativas consideradas

- Lanzar `implementar` con `workflow_dispatch` (ADR 0009): exige `actions: write` a la App y reparte
  una tarea en varias ejecuciones.
- Que el orquestador escriba `MENAIROS_PAUSA` al agotar el presupuesto: exige permiso de variables
  y mezcla el interruptor de Pedro con un tope automático.
- Que la pausa pare todos los workflows: dejaría sin revisar ni fusionar los PR abiertos.
- Tareas programadas de Claude Code como entorno del modo automático: alternativa configurable, no
  por defecto mientras estén en vista previa.

## Consecuencias

- Todo GitHub por REST (ADR 0016), y la rama siempre la del issue.
- Todo lo de una tarea se ve en una sola ejecución de Actions.
- El detalle, en `diseno.md` («Workflows reutilizables») y en `specs/hito-1.md` §3.
