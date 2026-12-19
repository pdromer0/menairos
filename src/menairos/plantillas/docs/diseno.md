# {{proyecto.nombre}} — diseño

> **Estado:** borrador ({{fecha}}). Lo escribe `/crear-spec` (fases 4 a 6); los encabezados son
> fijos.

## Arquitectura

<!-- Las piezas del sistema y cómo se relacionan; un diagrama si ayuda. -->

## Componentes

<!--
Un apartado por componente: qué hace, qué expone y de qué depende.

Aquí van los contratos entre piezas y las invariantes: lo que tiene que cumplirse siempre. El
qué, no el cómo: cómo se programa lo decide quien implementa, y los nombres internos no van en
ningún documento. Lo que ve el usuario va en producto.md; lo que comparten las tareas de un
hito, en su hito-N.md; lo comprobable, en los criterios de cada tarea.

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

## Datos

<!-- Qué datos se guardan, dónde y con qué formato. -->

## Stack

<!-- Lenguaje, herramientas y plantillas de stack; la decisión va también en un ADR de tipo stack. -->

## Entornos

<!-- Dónde se desarrolla, se prueba y se ejecuta. -->

## Coste

<!-- Lo que cuesta construirlo y mantenerlo. -->

## Riesgos

<!-- Cada riesgo, su probabilidad, su impacto y qué se hace si ocurre. -->
