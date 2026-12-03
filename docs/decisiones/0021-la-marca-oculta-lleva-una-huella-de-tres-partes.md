# ADR 0021 — La marca oculta lleva una huella de tres partes…

- **Estado:** Aceptada
- **Fecha:** 2026-12-03
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** difícil de revertir
- **Origen:** T-08-D1, cierre del hito 0

## Contexto

```text
Con una sola huella no se puede saber si el cuerpo actual era el generado (haría falta el título y las etiquetas de antes) ni qué modo:* puso publicar
```

## Decisión

```text
La marca oculta lleva una huella de tres partes, huella=<título>.<cuerpo>.<etiquetas>, cada una con los 16 primeros hex del SHA-256 del título, del cuerpo generado sin la marca y de las etiquetas que pone publicar; se compara entera para saber si la tarea cambió y por partes para saber qué cambió (P1)
```

## Alternativas consideradas

```text
- Una sola huella, con etiquetas=… en claro en la marca, sin detectar el cuerpo editado a mano
```

## Consecuencias

Las de la decisión T-08-D1, en su registro: [T-08.yaml](../specs/hito-0/decisiones/T-08.yaml).
