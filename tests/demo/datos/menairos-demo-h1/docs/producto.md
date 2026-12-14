# menairos-demo-h1 — producto

> **Estado:** v1 (2026-12-14). Datos sintéticos de la demo del hito 1 de Menairos.

## Visión

Una biblioteca pequeña de utilidades de texto y números, que sirve solo de excusa para recorrer el
modo automático de Menairos de punta a punta.

## Problema

Probar el modo automático necesita un proyecto real con tareas reales, pero sin nada que importe si
sale mal.

## Usuarios

- **Quien prueba Menairos:** necesita un mini-hito con una tarea normal, una crítica, un escalado y
  una comprobación que falla.

## Casos de uso

- **CU-01.** Quien prueba Menairos lanza el mini-hito y comprueba que las tareas pasan por la
  revisión y la fusión como se espera.

## Alcance

- **Entra:** cuatro funciones pequeñas con sus tests.
- **Queda fuera:** cualquier dato real, empaquetado o publicación.

## Restricciones

- Datos sintéticos y ningún secreto.
- Como mucho 15 sesiones de Actions por día UTC.

## Criterios de éxito

- Las cuatro tareas llegan a `main` y, en el N.1, la comprobación sembrada (V4) pasa a verde porque
  se implementa `agrupar`, sin tocar la comprobación.
