# ADR 0036 — Plantilla typescript-node: Node 26, npm, TypeScript 7, Biome y Vite

- **Estado:** Aceptada
- **Fecha:** 2026-12-20
- **Tipo:** stack
- **Decidido por:** Pedro
- **Reversibilidad:** reversible
- **Origen:** T-14 del H2 (T-14-D1), plan aprobado el 2026-12-20

## Contexto

La plantilla `typescript-node` necesita una versión de Node, un gestor de paquetes y las herramientas de
sus cinco scripts (`lint`, `typecheck`, `test`, `build` y `test:e2e`). Tiene además que recomendar un
framework: `diseno.md` deja elegirlo a la especificación de cada proyecto. La sesión automática instala
desde `package-lock.json`, sin los scripts de los paquetes y sin red después (T-12).

Todas las versiones y fuentes se consultaron el **2026-12-20**: las versiones, en el registro de npm y con
`--version`; lo demás, en las páginas enlazadas.

## Decisión

| Qué | Elegido | Por qué |
| --- | --- | --- |
| Node | **26**, sin fijar más cifras | Es la LTS activa, con soporte hasta el 2029-04-30 ([calendario][node-cal]); «Production applications should only use Active LTS or Maintenance LTS releases» ([Node][node-ver]). El runner guarda la 26.13.1 ([imagen][runner]) |
| Gestor | **npm**, el que trae Node | Es el que instala T-12 y no añade otra herramienta. `npm ci` exige el bloqueo y nunca lo cambia ([npm ci][npm-ci]) |
| Tipos | **TypeScript 7.0.2** | El compilador nativo ([anuncio][ts7]) |
| Lint y formato | **Biome 2.6.11** | Un paquete para las dos cosas, que no usa el compilador de TypeScript |
| Construcción | **Vite 8.4.2** | La usa React Router. No comprueba tipos, por eso `typecheck` va aparte ([Vite][vite]) |
| Tests | **Vitest 5.1.2** | Comparte la configuración de Vite y admite Node 26 |
| Navegador | **Playwright 1.66.0**, solo *headless shell* | Es lo que instala T-12 ([navegadores][pw]) |
| Framework recomendado | **React 19 con React Router 8 en modo SPA** | React recomienda empezar con un framework y cita este ([React][react]). Con `ssr: false` sale estático ([SPA][rr-spa]): no hay servidor de Node, y encaja con un back en Python. Admite TypeScript 7 y Vite 8 |

- **La plantilla arranca sin framework** (Vite y TypeScript): la recomendación la usa `/crear-spec`.
- **Ninguna versión con menos de 7 días publicada**, tampoco las indirectas: `.npmrc` lleva
  `min-release-age=7`, y el bloqueo es el mismo que sale con `--before=2026-12-13`.
- **`package-lock.json` viaja en la plantilla:** un proyecto nace con las 99 entradas comprobadas.

## Alternativas consideradas

- **Node 24 y 22:** las dos en mantenimiento; la 22, sin soporte desde el 2027-04-30. La 22 es la del
  runner por defecto y habría evitado copiar Node antes de la sesión.
- **pnpm 12.30.1:** bloquea los scripts y espera un día por defecto ([pnpm][pnpm]), pero obliga a rehacer la
  instalación de T-12. Yarn y Bun, igual.
- **TypeScript 7.1.2:** publicada tres días antes. **6.0.3:** solo haría falta para ESLint.
- **ESLint con typescript-eslint 8.76.0:** pide TypeScript `<6.1.0`, porque la 7 «does not ship with an
  API», y su soporte sigue abierto y sin fecha ([issue][tseslint]).
- **Oxlint y oxfmt:** oxfmt aún es 0.x.
- **Frameworks:** Next 16.5.3 (trae su propio servidor, que aquí sobra), React sin framework (React no lo
  recomienda para empezar), SvelteKit 3.5.3, Nuxt 4.7.1 y Astro 7.5.2.

## Consecuencias

- **El Node de la sesión sale de la caché del runner.** Si GitHub quita el 26, la sesión para y lo dice.
  Su npm no es el de este equipo: la 26.13.1 trae npm 11.20.0.
- **Biome declara compatibilidad con la sintaxis de TypeScript 5.9** ([Biome][biome]): una sintaxis más
  nueva puede no leerla, aunque TypeScript la acepte.
- **Añadir el framework a un proyecto pasa por una persona:** la sesión automática no instala
  dependencias nuevas.
- **Cambiar de herramienta es cambiar un script** de `package.json`: el contrato son sus nombres.

[node-cal]: https://github.com/nodejs/Release/blob/main/schedule.json
[node-ver]: https://nodejs.org/en/about/previous-releases
[runner]: https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md
[npm-ci]: https://docs.npmjs.com/cli/v11/commands/npm-ci
[ts7]: https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
[vite]: https://vite.dev/guide/features
[pw]: https://playwright.dev/docs/browsers
[react]: https://react.dev/learn/creating-a-react-app
[rr-spa]: https://reactrouter.com/how-to/spa
[pnpm]: https://pnpm.io/supply-chain-security
[tseslint]: https://github.com/typescript-eslint/typescript-eslint/issues/10940
[biome]: https://biomejs.dev/internals/language-support/
