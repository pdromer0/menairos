# Hito 2 — Especificación dinámica y web

> **Estado:** borrador (2026-12-19). Tareas: `hito-2.tareas.yaml`. Objetivo,
> criterios de salida y demo funcional: `../hitos.md`.

## Objetivo

<!-- Qué se construye en el hito y por qué, en pocas líneas. -->

## Bloque de trabajo

<!--
Una sección por bloque de trabajo, con su nombre como título: qué se construye, cómo se comporta
y sus casos límite. Las tareas enlazan estas secciones por su ancla.
-->

## Decisiones de Pedro

Tomadas al especificar (2026-12-19). Las de la preparación no se repiten: valen salvo en lo que digan
estas.

- **Reglas de contenido desde ya.** Esta especificación aplica a mano las cinco reglas del tema 2.3: nivel
  de detalle «qué, no cómo»; bloqueante solo en B1–B4; como mucho 5 mejoras aceptadas por vuelta; tablas
  de estados para todo lo que tenga dos estados o más; y tarea «grande» con más de 8 criterios o más de
  una pieza con estados nueva.
- **Medida limpia de la lista del tema 2.1.** En `/validar-spec`, Pedro marca cada hallazgo como «mío» o
  «delegable» antes de ver la clasificación del chat, que queda sellada antes.
- **P1 y P2.** Los contratos del H2 se escriben en `diseno.md` al especificar, y `producto.md` se pone al
  día a la vez, reabriendo la fase 2.
- **P3.** Los PR a mano no pasan por `revision` ni `politica`, que solo atienden los de la App. Pedro los
  fusiona en la web con su excepción del ruleset, tras ver `ci` y CodeQL en verde (como en T-10-D6 del
  H1). Corrige el «Qué se rompe» del tema 6.
- **P4.** La plantilla `typescript-node` (TW-2) va a mano: la sesión, fijada a la v3.1.1, solo llega a
  `pypi.org`, `docs.python.org` y `docs.astral.sh`, y no puede instalar de npm ni consultar las fuentes
  para elegir las herramientas. Corrige la tabla del tema 6.
- **P5.** El tiempo de Pedro se mide con marcas de hora de la CLI. Es una cota superior, y él puede
  corregirla en el informe.
- **La pausa al publicar** la pone `menairos spec publicar`, nunca un workflow, y solo en la primera
  publicación del hito. Una republicación a mitad de hito no la toca, y la orden avisa cuando la pone.
- **Revocar** trae la decisión de Pedro y cierra el hallazgo. Lo que dependía de él vuelve a `abierto`,
  salvo lo que ya decidió Pedro, que el informe lista como «dependía de <id>, revocado».
- **Un bloqueante sin resolver impide publicar**, y una validación nueva sigue en el mismo informe con el
  prefijo siguiente, sin borrar nada.
- **En local, los servicios con Docker los arranca Pedro:** el agente nunca lanza Docker.

## Preguntas cerradas con el primer piloto

Salen de `abiertas.md` con lo que se vio en el piloto (anexo B.3 de `hito-2-preparacion.md`):

- **El repaso y su cron irregular:** funcionó, nada se quedó colgado; no se añaden eventos (B.3). Un
  atasco real queda sin probar.
- **Versión instalada frente a la del informe:** sin incidencias; `cierre` no avisa (B.3).
- **Permiso «Actions» de la App en `--comprobar`:** ningún fallo de permisos; no se comprueba (B.3).
- ***Sandbox* de Codex:** las tres validaciones corrieron sin bloqueos (B.3).
- **La validación de la especificación no entra en el CI de un proyecto** (decisión): no se rompió a mitad
  de hito; `spec validar` y `decisiones validar`, sin errores sobre el `main` final (B.3).

## Validación funcional

<!--
Las comprobaciones del hito, una por elemento de lista. Una automática empieza por ✅ y termina con
un guion largo y su orden entre comillas invertidas; una que juzga una persona empieza por 👁.
`menairos spec validar` exige al menos una (E10).
-->

## Anexo

<!-- Una entrada por tarea, con la plantilla anexo-tarea.md, en el PR de la tarea. -->
