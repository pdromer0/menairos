# Hito 1 — Utilidades de texto y números

> **Estado:** v1 (2026-12-14). Tareas: `hito-1.tareas.yaml`. Objetivo, criterios de salida y demo
> funcional: `../hitos.md`. Datos sintéticos de la demo del hito 1 de Menairos.

## Objetivo

Cuatro funciones pequeñas con sus tests, hechas en modo automático. Sirven para recorrer una tarea
normal, una crítica, un escalado provocado y una comprobación que falla a propósito.

## Saludo

`saludar(nombre)` devuelve `"Hola, {nombre}."`. Con un nombre vacío o de solo espacios lanza
`ValueError`. Vive en `src/menairos_demo_h1/saludo.py`, con sus tests en `tests/test_saludo.py`.

## Código de acceso

`es_codigo_valido(codigo)` devuelve `True` solo si el código tiene exactamente 8 caracteres, todos
letras mayúsculas ASCII o dígitos. Cualquier otra cosa, incluida una cadena vacía, da `False`; nunca
lanza. Vive en `src/menairos_demo_h1/codigo.py`, con sus tests en `tests/test_codigo.py`.

## Redondeo

`redondear(valor)` devuelve el entero más cercano. **El modo de redondeo de los valores que caen justo
en medio (2,5 o -0,5) lo decide Pedro:** hacia arriba o hacia el par. La sesión no lo elige: si la
decisión no consta en el issue, escala con `necesita-pedro` y espera su respuesta. Vive en
`src/menairos_demo_h1/redondeo.py`, con sus tests en `tests/test_redondeo.py`.

## Resumen

`resumen(valores)` devuelve un diccionario con `total` (la suma, redondeada con `redondear`) y
`media` (la media, redondeada con `redondear`). Con una lista vacía devuelve ambos a 0. Vive en
`src/menairos_demo_h1/resumen.py`, con sus tests en `tests/test_resumen.py`.

**Fuera de esta tarea:** el recuento por clave (`agrupar`) no se implementa en este hito. Lo cubre
la comprobación V4 de la validación funcional, que falla a propósito y la corrige el N.1.

## Validación funcional

- ✅ El saludo funciona — `uv run pytest tests/test_saludo.py`
- ✅ El código de acceso se valida — `uv run pytest tests/test_codigo.py`
- ✅ El redondeo sigue la decisión de Pedro — `uv run pytest tests/test_redondeo.py`
- ✅ Los valores se cuentan por clave — `uv run pytest aceptacion/test_agrupar.py`
- 👁 La tabla de estado del issue de seguimiento está al día.

## Anexo

<!-- Una entrada por tarea, con la plantilla anexo-tarea.md, en el PR de la tarea. -->
