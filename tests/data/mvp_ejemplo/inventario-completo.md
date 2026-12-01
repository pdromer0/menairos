# agua — inventario del MVP

> **Estado:** 2026-11-30. Lo escribe `inventario-mvp` en la fase 0 de `/crear-spec`.

## Estructura

- **`vasos.py`** — la orden de terminal y la cuenta (`mvp/vasos.py`). **Decisión:** mantener
- **`almacen.py`** — guarda el total en un fichero (`mvp/almacen.py`). **Decisión:** cambiar: pasará a una base de datos

## Stack detectado

- **Python sin dependencias** — solo la biblioteca estándar, sin `pyproject.toml`. **Decisión:** cambiar: el producto usará uv y python-uv

## Funcionalidades

- **Apuntar vasos** — suma `cantidad` al total (`mvp/vasos.py`). **Decisión:** mantener
- **Guardar el total** — escribe `vasos.txt` (`mvp/almacen.py`). **Decisión:** descartar: se sustituye por el almacén nuevo

## Datos

- **`vasos.txt`** — un número por fichero, sin fecha. **Decisión:** descartar: no se migra

## Calidad

- **Sin tests ni CI** — no hay carpeta de tests ni flujos. **Decisión:** cambiar: el stack nuevo trae n1 a n3

## Riesgos

- **Clave en la historia** — hay un commit antiguo con una clave. **Decisión:** cambiar: se limpia la historia antes de publicar
