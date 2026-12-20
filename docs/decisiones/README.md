# Decisiones (ADRs)

Cada ADR recoge una decisión de fondo: su contexto, la decisión, las alternativas que constan y
sus consecuencias. Los metadatos van como líneas de lista; `menairos spec validar` lee la línea
`- **Tipo:** …` (comprobación E12: debe haber al menos un ADR de tipo `stack`).

Los ADRs 0001 a 0020 se escribieron al crear el repo (T-03), a partir de las decisiones de fondo
del diseño del método (sus «puntos», que los documentos siguen citando) y de las decisiones
aceptadas en `diseno.md`. Todas las tomó Pedro el 2026-11-24 o el 2026-11-25. La reversibilidad la
propuso el chat al redactarlos y la revisó Pedro en el PR. Los 0021 a 0026 salieron del cierre del
hito 0 (`menairos cierre`). Los 0027 a 0031 los escribió T-01 del H1 con las decisiones de Pedro de
la especificación del H1: los cuatro primeros sustituyen a 0009, 0012, 0013 y 0017, y un ADR
sustituido conserva su texto y solo cambia su estado.

| ADR | Decisión | Origen | Tipo | Reversibilidad |
| --- | --- | --- | --- | --- |
| [0001](0001-menairos-v3-del-metodo.md) | Menairos es la v3 del método | 19 | proceso | reversible |
| [0002](0002-repo-propio-plugin-y-menairos-toml.md) | Repo propio, plugin de Claude Code y `menairos.toml` | 7 | arquitectura | difícil de revertir |
| [0003](0003-formato-de-la-especificacion.md) | Formato de la especificación: documentos y tareas en YAML | 8 | proceso | difícil de revertir |
| [0004](0004-registro-de-decisiones-de-los-agentes.md) | Registro de decisiones de los agentes con matriz reversibilidad × impacto | 9 | proceso | reversible |
| [0005](0005-validacion-en-dos-capas.md) | Validación en dos capas y publicación con OK de Pedro | 10 | proceso | reversible |
| [0006](0006-plantillas-por-stack-con-contrato-comun.md) | Plantillas por stack con contrato común | 11 | arquitectura | difícil de revertir |
| [0007](0007-repos-publicos-por-defecto.md) | Repos públicos por defecto | 11 | seguridad | reversible |
| [0008](0008-un-ciclo-comun-y-tres-modos.md) | Un ciclo común y tres modos | 12 | proceso | reversible |
| [0009](0009-orquestador-determinista-y-entornos.md) | Orquestador determinista y entornos de ejecución por modo (sustituida por 0027) | 13 (ampliado el 2026-11-25) | arquitectura | reversible |
| [0010](0010-fusion-automatica-por-checks-y-politica.md) | Fusión automática por tres checks y política | 14 | proceso | reversible |
| [0011](0011-escalado-con-necesita-pedro.md) | Escalado con `necesita-pedro` | 15 | proceso | reversible |
| [0012](0012-cierre-de-hito-con-informe-y-aprobar.md) | Cierre de hito con informe y `--aprobar` (sustituida por 0028) | 16 | proceso | reversible |
| [0013](0013-modelos-por-papel-y-guardarrailes.md) | Modelos por papel y guardarraíles por falta de progreso (sustituida por 0029) | 17 | proceso | reversible |
| [0014](0014-seguridad-en-repos-publicos.md) | Seguridad en repos públicos | 18 | seguridad | reversible |
| [0015](0015-plugin-para-el-criterio-cli-determinista.md) | Plugin para el criterio, CLI determinista para lo demás | `diseno.md`, «Plugin de Claude Code» y «CLI determinista `menairos`» | arquitectura | difícil de revertir |
| [0016](0016-github-por-rest-con-gh-api.md) | GitHub siempre por REST con `gh api` | `diseno.md`, «CLI determinista `menairos`» | arquitectura | reversible |
| [0017](0017-workflows-reutilizables-fijados-por-sha.md) | Workflows reutilizables fijados por SHA (sustituida por 0030) | `diseno.md`, «Workflows reutilizables» | arquitectura | reversible |
| [0018](0018-esquemas-json-como-contrato.md) | Esquemas JSON como contrato versionado | `diseno.md`, «Esquemas» | arquitectura | difícil de revertir |
| [0019](0019-estado-de-los-modulos-en-menairos-toml.md) | Estado de los módulos en `menairos.toml` | `diseno.md`, «`menairos.toml` (ejemplo)» | arquitectura | reversible |
| [0020](0020-stack-python-3-14-con-uv.md) | Stack de Menairos: Python 3.14 con uv | `diseno.md`, «Stack» | stack | difícil de revertir |
| [0021](0021-la-marca-oculta-lleva-una-huella-de-tres-partes.md) | La marca oculta lleva una huella de tres partes… | T-08-D1, cierre del hito 0 | arquitectura | difícil de revertir |
| [0022](0022-no-comprobado-bloquea-lo-publico-igual-que-con-hallazgos.md) | `no_comprobado` bloquea lo público igual que `con_hallazgos` (fase 6 y \`entorno… | T-16-D22, cierre del hito 0 | arquitectura | reversible |
| [0023](0023-un-solo-filtro-pasan-el-dueno-de-proyecto-repo-type-user-y.md) | Un solo filtro: pasan el dueño de proyecto.repo (type User) y… | T-19-D1, cierre del hito 0 | arquitectura | reversible |
| [0024](0024-el-envoltorio-de-github-permite-un-segundo-delete-quitar-la.md) | El envoltorio de GitHub permite un segundo DELETE: quitar la etiqueta… | T-23-D1, cierre del hito 0 | arquitectura | reversible |
| [0025](0025-el-formato-del-informe-es-fijo-y-es-el-contrato-con-cierre.md) | El formato del informe es fijo y es el contrato con «cierre --aprobar» (T-25)… | T-24-D3, cierre del hito 0 | arquitectura | reversible |
| [0026](0026-se-prohiben-las-fusiones-con-gh-api-pulls-n-merge-merge.md) | Se prohíben las fusiones con gh api (pulls/N/merge, merge-async y… | T-25-D3, cierre del hito 0 | arquitectura | reversible |
| [0027](0027-orquestador-determinista-y-entornos-h1.md) | Orquestador determinista y entornos de ejecución por modo (H1) | Temas 6 y 9.1 de la preparación del H1 | arquitectura | reversible |
| [0028](0028-cierre-de-hito-preparado-en-actions-y-aprobado-por-pedro.md) | Cierre de hito preparado en Actions y aprobado por Pedro | Temas 1 y 10 de la preparación del H1 | proceso | reversible |
| [0029](0029-modelos-por-papel-esfuerzo-maximo-high-y-presupuesto-en-sesiones.md) | Modelos por papel, esfuerzo máximo `high` y presupuesto en sesiones | Temas 1, 6.2 y 9 de la preparación del H1 | proceso | reversible |
| [0030](0030-workflows-reutilizables-y-un-solo-commit-de-menairos.md) | Workflows reutilizables y un solo commit de Menairos | Tema 3 de la preparación del H1 | arquitectura | reversible |
| [0031](0031-fusion-automatica-por-un-job-rest.md) | Fusión automática por un job REST, no el auto-merge de GitHub | Tema 7 de la preparación del H1 | proceso | reversible |
| [0032](0032-la-marca-de-los-comentarios-estructurados-de-la-app-es.md) | La marca de los comentarios estructurados de la App es \<!-- menairos:comentario… | T-05-D4, cierre del hito 1 | arquitectura | difícil de revertir |
| [0033](0033-la-sesion-usa-el-github-token-del-job-en-lectura-contents.md) | La sesión usa el GITHUB\_TOKEN del job en lectura (contents, issues y… | T-06-D10, cierre del hito 1 | arquitectura | reversible |
| [0034](0034-una-sola-funcion-escalation-py-dice-que-respuesta-vale-r-12.md) | Una sola función (escalation.py) dice qué respuesta vale (R-12) | T-14-D2, cierre del hito 1 | arquitectura | reversible |
| [0035](0035-la-app-menairos-agente-pasa-a-tener-actions-en-lectura-y.md) | La App menairos-agente pasa a tener Actions en lectura y escritura | T-20-D11, cierre del hito 1 | arquitectura | reversible |
| [0036](0036-plantilla-typescript-node.md) | Plantilla typescript-node: Node 26, npm, TypeScript 7, Biome y Vite | T-14-D1 del H2 | stack | reversible |

## Del punto del diseño al ADR

| Punto | ADR |
| --- | --- |
| 1–6 (contexto: propósito, quién decide, modos, suscripciones, entorno, GitHub) | Sin ADR: son el punto de partida, recogido en `producto.md` |
| 7 | 0002 |
| 8 | 0003 |
| 9 | 0004 |
| 10 | 0005 |
| 11 | 0006 y 0007 |
| 12 | 0008 |
| 13 | 0009, sustituida por 0027 |
| 14 | 0010 y 0031 |
| 15 | 0011 |
| 16 | 0012, sustituida por 0028 |
| 17 | 0013, sustituida por 0029 |
| 18 | 0014 |
| 19 | 0001 |
| 20 (piloto) | Sin ADR: la secuencia y los criterios del piloto están en `hitos.md` |

## Formato de un ADR nuevo

```markdown
# ADR NNNN — Título

- **Estado:** Propuesta | Aceptada | Sustituida por NNNN
- **Fecha:** AAAA-MM-DD
- **Tipo:** proceso | arquitectura | seguridad | stack
- **Decidido por:** Pedro | agente, validado por Pedro
- **Reversibilidad:** reversible | difícil de revertir
- **Origen:** de dónde sale la decisión (`menairos cierre` lo usa para no repetir un ADR)

## Contexto
## Decisión
## Alternativas consideradas
## Consecuencias
```
