# menairos-demo-h1 — hitos

> **Estado:** v1 (2026-12-14). Datos sintéticos de la demo del hito 1 de Menairos.

## Vista general

1. **Hito 1 — Utilidades de texto y números:** las cuatro funciones del mini-hito.

## Hito 1 — Utilidades de texto y números

### Objetivo

Que las cuatro funciones lleguen a `main` por el modo automático.

### Contenido

Un saludo, la validación de un código de acceso, un redondeo y un resumen de números.

### Criterios de salida

- Las cuatro tareas fusionadas y la validación funcional ejecutada.

### Demo funcional

La misma lista que «Validación funcional» de `specs/hito-1.md`, que es la que manda.

1. ✅ V1: el saludo funciona — `uv run pytest tests/test_saludo.py`
2. ✅ V2: el código de acceso se valida — `uv run pytest tests/test_codigo.py`
3. ✅ V3: el redondeo sigue la decisión de Pedro — `uv run pytest tests/test_redondeo.py`
4. ✅ V4: se cuenta cuántas veces aparece cada valor — `uv run pytest aceptacion/test_agrupar.py`
5. 👁 Tabla de estado: en el issue de seguimiento del hito 1, la tabla tiene T-01 a T-04 fusionadas, cada una con el enlace a su PR.
