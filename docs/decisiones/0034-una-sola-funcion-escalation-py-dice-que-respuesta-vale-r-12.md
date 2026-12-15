# ADR 0034 — Una sola función (escalation.py) dice qué respuesta vale (R-12)

- **Estado:** Aceptada
- **Fecha:** 2026-12-15
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-14-D2, cierre del hito 1

## Contexto

```text
Una definición para todos; el empate en el mismo segundo con la retirada vale porque lo normal es comentar y luego quitar la etiqueta, y GitHub da segundos (nota 1, P9)
```

## Decisión

```text
Una sola función (escalation.py) dice qué respuesta vale (R-12). El escalado vigente es el comentario más reciente de la App (is_app) con la marca escalado, por created_at y luego id. Pedro es la cuenta del dueño, estricta: login en ASCII sin distinguir mayúsculas, tipo User e id del dueño (nunca la App, otra cuenta ni un repo de organización). La retirada es el último unlabeled de necesita-pedro de Pedro desde el escalado, con la etiqueta quitada ahora. La respuesta es su último comentario en la ventana: created_at estrictamente posterior al escalado y menor o igual que la retirada. Cada escalado tiene su ventana, que acaba en el siguiente. La usan contexto, la fusión y el publicador
```

## Alternativas consideradas

```text
- Comparar con < la retirada
- Que cada lector tenga su regla
```

## Consecuencias

Las de la decisión T-14-D2, en su registro: [T-14.yaml](../specs/hito-1/decisiones/T-14.yaml).
