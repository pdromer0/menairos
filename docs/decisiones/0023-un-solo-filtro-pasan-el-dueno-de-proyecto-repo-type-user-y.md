# ADR 0023 — Un solo filtro: pasan el dueño de proyecto.repo (type User) y…

- **Estado:** Aceptada
- **Fecha:** 2026-12-03
- **Tipo:** arquitectura
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-19-D1, cierre del hito 0

## Contexto

```text
El texto de cualquiera podría dar instrucciones al modelo (punto 18, ADR 0014). El login es único en GitHub, y el tipo distingue a una persona de una App
```

## Decisión

```text
Un solo filtro: pasan el dueño de proyecto.repo (type User) y menairos-agente[bot] (type Bot), con el login entero, sin distinguir mayúsculas y en ASCII. De los comentarios ignorados solo sale cuántos son
```

## Alternativas consideradas

```text
- Mirar author_association
- Pasar los comentarios ajenos marcados como no fiables
```

## Consecuencias

Las de la decisión T-19-D1, en su registro: [T-19.yaml](../specs/hito-0/decisiones/T-19.yaml).

- Actualización (2026-12-05, T-03 del H1): la App pasa solo si, además del login y el tipo `Bot`,
  coincide el id de su usuario (362780672) o `performed_via_github_app.id` (5980951), constantes de
  `github_settings.py`. El filtro recibe el objeto entero (issue, comentario, PR o revisión), no su
  usuario. `menairos contexto` solo pasa los comentarios de la App que empiezan por su marca; los
  demás se cuentan como ajenos. Registro: [T-03.yaml](../specs/hito-1/decisiones/T-03.yaml).
