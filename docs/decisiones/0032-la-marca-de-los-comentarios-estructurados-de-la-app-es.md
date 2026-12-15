# ADR 0032 — La marca de los comentarios estructurados de la App es \<!-- menairos:comentario…

- **Estado:** Aceptada
- **Fecha:** 2026-12-15
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** difícil de revertir
- **Origen:** T-05-D4, cierre del hito 1

## Contexto

```text
En la primera línea ningún texto detrás la puede tapar (un bloque sin cerrar). Con huella, repetir solo el publicador no duplica nada y repetir el workflow entero publica la sesión nueva. Sustituye a la parte de T-04-D4 que dejaba el formato a T-03 (nota 2 de Pedro)
```

## Decisión

```text
La marca de los comentarios estructurados de la App es <!-- menairos:comentario tipo=K hito=H tarea=T papel=P intento=N ejecucion=RUN huella=H16 -->, en la primera línea del comentario, y solo app_comments la escribe y la lee. Tipos de este PR: sesion, escalado, metricas y fallo. huella es el resumen del salida.json recibido
```

## Alternativas consideradas

```text
- La marca en la última línea, como menairos:cierre
- Sin huella (la sesión de un workflow repetido entero no se publicaría)
```

## Consecuencias

Las de la decisión T-05-D4, en su registro: [T-05.yaml](../specs/hito-1/decisiones/T-05.yaml).
