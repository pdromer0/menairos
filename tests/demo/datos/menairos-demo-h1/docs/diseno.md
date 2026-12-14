# menairos-demo-h1 — diseño

> **Estado:** v1 (2026-12-14). Datos sintéticos de la demo del hito 1 de Menairos.

## Arquitectura

Un paquete de Python, `menairos_demo_h1`, con un módulo por función.

## Componentes

- **`saludo`:** `saludar(nombre)`.
- **`codigo`:** `es_codigo_valido(codigo)`.
- **`redondeo`:** `redondear(valor)`.
- **`resumen`:** `resumen(valores)`, que usa `redondear`.

## Datos

No guarda datos: todo son funciones puras sobre texto y números.

## Stack

Python con uv, de la plantilla `python-uv` (ADR 0001).

## Entornos

Se desarrolla y se prueba en GitHub Actions, en modo automático.

## Coste

Solo las sesiones de Claude del mini-hito, dentro del tope diario.

## Riesgos

- **Una sesión se corta:** probabilidad media, impacto bajo; la política de intentos la relanza.
