# ADR 0031 — Fusión automática por un job REST, no el auto-merge de GitHub

- **Estado:** Aceptada
- **Fecha:** 2026-12-05
- **Tipo:** proceso
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** tema 7 de `specs/hito-1-preparacion.md` y `specs/hito-1.md` («Cambios sobre el diseño», §2.3)

## Contexto

El ADR 0010 fijó la fusión automática con tres checks obligatorios y auto-merge por *squash*. Al
especificar el H1 se verificó en la documentación de la API (2026-12-04) que el auto-merge de GitHub
no se puede activar por REST, y Menairos solo habla con GitHub por REST (ADR 0016). El ADR 0026
prohíbe las fusiones con `gh api`, salvo el camino `allow_merge` del cliente.

## Decisión

- **La fusión la hace un job con el token de la App**, por REST: `PUT /repos/{owner}/{repo}/pulls/{n}/merge`
  con `merge_method=squash` y `sha` = la cabeza que vieron los checks, por el camino `allow_merge` del
  cliente (ADR 0026). No es el auto-merge de GitHub.
- Se dispara con `workflow_run` del workflow `ci` y con `check_run` de los checks de la App
  (`revision` y `politica`); el repaso lo lanza como red de seguridad para un PR con todos los checks
  en verde.
- Fusiona solo si todos los checks obligatorios del ruleset (`ci`, `revision`, `politica` y CodeQL)
  están en verde para la cabeza actual, con el origen que exige el ruleset (`ci`, de GitHub Actions;
  `revision` y `politica`, de la App), y si, justo antes del `PUT`, `politica` vuelve a dar paso con
  los eventos del PR.
- Sin *bypass*. Un 409 o un 405 no son error: espera al siguiente evento. No toca el PR de cierre,
  que fusiona `--aprobar` (ADR 0028).
- Los tres checks, la política y las rondas siguen siendo los del ADR 0010, que no se sustituye;
  CodeQL se suma como cuarto check obligatorio (tema 12 de la preparación, T-10).

## Alternativas consideradas

- El auto-merge de GitHub, activado por el publicador al abrir el PR: no se puede activar por REST.
- Activarlo por GraphQL: descartado por el ADR 0016.

## Consecuencias

- La fusión depende de que lleguen los eventos: el fin de `ci` solo llega por `workflow_run`, y el de
  CodeQL lo fija T-10; si no hay evento, lo cubre el repaso.
- Dos checks que acaban a la vez dan dos jobs de fusión: uno fusiona y el otro recibe 405 o 409.
- El detalle, en `specs/hito-1.md` §2.3.
