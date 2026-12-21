# Hito {{hito.numero}} — {{hito.titulo}}

> **Estado:** borrador ({{fecha}}). Tareas: `hito-{{hito.numero}}.tareas.yaml`. Objetivo,
> criterios de salida y demo funcional: `../hitos.md`.

## Objetivo

<!-- Qué se construye en el hito y por qué, en pocas líneas. -->

## Bloque de trabajo

<!--
Una sección por bloque de trabajo, con su nombre como título: qué se construye, cómo se comporta
y sus casos límite. Las tareas enlazan estas secciones por su ancla.

Aquí va lo que comparten varias tareas del hito. Dice qué debe pasar, no cómo se programa: eso lo
decide quien implementa, y los nombres internos no van en ningún documento. Lo que ve el usuario y
los contratos entre piezas van en producto.md y diseno.md; lo comprobable, en los criterios de
cada tarea (hito-N.tareas.yaml).

Tabla de estados: para todo lo que tenga dos estados o más. Filas: los estados; columnas: los
eventos; cada celda, qué pasa y a qué estado va. La primera cabecera empieza por «Estado» y
ninguna celda queda vacía:

```text
| Estado | Se envía | Se cancela |
| --- | --- | --- |
| Borrador | Se guarda; pasa a Enviado | No pasa nada; sigue en Borrador |
| Enviado | Se ignora; sigue en Enviado | Se anula; pasa a Cancelado |
| Cancelado | Se ignora; sigue en Cancelado | Se ignora; sigue en Cancelado |
```
-->

## Validación funcional

<!--
Las comprobaciones del hito, una por elemento de lista. Una automática empieza por ✅ y termina con
un guion largo y su orden entre comillas invertidas; una que juzga una persona empieza por 👁.
`menairos spec validar` exige al menos una (E10).
-->

## Anexo

<!--
Aquí no se escribe: cada tarea deja su entrada en su propio fichero,
`hito-{{hito.numero}}/anexo/T-XX.md`, con la plantilla anexo-tarea.md, en el PR de la tarea.
-->
