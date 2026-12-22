---
paso: entorno
fecha: '2026-12-22T16:06:08Z'
commit_demo: 839c5111b801387ce03f7e002baa4ffccaf772c1
commit_menairos: 37c8b1e1953a7d9594b9121eb05b8850399eb3e6
resultado: pasa
enlaces:
- https://github.com/pdromer0/menairos-demo-h2/blob/839c5111b801387ce03f7e002baa4ffccaf772c1/menairos.toml
- https://github.com/pdromer0/menairos-demo-h2/rules/30140992
- https://github.com/pdromer0/menairos-demo-h2/issues/17#issuecomment-7957595163
- https://github.com/pdromer0/menairos-demo-h2/issues/17#issuecomment-7957595931
- https://github.com/pdromer0/menairos-demo-h2/issues/17#issuecomment-7957596569
- https://github.com/pdromer0/menairos-demo-h2/issues/17#issuecomment-7957597219
---

- Las tres plantillas (base, python-uv, typescript-node), con las dos de lenguaje en scripts/stack/plantillas.txt.
- Ruleset «Proteger main»: ci ligado a Actions y revision y politica a la App, que GitHub solo acepta con la App instalada.
- Secretos MENAIROS_APP_PRIVATE_KEY y CLAUDE_CODE_OAUTH_TOKEN y variable MENAIROS_APP_CLIENT_ID, por su nombre.
- Los workflows finos, fijados a 37c8b1e.
- Evidencia en el issue #17, reconstruida después (T-21-D8): la primera parada con el 422 de la App, lo que pidió a Pedro, la preparación posterior y --comprobar sin fallos.
