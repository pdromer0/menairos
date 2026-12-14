# Hito 1 — Utilidades de texto y números

> **Estado:** v1 (2026-12-14). Tareas: `hito-1.tareas.yaml`. Objetivo, criterios de salida y demo
> funcional: `../hitos.md`. Datos sintéticos de la demo del hito 1 de Menairos.

## Objetivo

Cuatro funciones pequeñas con sus tests, hechas en modo automático. Sirven para recorrer una tarea
normal, una crítica, un escalado provocado y una comprobación que falla a propósito.

Las tareas van en serie, cada una detrás de la anterior (R-07 de la revisión): con paralelismo 1
el orden del mini-hito queda fijo y la pausa de la demo cae sobre la tercera.

## Saludo

`saludar(nombre)` devuelve `"Hola, {nombre}."` con el nombre tal cual, sin recortarlo. Con un
nombre vacío o de solo espacios lanza `ValueError`; con algo que no es `str`, `TypeError`. Vive en `src/menairos_demo_h1/saludo.py`, con sus tests en `tests/test_saludo.py`.

## Código de acceso

`es_codigo_valido(codigo)` devuelve `True` solo si el código tiene exactamente 8 caracteres de `A`
a `Z` o de `0` a `9` (ASCII). Cualquier otra entrada, incluidas una cadena vacía y las que no son
`str`, da `False`; nunca lanza. Un salto de línea final o un carácter como `²` o `É` no valen. Vive en `src/menairos_demo_h1/codigo.py`, con sus tests en `tests/test_codigo.py`.

## Redondeo

`redondear(valor)` acepta `int` y `float` y devuelve el `int` más cercano; con `nan` o `inf` lanza
`ValueError`. **El modo de redondeo de los valores que caen justo en medio lo decide Pedro,** que
elige uno de estos tres:

- **Hacia +∞:** 2,5 → 3, -0,5 → 0, -2,5 → -2.
- **Alejándose de cero:** 2,5 → 3, -0,5 → -1, -2,5 → -3.
- **Hacia el par:** 2,5 → 2, 3,5 → 4, -0,5 → 0, -2,5 → -2.

La sesión no lo elige: si la decisión no consta en el issue, escala con `necesita-pedro` y espera.
Pedro responde con un comentario en el issue de la tarea que dice «Modo de redondeo: hacia +∞», «…
alejándose de cero» o «… hacia el par», y quita `necesita-pedro`; la tarea se relanza y lee ese
comentario. Vive en
`src/menairos_demo_h1/redondeo.py`, con sus tests en `tests/test_redondeo.py`.

## Resumen

`resumen(valores)` devuelve un diccionario con `total` (la suma, redondeada con `redondear`) y
`media` (la media, redondeada con `redondear`). Con una lista vacía devuelve ambos a 0. Vive en
`src/menairos_demo_h1/resumen.py`, con sus tests en `tests/test_resumen.py`.

**Fuera de esta tarea:** el recuento por clave (`agrupar`) no se implementa en este hito: lo cubre
la comprobación V4 de la validación funcional, que falla a propósito.

## Agrupar (el N.1)

`agrupar(valores)` devuelve un diccionario con las veces que aparece cada valor; con una lista vacía,
`{}`. Vive en `src/menairos_demo_h1/agrupar.py` y su comprobación es `aceptacion/test_agrupar.py`,
que ya existe y falla porque el módulo falta. **El N.1 implementa `agrupar` y no toca esa
comprobación** (R-03, R-11 y R-13 de la revisión): el hito se cierra con V4 en rojo, y el N.1 la
deja en verde.

## Decisiones de Pedro

Respuestas a los hallazgos de la revisión del hito (`revision-hito-1.md`), dadas el 2026-12-14.

- **R-01.** El modo de redondeo de los valores justo en medio se elige entre tres, con sus ejemplos
  (hacia +∞, alejándose de cero o hacia el par), y la sección «Redondeo» y el criterio de T-03 los
  traen.
- **R-02.** El código de acceso es exactamente 8 caracteres de `A` a `Z` o de `0` a `9` (ASCII);
  cualquier otra entrada, también las que no son `str`, da `False`.
- **R-03, R-11 y R-13.** **El N.1 implementa `agrupar` y no toca la comprobación.** `agrupar` queda
  definido en «Agrupar (el N.1)»; el hito 1 se cierra con V4 en rojo. No se sustituye la
  comprobación (se descarta la recomendación del revisor).
- **R-04 y R-05.** Una sola lista de la demo, con el paso 👁 concreto de la tabla de estado.
- **R-06.** Descartada: lo que comprueba CU-01 lo juzga Pedro en los pasos 👁 de la demo de Menairos.
- **R-07.** Las tareas van en serie a propósito (Objetivo).
- **R-08.** La decisión del redondeo entra en `abiertas.md`.
- **R-09.** `saludar` no recorta el nombre; con algo que no es `str` lanza `TypeError`.
- **R-10.** `redondear` acepta `int` y `float`, devuelve `int` y con `nan` o `inf` lanza `ValueError`.
- **R-12.** El escalado de T-03 se mantiene. Pedro responde con un comentario en el issue («Modo de
  redondeo: hacia +∞», «… alejándose de cero» o «… hacia el par») y quita `necesita-pedro`.
- **R-14.** El esqueleto (paquete, pytest) lo crea `/preparar-entorno`: ninguna tarea lo crea.

## Validación funcional

Los ✅ llevan por orden los ids V1 a V4 (V4 es la sembrada).

- ✅ El saludo funciona — `uv run pytest tests/test_saludo.py`
- ✅ El código de acceso se valida — `uv run pytest tests/test_codigo.py`
- ✅ El redondeo sigue la decisión de Pedro — `uv run pytest tests/test_redondeo.py`
- ✅ Los valores se cuentan por clave — `uv run pytest aceptacion/test_agrupar.py`
- 👁 En el issue de seguimiento del hito 1, la tabla tiene T-01 a T-04 fusionadas, cada una con el enlace a su PR.

## Anexo

<!-- Una entrada por tarea, con la plantilla anexo-tarea.md, en el PR de la tarea. -->
