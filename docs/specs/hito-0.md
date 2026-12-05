# Hito 0 — Núcleo en modo manual

> **Estado:** borrador v1 (2026-11-25), en redacción por tramos.
> - **H0.0 y H0.1:** aceptados por Pedro (2026-11-25), incluidas la verificación temprana del
>   plugin, el repo como fuente de verdad, la marca calculada de las decisiones y los formatos
>   fijos de `abiertas.md` y de los ADRs.
> - **H0.2:** aceptado por Pedro (2026-11-25): plantillas sin Jinja, manifiesto `plantilla.toml`,
>   la CLI no instala nada en el sistema, nunca sobrescribe en un repo existente, `menairos.toml`
>   lo crea `/crear-spec` y las comprobaciones remotas se verifican por la API.
> - **H0.3:** aceptado por Pedro (2026-11-25): especificación en git desde el primer minuto, orden
>   crear → validar → preparar → publicar, primer hito especificado = 1, estado de las fases en
>   `.menairos/estado-spec.toml`, fase 0 del modo MVP con gitleaks, revisor Codex con
>   `codex exec` y formato fijo del informe de revisión (E15).
> - **H0.4:** aceptado por Pedro (2026-11-25): prioridad del modo (comando > tarea > hito >
>   proyecto), lo aprobado en el plan como `decidido_por: pedro`, hooks en Python, anti-bucle
>   también en manual y `/sincronizar` como comando aparte.
> - **H0.5:** aceptado por Pedro (2026-11-25): veredictos en el propio informe, cada ✅ con su
>   orden, `cierre --aprobar` protegido con una regla `ask`, la App `menairos-agente` creada ya en
>   el H0, y el H0 cerrado con su propio `/cerrar-hito` (`v3.0.0`) y el H1 especificado con
>   `/crear-spec --siguiente`.
> - **El H0 se mantiene completo** (decisión de Pedro, 2026-11-25): no se recorta para adelantar el
>   H1.
>
> Objetivo, criterios de salida y demo funcional: `../hitos.md`. Diseño: `../diseno.md`.

## 0. Cómo se trabaja en este hito

- **Hasta que exista `/implementar` (H0.4)**, cada tarea sigue el flujo del método v2: issue →
  plan con los 8 apartados aprobado por Pedro → rama → commits con N1 → N2 al final de cada turno
  → revisión propia → una sola N3 → PR → Pedro revisa y fusiona.
- **Desde H0.4**, las tareas que quedan se hacen con `/implementar` de Menairos (modo manual): es
  su primera prueba real.
- Cada tarea escribe su entrada en el **Anexo** (§7) en el mismo PR, con el formato del método v2: qué
  se hizo, decisiones del diff, medidas, versiones incorrectas, revisión y pendiente.
- **Por tarea, con el chat** (decisiones de Pedro, 2026-11-25): el chat explica cada tarea y se
  discuten todos sus puntos al principio; el plan se valida en el chat solo en las tareas críticas
  o complicadas; Claude Code, en WSL2 y con un encargo del chat, implementa la tarea entera hasta
  dejar el PR abierto; el chat revisa el PR y Pedro fusiona. Los cambios de especificación se
  discuten en el chat y entran en el PR de la tarea que los necesita; el seguimiento del hito vive
  en el documento de seguimiento del Project.
- **T-01 a T-08 no tienen issue** (decisión de Pedro, 2026-11-25): se trabajan con encargos del
  chat y su entrada del anexo va en el PR (las de T-01 y T-02 se escribieron en el Project y entran
  en el repo con T-03). **T-08 publica con `menairos spec publicar` los issues del hito 0 en
  `pdromer0/menairos`**, su primera prueba real sobre el propio Menairos; los de las tareas ya
  hechas (T-01 a T-08) los cierra Pedro con un enlace a su PR, porque `spec publicar` nunca cierra
  nada. Desde T-09, cada tarea sale de su issue.

---

## 1. H0.0 — Arranque

### 1.1 Qué se construye

El repo `pdromer0/menairos`, con su protección, su CI y los documentos de este Project dentro, más
una **verificación temprana del plugin**: comprobar cuanto antes el mayor riesgo técnico del
diseño (que el plugin llegue a los proyectos en local y en la nube).

### 1.2 Repo y protección

| Ajuste | Valor | Cómo |
| --- | --- | --- |
| Visibilidad | Público, sin nada personal | `gh repo create` |
| Ruleset «Proteger main» | PR obligatorio; check `ci` obligatorio; rama al día; sin push forzado ni borrado; solo Pedro (su usuario, `actor_type: User`) en la lista de excepciones, **y solo a través de un PR** (modo de excepción `pull_request`): un push directo a `main` se rechaza también para él | API (`POST /repos/{o}/{r}/rulesets`) |
| Escaneo de secretos y protección de push | Activados | API, comprobado después |
| Alertas de Dependabot | Activadas (sin actualizaciones automáticas) | API |
| Informe privado de vulnerabilidades | Activado, con `SECURITY.md` | API |
| PR de forks | Aprobación obligatoria para lanzar workflows, para cualquier persona externa | API (`PUT /repos/{o}/{r}/actions/permissions/fork-pr-contributor-approval`, `all_external_contributors`) |
| Fusión | Solo *squash*; borrar la rama al fusionar; auto-merge permitido | API |
| CodeQL | Configuración por defecto | API (`PATCH /repos/{o}/{r}/code-scanning/default-setup`, lenguajes `python` y `actions`), **en T-02** |

Lo que se ajusta en la web se comprueba después por la API (lección de un proyecto anterior: «lo que se ajusta en
la web se comprueba por la API, no se da por puesto»).

Ajustes al preparar T-01 (2026-11-25, propuestos por el chat; confirmados por Pedro el 2026-11-25):

- **Primero el commit inicial, después el ruleset**: el repo se crea con un primer commit
  (`README.md` y `SECURITY.md`) y el ruleset se activa después; si no, `main` nacería bloqueada.
- **El check `ci` aún no existe en T-01**: lo crea T-02, y su job debe llamarse exactamente `ci`,
  sin matriz (una matriz cambia el nombre del check), para que coincida con el ruleset. El PR de
  T-02 trae el workflow, así que el check corre en ese mismo PR. En el paso 4 de T-01 se comprueba
  por la API que el ruleset guarda `ci`; si no lo admite, el check se añade al ruleset en T-02,
  después de su primera ejecución. **T-03 depende de T-02**, porque su PR necesita el check `ci`.
- **CodeQL pasa a T-02**: su configuración por defecto necesita código en un lenguaje que analizar,
  y en T-01 el repo solo tiene documentos. Se activa por la API, con los lenguajes `python` y
  `actions`.
- **La excepción de Pedro es solo por PR**: así la comprobación deliberada del push directo a
  `main` (1.7) falla también con su usuario, y Pedro conserva la salida de emergencia de fusionar
  un PR saltándose las reglas. La excepción es por usuario, no por rol, con el identificador
  sacado de `gh api user --jq .id`; plan B, si la API no admite el actor `User`: el rol de
  administrador, con su identificador leído por la API.
- **La aprobación de los PR de forks, por la API** (encontrado en el paso 5 de T-01): la ruta
  existe a nivel de repo, así que deja de ser un paso manual de Pedro. Valor: el más estricto,
  `all_external_contributors`.

### 1.3 Estructura inicial

```
menairos/
├── .claude-plugin/
│   └── marketplace.json       marketplace de un solo plugin, source ./plugin
├── plugin/
│   ├── .claude-plugin/
│   │   └── plugin.json        manifiesto del plugin, con la `version` del paquete desde la 3.0.0 (T-28)
│   ├── agents/                revisor-plan (T-22)
│   ├── hooks/                 hooks.json y run.sh (T-20)
│   └── skills/
│       └── implementar/       /implementar (T-22)
├── src/menairos/
│   ├── __init__.py            __version__
│   ├── cli.py                 punto de entrada `menairos` (argparse, sin dependencias)
│   ├── esquemas/              esquemas JSON (H0.1), dentro del paquete (2.2)
│   └── plantillas/            plantillas de documentos y de stack (H0.2), dentro del paquete (3.2)
├── tests/
├── scripts/                   n1.sh, n2.sh y n3.sh de base, y stack/ con las partes de python-uv (3.3, T-10)
├── docs/
│   ├── producto.md, diseno.md, hitos.md, abiertas.md
│   ├── specs/hito-0.md, specs/hito-0.tareas.yaml
│   ├── decisiones/            ADRs (1.5) e índice README.md (punto del diseño → ADR)
│   └── proceso/lecciones.md   reglas aprendidas, reutilizables entre tareas
├── .claude/settings.json      permisos del método v2 (fusión y push forzado denegados)
├── .github/
│   ├── workflows/ci.yml       N3: ruff, pyright, pytest; sin secretos; acciones fijadas por SHA
│   ├── ISSUE_TEMPLATE/        tarea, bug, idea
│   └── pull_request_template.md
├── AGENTS.md, CLAUDE.md
├── menairos.toml              la configuración del propio repo
├── pyproject.toml, uv.lock, .pre-commit-config.yaml, .python-version
└── README.md, SECURITY.md
```

- **Stack** (ADR 0020): Python 3.14 con uv; ruff, pyright en modo estándar, pytest con
  pytest-timeout, pre-commit con gitleaks. Las versiones se verifican con herramientas en el
  momento, no de memoria.
- **`AGENTS.md`**, corto: modo de trabajo de §0, comandos, convenciones de idiomas (documentación,
  commits y tests en español; código en inglés), reglas de git. El detalle, enlazado.
- **`menairos.toml` del propio repo:** `version = "3.0.0-dev"`, modo `manual`, entornos por
  defecto `nube` (manual y didáctico) y `actions` (automático), módulos `revisor_plan = "activo"` y
  el resto `inactivo`. El entorno de `menairos.toml` es el **de por defecto, no una restricción**
  (decisión de Pedro, 2026-11-25): Pedro puede trabajar en local o en la nube en los modos manual y
  didáctico; solo `donde: local` en una tarea obliga a hacerla en local.
- **Reparto por tareas** (al preparar T-02, aceptado por Pedro el 2026-11-25): T-02 crea el
  paquete, los tests, `scripts/`, la configuración del stack, el CI, las plantillas de issue y de
  PR, `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json` y `menairos.toml`; `docs/` llega con T-03;
  `.claude-plugin/marketplace.json` y `plugin/`, con T-04; `src/menairos/esquemas/`, con T-05
  (dentro del paquete; decisión de Pedro, 2026-11-27); `src/menairos/plantillas/`, con T-09 y
  T-10 (también dentro del paquete, para que viajen con la CLI; decisión de Pedro, 2026-11-27).
- **Niveles de comprobación hasta T-10** (aceptado por Pedro el 2026-11-25): `scripts/n1.sh
  [rutas…]` (ruff, pyright y los tests de las rutas dadas) y `scripts/n3.sh` (formato comprobado,
  lint, tipos y todos los tests), los dos con salida 0 o 1 y diciendo qué ejecutaron; el CI llama
  a `scripts/n3.sh`, como hará el workflow de la plantilla `base`. La N2 llega con el hook `Stop`
  (T-20). **Desde T-10**, Menairos usa los scripts que componen `base` y `python-uv` (3.3): las
  rutas de `scripts/n1.sh` son rutas de tests, y cada una va a la plantilla que la tiene por suya;
  `scripts/n2.sh` ya existe y T-20 lo engancha al hook.

### 1.4 Documentos del Project al repo

Se copian `producto.md`, `diseno.md`, `hitos.md`, `specs/hito-0.md`, `specs/hito-0.tareas.yaml` y
`abiertas.md` a `docs/`, citando los proyectos del método v2 de forma genérica, sin sus nombres
(decisión de Pedro, 2026-11-25). Desde ese momento **el repo es la fuente de verdad**: el Project se queda
con su documento de seguimiento y los demás documentos se marcan como archivados (lección
del método v2: «el repositorio es la fuente de verdad de la documentación»).

### 1.5 ADRs iniciales

Formato del método v2 (Estado, Fecha, Contexto, Decisión, Alternativas consideradas, Consecuencias)
más tres campos: **Tipo** (por ejemplo `stack`, `proceso`, `arquitectura`; lo usa la comprobación
E12), **Decidido por** (Pedro o agente) y **Reversibilidad** (reversible o difícil de revertir).
Todos con fecha 2026-11-24 o 2026-11-25 y decididos por Pedro. Los metadatos van como líneas de
lista (`- **Tipo:** …`), que es lo que lee E12. `docs/decisiones/README.md` es el índice: cada
punto del diseño del método con su ADR, y el tipo y la reversibilidad de cada uno.

| ADR | Decisión | Origen |
| --- | --- | --- |
| 0001 | Menairos es la v3 del método | Punto 19 |
| 0002 | Repo propio, plugin de Claude Code y `menairos.toml` | Punto 7 |
| 0003 | Formato de la especificación: documentos y tareas en YAML | Punto 8 |
| 0004 | Registro de decisiones de los agentes con matriz reversibilidad × impacto | Punto 9 |
| 0005 | Validación en dos capas y publicación con OK de Pedro | Punto 10 |
| 0006 | Plantillas por stack con contrato común | Punto 11 |
| 0007 | Repos públicos por defecto | Punto 11 |
| 0008 | Un ciclo común y tres modos | Punto 12 |
| 0009 | Orquestador determinista y entornos de ejecución por modo | Punto 13 |
| 0010 | Fusión automática por tres checks y política | Punto 14 |
| 0011 | Escalado con `necesita-pedro` | Punto 15 |
| 0012 | Cierre de hito con informe y `--aprobar` | Punto 16 |
| 0013 | Modelos por papel y guardarraíles por falta de progreso | Punto 17 |
| 0014 | Seguridad en repos públicos | Punto 18 |
| 0015 | Plugin para el criterio, CLI determinista para lo demás | `diseno.md`, «Plugin de Claude Code» y «CLI determinista `menairos`» |
| 0016 | GitHub siempre por REST con `gh api` | `diseno.md`, «CLI determinista `menairos`» |
| 0017 | Workflows reutilizables fijados por SHA | `diseno.md`, «Workflows reutilizables» |
| 0018 | Esquemas JSON como contrato versionado | `diseno.md`, «Esquemas» |
| 0019 | Estado de los módulos en `menairos.toml` | `diseno.md`, «`menairos.toml` (ejemplo)» |
| 0020 | Stack de Menairos: Python 3.14 con uv (tipo `stack`) | `diseno.md`, «Stack» |

### 1.6 Verificación temprana del plugin (V-plugin)

El riesgo más alto del diseño se comprueba en el primer tramo, no en el último: que el plugin de
Menairos no llegue a los proyectos, en local y en la nube, sin un paso a mano en cada sesión.

La documentación de los entornos en la nube
([cloud-environments](https://code.claude.com/docs/en/cloud-environments), tabla «What carries
over from your setup») ya responde a una parte: una sesión en la nube **no** instala los plugins
que el `.claude/settings.json` del repo declara en `extraKnownMarketplaces` y `enabledPlugins`, y
**sí** carga `.claude/skills/`, `.claude/agents/`, `.claude/commands/` y los hooks del repo.

En local, la documentación se contradice:

- [plugins/loading.md](https://code.claude.com/docs/en/plugins/loading) dice que un plugin
  habilitado solo en el `.claude/settings.json` del proyecto no carga hasta instalarlo (error
  «isn't installed here»), y también que, si falta un marketplace declarado, se clona en segundo
  plano y se descargan los plugins habilitados.
- [plugins/org.md](https://code.claude.com/docs/en/plugins/org#require-plugins-per-repository)
  solo exime de instalar a los marketplaces `directory` o `file` con `source` relativa, y el de
  Menairos se declara con la fuente `github`.

Piezas:

1. **El plugin mínimo** en `plugin/`, con la skill `hola` (`/menairos:hola`), que responde solo
   `menairos <versión> · cargado desde: ${CLAUDE_PLUGIN_ROOT}`. Claude Code sustituye la variable
   cuando carga la skill desde un plugin.
2. **El repo de prueba** `pdromer0/menairos-prueba`, público y sin protección, con un
   `.claude/settings.json` que declara el marketplace y habilita el plugin, y una copia de la
   skill en `.claude/skills/hola/` (`/hola`).

Pruebas, que hace Pedro:

| Prueba | Dónde | Cómo llega el plugin | Esperado |
| --- | --- | --- | --- |
| A1 | Local | Solo por el `.claude/settings.json` del repo, después de aceptar la confianza en la carpeta | Sin documentar (las dos páginas citadas arriba) |
| A2 | Local, solo si A1 no carga | `claude plugin install menairos@menairos --scope project` | Carga |
| B | Nube | Solo por el `.claude/settings.json` del repo | No carga (documentado) |
| C | Nube | Un script de entorno que ejecuta `claude plugin marketplace add` y `claude plugin install` antes de arrancar Claude Code | Sin documentar |
| D | Nube | La copia de la skill en `.claude/skills/` (plan B) | Carga (documentado) |

**Regla de decisión:** si C carga, el plan A para la nube es el plugin con un script de entorno,
que generará la capa nube de `menairos entorno` (T-12); si no, se aplica el plan B de
`diseno.md` («Entornos») para la nube, como decisión de Pedro. El resultado va al anexo, a
`abiertas.md` y a `diseno.md`, «Entornos».

La comprobación en `claude-code-action` se deja para H0.5, cuando haya un workflow mínimo.

### 1.7 Comprobaciones deliberadas

Como en un proyecto anterior, antes del primer push de código (T-02) se provoca a propósito cada fallo y se deshace:

| Fallo provocado | Debe saltar | Con el mensaje de |
| --- | --- | --- |
| Un fichero mal formateado | pre-commit (ruff format) | ruff |
| Un error de tipos | pre-commit (pyright) | pyright |
| Una clave falsa con formato real, inventada en el momento | pre-commit (gitleaks) | gitleaks |
| Un test que falla | CI (`ci`) | pytest |
| Un push directo a `main` | GitHub | `GH013` (ruleset) |

Cada comprobación vale solo si el fallo cae dentro de lo que la herramienta revisa (lección de
un proyecto anterior: «un hook en verde no dice qué revisó»).

### 1.8 Hecho cuando

- El repo existe con la estructura de 1.3, el CI en verde y la protección de 1.2 comprobada por la
  API.
- Los documentos están en `docs/` y los 20 ADRs en `docs/decisiones/`.
- Las cinco comprobaciones deliberadas de 1.7 se hicieron y están anotadas en el anexo.
- Las pruebas A, B, C y D de 1.6 tienen resultado, anotado en el anexo y en `abiertas.md`, y la
  decisión sobre la nube en `diseno.md`, «Entornos».

---

## 2. H0.1 — Contratos

### 2.1 Qué se construye

Los tres esquemas JSON que definen el contrato de Menairos y las dos primeras órdenes de la CLI:
`menairos spec validar` (la capa 1 de `/validar-spec`) y `menairos spec publicar`.

### 2.2 Esquemas

JSON Schema (versión 2020-12) en `src/menairos/esquemas/`, dentro del paquete, porque la CLI se
instala con `uv tool install` y solo se empaqueta `src/menairos/`; se leen con `importlib.resources`
(decisión de Pedro, 2026-11-27). Llevan `"additionalProperties": false` en todos los objetos:
**una clave desconocida es un error**, para atrapar las erratas (`modelo` por `modelos`). Los
valores por defecto se declaran en el esquema (`default`) y los aplica la CLI; no tienen valor por
defecto `motivo_critica`, `por_que_no_escalo`, `agente` ni `revisor`, porque no tienen un valor
natural (decisión de Pedro, 2026-11-27).

**Reglas comunes** (decisión de Pedro, 2026-11-27: estricto ahora donde es barato, porque relajar
una regla después no rompe ningún fichero y endurecerla sí):

- «No vacío» excluye también los textos de solo espacios.
- Un entero no se escribe como decimal (`1.0`): JSON Schema 2020-12 lo admite, así que lo comprueba
  la CLI después del esquema.
- Un campo con patrón (ids, ramas, versión, repo, idiomas, área, enlaces y ventana horaria) no
  acaba en salto de línea; también lo comprueba la CLI, porque el `$` de Python lo dejaría pasar.
- En YAML, una clave repetida es un error de lectura (`yaml.safe_load` se queda con el último
  valor sin avisar); en TOML ya lo es.

#### `menairos.schema.json` (para `menairos.toml`)

| Clave | Tipo | Obligatoria | Por defecto | Regla |
| --- | --- | --- | --- | --- |
| `menairos.version` | texto | Sí | — | Versión semántica, con prerelease y sin metadatos de build (`3.0.0`, `3.1.0-dev`; no `3.0.0+b1`) |
| `proyecto.nombre` | texto | Sí | — | No vacío |
| `proyecto.repo` | texto | Sí | — | `dueño/repo`, con las reglas de GitHub: el dueño, letras, dígitos y guiones sueltos; el repo, distinto de `.` y `..` |
| `proyecto.visibilidad` | `publico` \| `privado` | No | `publico` | |
| `proyecto.idioma_docs`, `idioma_codigo` | texto | No | `es`, `en` | Código de idioma de 2 letras |
| `stack.plantillas` | lista de textos | Sí | — | Al menos una, sin repetir; debe incluir `base` |
| `modo.defecto` | `manual` \| `didactico` \| `automatico` | No | `manual` | |
| `modo.resumen_aprendizaje` | booleano | No | `true` | |
| `entornos.*` | ver `diseno.md`, «`menairos.toml` (ejemplo)» | No | `nube`, `nube`, `actions` | |
| `modelos.*` | ver `diseno.md`, «`menairos.toml` (ejemplo)» | No | Los del ejemplo de `diseno.md` | Un modelo (`opus` \| `sonnet` \| `haiku`) o `{modelo, esfuerzo}`, con `modelo` obligatorio y `esfuerzo` `low` \| `medium` \| `high` \| `xhigh` \| `max` (por defecto, `high`, también si solo hay un modelo). `plan` e `implementacion` son `{normal, critica}`: `critica` vale para las tareas críticas y las delicadas (decisión de Pedro, T-22) |
| `revisores.*` | ver `diseno.md`, «`menairos.toml` (ejemplo)» | No | Los del punto 17 | `codex` \| `claude` |
| `autonomia.*`, `escalado.*`, `guardarrailes.*` | ver `diseno.md`, «`menairos.toml` (ejemplo)» | No | Los del ejemplo de `diseno.md` | Enteros ≥ 1; porcentajes 1–100; `rutas_protegidas` sin repetir; `ventana_horaria` vacía o `HH:MM-HH:MM` |
| `modulos.*` | `inactivo` \| `piloto` \| `activo` \| `retirado` | No | `inactivo`, salvo `revisor_plan`: `activo` (5.7) | |

Coherencias que el esquema no puede expresar y comprueba la CLI:

- `modo.defecto = "automatico"` con `proyecto.visibilidad = "privado"` → aviso (requiere GitHub
  Pro).
- `revisores.pr = "codex"` → aviso mientras la verificación del hito 0 no confirme que Codex
  puede ser check bloqueante.

#### `tareas.schema.json` (para `hito-N.tareas.yaml`)

| Clave | Tipo | Obligatoria | Regla |
| --- | --- | --- | --- |
| `hito` | entero | Sí | ≥ 0 |
| `titulo` | texto | Sí | No vacío |
| `tareas` | lista | Sí | Al menos una |
| `tareas[].id` | texto | Sí | `T-` y 2 dígitos, o 3 sin cero delante (`T-01`, `T-104`; no `T-001`, que se confundiría con `T-01`) |
| `tareas[].titulo` | texto | Sí | No vacío |
| `tareas[].rama` | texto | Sí | Prefijo `feat/`, `fix/`, `docs/`, `refactor/`, `test/`, `chore/` o `ci/` y después `[a-z0-9._-]+`; sin lo que git rechaza (`..`, un punto al principio o al final, acabar en `.lock`) |
| `tareas[].depende_de` | lista de ids | No (`[]`) | Sin repetir |
| `tareas[].area` | texto | No (`general`) | Minúsculas, dígitos y guiones |
| `tareas[].critica` | booleano | No (`false`) | |
| `tareas[].motivo_critica` | texto | Si `critica` es `true` | |
| `tareas[].complejidad` | `normal` \| `delicada` | No (`normal`) | Una delicada usa el modelo y el esfuerzo de las críticas, y nada más. No entra en el issue ni en su huella: añadirla a una tarea publicada no reescribe nada (decisión de Pedro, T-22) |
| `tareas[].donde` | `cualquiera` \| `local` | No (`cualquiera`) | |
| `tareas[].quien` | `claude` \| `codex` | No (`claude`) | |
| `tareas[].modo` | `null` \| modo | No (`null`) | `null` = el del hito |
| `tareas[].especificacion` | lista de textos | Sí | Al menos una; `fichero.md#ancla` o `fichero.md` (el fichero entero, 2.3) |
| `tareas[].criterios_aceptacion` | lista de textos | Sí | Al menos uno, no vacíos |

#### `decisiones.schema.json` (para `decisiones/T-xx.yaml`)

| Clave | Tipo | Obligatoria | Regla |
| --- | --- | --- | --- |
| `tarea` | texto | Sí | El id de la tarea |
| `decisiones` | lista | Sí | Puede estar vacía |
| `decisiones[].id` | texto | Sí | `T-xx-Dn` de la misma tarea, con el id de tarea de `tareas[].id` |
| `decisiones[].decision`, `motivo` | texto | Sí | No vacíos |
| `decisiones[].alternativas` | lista de textos | Sí | Al menos una |
| `decisiones[].reversibilidad` | `reversible` \| `dificil` | Sí | |
| `decisiones[].impacto` | `bajo` \| `alto` | Sí | |
| `decisiones[].decidido_por` | `agente` \| `pedro` | Sí | |
| `decisiones[].por_que_no_escalo` | texto | Si `decidido_por` es `agente` | |
| `decisiones[].agente`, `revisor` | texto | No | |
| `decisiones[].revision` | `pendiente` \| `aceptada` \| `corregir` \| `elevar-a-adr` | No (`pendiente`) | |

Coherencias de la CLI sobre las decisiones:

- **La marca se calcula, no se escribe:** una decisión está marcada si es `dificil` o de impacto
  `alto`. Así el agente no puede «olvidarse» de marcarla.
- **`dificil` + `alto` + `decidido_por: agente` es un error**: según la matriz del punto 9, el
  agente tenía que haber parado.
- **Un id repetido en el mismo fichero es un error** (decisión de Pedro, 2026-11-27).

### 2.3 `menairos spec validar`

```
menairos spec validar [--hito N] [--json] [--raiz RUTA]
```

- Sin `--hito`, valida el hito con el número más alto que tenga `docs/specs/hito-N.tareas.yaml`.
- Lee `menairos.toml`, `docs/specs/hito-N.md`, `docs/specs/hito-N.tareas.yaml`,
  `docs/abiertas.md` y `docs/decisiones/`.
- **Salida:** con `--json`, `{"ok": bool, "errores": [...], "avisos": [...]}`, donde cada
  elemento lleva `codigo`, `mensaje`, `fichero` y `ruta` (por ejemplo, `tareas[3].depende_de[0]`);
  sin `--json`, una lista legible por Pedro.
- **Código de salida:** `0` sin errores (aunque haya avisos), `1` con errores, `2` error de uso
  (fichero que no existe, argumentos mal). Son de uso: `--raiz` que no es una carpeta, y que falte
  `menairos.toml`, el YAML de tareas del hito, `hito-N.md`, `docs/abiertas.md` o la carpeta
  `docs/decisiones/`; el mensaje va a la salida de error y la normal queda vacía, también con
  `--json`. Lo que falta *dentro* (un fichero enlazado, un ancla, la sección, el ADR `stack`) y
  un fichero que no se puede leer (sintaxis, clave repetida, alias en bucle, no UTF-8) son
  errores de validación.
- **Orden:** si E01 o E02 fallan, no se comprueban E03–E09, que dependen de datos válidos; E10,
  E11 y E12 sí, porque no usan los datos. El E02 de un `hito` que no coincide con la N del nombre
  no corta nada: los datos son válidos. E13 solo necesita un `menairos.toml` válido: si E01
  falla, no se comprueba, y la salida dice qué grupo quedó sin comprobar. A01 y A02 miran el
  documento tal como se escribió, antes de aplicar los valores por defecto.

| Código | Comprobación |
| --- | --- |
| E01 | `menairos.toml` no cumple su esquema |
| E02 | `hito-N.tareas.yaml` no cumple su esquema, o su `hito` no es la N del nombre del fichero |
| E03 | Id de tarea repetido |
| E04 | Rama repetida entre tareas |
| E05 | Dependencia a un id que no existe |
| E06 | Una tarea depende de sí misma |
| E07 | Ciclo de dependencias: un error por cada grupo de tareas que dependen unas de otras (componente fuertemente conexa), con un ciclo de ejemplo en el mensaje (`T-02 → T-04 → T-02`, donde `→` es «depende de») |
| E08 | Enlace de `especificacion` a un fichero que no existe, que sale del repo o que difiere en mayúsculas del de disco; se resuelve desde la carpeta del YAML |
| E09 | Enlace a un ancla que no existe en el fichero |
| E10 | El hito no tiene una sola sección «Validación funcional» con al menos una comprobación ✅ o 👁 (un elemento de lista que empieza por uno de ellos), o una ✅ no termina en ` — ` y su orden entre comillas invertidas (6.2) |
| E11 | `abiertas.md` tiene puntos sin justificación |
| E12 | No hay ningún ADR de tipo `stack` |
| E13 | Una plantilla de `stack.plantillas` no está entre las plantillas de stack de la versión de Menairos instalada (se busca en su lista: `.` o `../docs` no cuentan) |
| A01 | `motivo_critica` presente en una tarea no crítica |
| A02 | Tarea sin `area` explícita (con paralelismo > 1 en `menairos.toml`) |
| A03 | Las coherencias de `menairos.toml` de 2.2 |
| A04 | `quien: codex` en una tarea cuyo modo efectivo no es manual (`tareas[].modo` o, si es `null`, `modo.defecto` de `menairos.toml`) |

H0.3 añade E14, E15 y A05 (4.5).

**Anclas (E09).** Se calculan como GitHub, verificado en T-06 con su API (anexo):

- del encabezado se toma el texto que se ve: el código sin las comillas invertidas, los enlaces
  como su texto, las entidades y los escapes resueltos, y sin etiquetas HTML, marcas de énfasis
  ni imágenes;
- se pasa a minúsculas;
- se quita todo lo que no sea una letra, una marca (los acentos combinados), una cifra decimal,
  `_`, `-` o un espacio: signos, símbolos, emoji, tabuladores, el espacio de no separación y
  cifras como `①` o `²`;
- cada espacio pasa a `-`, sin juntar guiones (`## Hito 0 — Núcleo` → `#hito-0--núcleo`);
- las letras con acento se conservan (`## Validación funcional` → `#validación-funcional`), y
  también `_` (`` ## `idioma_docs` `` → `#idioma_docs`);
- los repetidos llevan sufijo `-1`, `-2`; si el sufijo choca con otro encabezado, se añade otro
  (`Repetido`, `Repetido`, `Repetido-1` → `repetido`, `repetido-1`, `repetido-1-1`); un
  encabezado sin nada que quede (`## ✅`) no tiene ancla, pero cuenta para los repetidos.

Solo cuentan los encabezados ATX (`#` a `######`, con hasta tres espacios delante) fuera de los
bloques de código. GitHub también da ancla a los encabezados subrayados (`===`, `---`) y a los que
están dentro de una lista o una cita, pero Menairos no los cuenta: enlazar uno da E09, y en los
documentos del método no se usan. El ancla se compara tal cual (sin descodificar `%C3%B3`).

**Formato de `abiertas.md` (E11).** Cada punto abierto es un encabezado `###` y debe llevar una
línea `**Justificación:**` no vacía. Un fichero sin puntos es válido.

**ADR de tipo `stack` (E12).** Los ADRs llevan una línea `- **Tipo:** …`; basta con que uno sea
`stack`.

**Casos límite** que deben tener test:

- YAML vacío; lista `tareas` vacía; claves con valor `null`;
- YAML con anclas y alias (`&`, `*`): se aceptan, pero un alias que crea un bucle es error de
  esquema;
- ficheros con BOM o con finales de línea CRLF;
- ids con distinto relleno (`T-1` frente a `T-01`): `T-1` no cumple el patrón;
- un ciclo largo (más de 50 tareas) y varios ciclos a la vez: se informan todos, cada uno una vez;
- anclas con acentos, con signos (`¿Qué?`), con código (`` `menairos.toml` ``) y repetidas;
- un enlace sin ancla (`hito-1.md`): vale y apunta al fichero entero;
- enteros enormes en `hito` y en los umbrales;
- el primer y el último elemento de cada lista.

### 2.4 `menairos spec publicar`

```
menairos spec publicar [--hito N] [--seco] [--json] [--raiz RUTA]
```

- **Precondición:** `spec validar` sin errores. Si los hay, no publica nada, no llama a GitHub y
  sale con `1`. Sus avisos pasan a la salida.
- **Sin repo (T-18):** con `proyecto.repo = pendiente/…` no llama a GitHub, y con un 404 en la
  primera lectura para ahí; en los dos casos el error es `sin-repo`, sale con `1` y la publica
  `/preparar-entorno` cuando exista el repo.
- **La marca (T-18):** tras publicar sin errores (nunca con `--seco`), anota `[hito.N] publicado` en
  el estado de `/crear-spec`, si lo hay, y avisa de que falta su commit (`publicada-sin-commit`; si
  no se puede anotar, `estado-sin-anotar`).
- **Siempre por `gh api`** (ADR 0016), con un envoltorio fino que en los tests se sustituye por un
  doble con tope: el envoltorio es `menairos.github` y el doble, `tests/doble_github.py` (T-07).
- **El repo** es `proyecto.repo` de `menairos.toml`.
- **`--seco`** hace las mismas lecturas y muestra lo que haría sin escribir nada en GitHub.
  `/validar-spec` lo enseña a Pedro antes de pedir el OK.
- **Límites de GitHub**, comprobados antes de llamar:
  - el nombre de una etiqueta, 50 caracteres (`area:` y el área);
  - el título de un issue, 256;
  - su cuerpo, 65 536.

  Si se pasa alguno, no llama a GitHub y sale con `1`.

**Primero lee y después escribe.**
- Lee, todo paginado:
  - las etiquetas;
  - los milestones, con `state=all`;
  - los issues, con `state=all` y sin los PR;
  - las relaciones «blocked by» de cada issue abierto de una tarea.
- Si dos issues llevan la misma marca, o un cuerpo la lleva dos veces, para sin escribir nada y
  sale con `1`.
- Después escribe en el orden de abajo, con una pausa de 1 s entre dos escrituras: es lo que pide
  GitHub para no caer en su límite secundario.

Lo que hace, en este orden:

1. **Etiquetas** de `diseno.md` («Etiquetas de GitHub») y una `area:*` por cada área del YAML
   (`src/menairos/labels.py`): crea las que falten, comparando los nombres sin mayúsculas; no toca
   las que existen.
2. **Milestone**, con el `titulo` del YAML, que ya empieza por «Hito N — »:
   - lo busca por título, sin distinguir mayúsculas ni los espacios de los extremos;
   - lo crea solo si falta y algún issue nuevo lo necesita;
   - si está cerrado, lo usa igual y avisa;
   - se asigna al crear el issue: si cambia el título del hito, los issues ya publicados no se
     mueven.
3. **Issues**, uno por tarea, en el orden del YAML:
   - título `T-01 · título de la tarea`;
   - un cuerpo que genera la orden (la plantilla de issue `tarea.md` va aparte; ver
     `abiertas.md`). Solo depende del YAML y de `proyecto.repo`, y lleva:
     - un resumen: la tarea, el hito, el área y, si es crítica, su motivo;
     - los enlaces a las secciones de la especificación, en `main`;
     - los criterios de aceptación, como casillas;
     - la rama;
     - las dependencias, solo por id (`T-06, T-07`): con el título, renombrar una tarea
       reescribiría el cuerpo de todas las que dependen de ella, y perderían sus casillas
       marcadas. La relación «blocked by» ya enseña los títulos;
     - si necesita el portátil;
     - quién la hace;
     - el modo;
   - etiquetas `tipo:tarea`, `critica` si lo es, `area:*` y `modo:*` si la tarea fija modo;
   - una marca oculta en la última línea del cuerpo,
     `<!-- menairos:tarea=T-01 hito=0 modo=didactico huella=<título>.<cuerpo>.<etiquetas> -->`,
     que es lo que usa la idempotencia (no el título, que Pedro puede cambiar):
     - `modo=` dice qué `modo:*` es de publicar: el de la tarea, si el issue lo lleva una vez
       publicado;
     - va sin `modo=` si la tarea no fija modo o si el issue no lo lleva (tiene otro puesto a
       mano, o Pedro lo quitó);
     - se decide solo al escribir la marca: al crear el issue o cuando cambia la huella;
     - es lo único que mira el issue: el título, el cuerpo y la huella solo dependen del YAML y
       de `proyecto.repo`.
4. **Dependencias nativas «blocked by»**, una por cada `depende_de`, después de crear todos los
   issues. Cada una se escribe con el **id** del issue que bloquea, no con su número.

**La huella** (decisión de Pedro, 2026-11-27: en tres partes desde el plan de T-08, y con el modo
en claro en la marca desde la auditoría de T-08):
- **Qué es:** tres partes, cada una con los 16 primeros caracteres hex de un SHA-256:
  - del título;
  - del cuerpo generado, sin la marca;
  - de las etiquetas del YAML, las que lleva un issue nuevo, en minúsculas, ordenadas y una por
    línea. Incluyen el modo de la tarea también cuando el issue se queda con otro puesto a mano:
    así un choque de modo no se reescribe en cada ejecución.
- **Comparada entera,** dice si la tarea cambió.
- **Por partes,** dice:
  - qué cambió;
  - si el cuerpo actual sigue siendo el generado (antes de comparar, se pasa de CRLF a LF y se le
    quita la marca);
  - si cambiaron las etiquetas del YAML; solo entonces se tocan las del issue.
- **Una marca ilegible** se reconoce por su tarea y su hito y cuenta como cambiada:
  - es ilegible si la huella está rota, o si el `modo=` no es uno de los tres, está repetido o va
    detrás de `huella=`;
  - sin la huella no se lee el `modo=`, así que el `modo:*` del issue cuenta como puesto a mano.
- **Solo cuenta la marca que ocupa una línea entera fuera de los bloques de código**: un issue que
  cita el cuerpo de otro dentro de un bloque no se lleva su marca.

**Etiquetas de un issue.** Publicar solo añade o quita las suyas:
- `tipo:tarea`, `critica` y `area:*` lo son siempre, porque solo las pone el script (3.4);
- un `modo:*` lo es solo si lo dice la marca (`modo=`);
- nunca toca `en-curso`, `necesita-pedro`, `aprobado-pedro` ni un `modo:*` que la marca no diga;
- si la tarea fija un modo y el issue tiene otro puesto a mano, se queda el de Pedro, con un
  aviso, y la marca va sin `modo=`;
- un `modo:*` puesto a mano igual al de la tarea pasa a ser de publicar si el issue lo lleva
  cuando se reescribe la marca (decisión de Pedro tras la auditoría de T-08): si el YAML quita o
  cambia después el modo, publicar lo quita.

**Idempotencia.** Una segunda ejecución sin cambios no hace ninguna escritura.

| Situación | Qué hace |
| --- | --- |
| Tarea nueva | Crea su issue y sus dependencias |
| Misma huella, aunque Pedro haya editado el issue a mano | No toca el issue |
| Huella distinta, issue abierto | Vuelve a leer el issue y reescribe solo las partes que cambiaron, con la marca nueva. El título, si cambió el suyo. El cuerpo, si cambió el suyo; si no, solo cambia la marca dentro del cuerpo actual, y se conserva lo editado a mano. Las etiquetas, si cambiaron las suyas. Si reescribe un cuerpo o un título editados a mano, lo avisa |
| Huella distinta, issue cerrado | No toca nada, tampoco sus dependencias; lo informa como aviso |
| Tarea borrada del YAML | No cierra ni borra el issue; lo informa como aviso |
| Dependencia nueva, quitada o que falta | Añade o quita la relación «blocked by», cambie o no la huella |
| Fallo a mitad | La siguiente ejecución completa lo que falta, sin duplicar |

**Las dependencias entre tareas del hito solo se gestionan en el YAML** (`depende_de`; decisión
de Pedro, 2026-11-27):
- se sincronizan en cada ejecución, en el issue abierto de cada tarea del YAML, frente a todos los
  issues que llevan una marca del hito, también los de tareas borradas del YAML. Las relaciones
  del issue de una tarea borrada no se tocan, igual que el resto de ese issue;
- por eso, **una relación «blocked by» que se añada a mano entre dos issues del hito se quita en
  la publicación siguiente**;
- las relaciones con cualquier otro issue (un bug, otro hito, otro repo) no se tocan, y las de un
  issue cerrado tampoco.

**Nunca borra ni cierra nada** (las reglas del método v2: nada de `DELETE` por la API), salvo una
excepción (decisión de Pedro, 2026-11-27): quitar una relación «blocked by» entre dos issues, que
borra un enlace y no datos. El envoltorio de `gh api` la permite con una lista explícita de patrones
de ruta y rechaza cualquier otro `DELETE` antes de llamar a `gh`. **La lista tiene dos patrones**: a
esa excepción se suma otra (decisión de Pedro, 2026-11-30, T-23): quitar la etiqueta `en-curso` de
un issue (`DELETE …/issues/{n}/labels/en-curso`), que borra una marca y no datos y es lo que hace
`menairos sincronizar` (5.6). Es el patrón exacto (`fullmatch`, sin consulta, solo ese nombre de
etiqueta: ni otra del issue ni la del repo). No cambia la regla de `.claude/settings.json` que
prohíbe `gh api … DELETE` al agente: lo hace la CLI, no el agente.

**Salida:**
- con `--json`: `{"ok", "seco", "repo", "hito", "creados", "actualizados", "quitados",
  "sin_cambios", "avisos", "errores"}`. Cada elemento lleva `tipo` (`etiqueta`, `milestone`,
  `issue` o `dependencia`); los avisos y los errores llevan `codigo` y `mensaje`;
- sin `--json`: un resumen legible;
- sale con `0` si se publicó todo (aunque haya avisos), `1` con errores y `2` en un error de uso,
  como `spec validar`. Son errores los de la especificación, un límite, una marca repetida o un
  fallo de GitHub. En este último, la salida dice qué escritura falló:
  - con resultado desconocido, si no hubo respuesta o fue un 5xx;
  - que no se guardó, si GitHub la rechazó con un 4xx.

| Avisos | Cuándo |
| --- | --- |
| `issue-cerrado` | La tarea cambió y su issue está cerrado |
| `tarea-borrada` | Un issue con la marca de una tarea que ya no está en el YAML |
| `cuerpo-reescrito`, `titulo-reescrito` | Se reescribió un cuerpo o un título editados a mano |
| `modo-a-mano` | La tarea fija un modo y el issue tiene otro puesto a mano |
| `marca-ilegible` | La marca no se puede leer (la huella o el `modo=`) |
| `milestone-cerrado` | El milestone del hito está cerrado |
| `posible-duplicado` | Un issue sin marca con el título de una tarea que aún no tiene issue |
| `issue-cambiado` | El issue se cerró o perdió su marca entre la lectura y la escritura: no se tocan ni él ni sus dependencias |

Los errores son los de `spec validar`, más `limite`, `marca-repetida` y `github`.

**Casos límite** que deben tener test (con el doble de GitHub):

- repo sin ninguna etiqueta ni milestone;
- un issue con la marca oculta, pero editado a mano por Pedro (título cambiado): se reconoce por
  la marca;
- dos issues con la misma marca (un error de antes): para y lo informa, sin escribir;
- fallo de la API a mitad de la publicación: la siguiente ejecución completa lo que faltaba sin
  duplicar;
- paginación: más de 100 issues o etiquetas en el repo;
- una dependencia a una tarea cuyo issue está cerrado: se crea igual;
- un cuerpo guardado con CRLF, como lo deja la web: se reconoce igual.

**Verificado en T-08** (anexo), en la documentación de GitHub y contra el repo de prueba:
- `POST …/issues/{n}/dependencies/blocked_by` con `{"issue_id": <id>}`, el id del issue que
  bloquea, responde 201 con el issue bloqueado;
- `DELETE …/issues/{n}/dependencies/blocked_by/{id}` responde 200 con el issue bloqueado;
- un duplicado, o un issue que depende de sí mismo, da 422 con solo un `message`;
- un id que no existe da 404;
- se puede depender de un issue cerrado, y el listado lo incluye.

### 2.5 Hecho cuando

- Los tres esquemas están en `src/menairos/esquemas/`, con un ejemplo válido y uno inválido por
  regla en `tests/data/esquemas/`.
- `menairos spec validar` detecta los errores E01–E12 y los 4 avisos de 2.3, cada uno con su test, y
  los casos límite tienen test. E13 llegó en T-10, con las plantillas de stack.
- `menairos spec publicar` es idempotente contra el doble de GitHub y tiene test cada caso de la
  tabla de idempotencia y cada caso límite.
- Una publicación real contra `pdromer0/menairos-prueba` con un YAML de ejemplo, ejecutada dos
  veces: la segunda no escribe nada. Anotado en el anexo.

---

## 3. H0.2 — Plantillas y entorno

### 3.1 Qué se construye

- Las **plantillas de documentos** que usan `/crear-spec`, `/implementar` y `/cerrar-hito`.
- Las **plantillas de stack** `base` y `python-uv`, que cumplen el contrato común.
- **`menairos entorno`**, con sus cuatro capas y su modo `--comprobar`.
- El comando **`/preparar-entorno`** del plugin, una capa fina sobre la CLI.

### 3.2 Plantillas de documentos

En `src/menairos/plantillas/docs/`, dentro del paquete para que viajen con la CLI instalada (se
leen con `importlib.resources`, como los esquemas). Los encabezados son **fijos**: los usan las
anclas de las tareas y las comprobaciones de `spec validar`, así que cambiar uno es un cambio de
contrato; un test comprueba cada uno.

| Plantilla | Secciones fijas |
| --- | --- |
| `producto.md` | Visión · Problema · Usuarios · Casos de uso · Alcance · Restricciones · Criterios de éxito |
| `diseno.md` | Arquitectura · Componentes · Datos · Stack · Entornos · Coste · Riesgos |
| `hitos.md` | Vista general · un `##` por hito con Objetivo, Contenido, Criterios de salida y Demo funcional |
| `hito-N.md` | Objetivo · una sección por bloque de trabajo · Validación funcional · Anexo |
| `hito-N.tareas.yaml` | El esqueleto del esquema, con una tarea de ejemplo comentada |
| `abiertas.md` | Explicación del formato (`###` + `**Justificación:**`) y ningún punto |
| `adr.md` | Estado · Fecha · Tipo · Decidido por · Reversibilidad · Contexto · Decisión · Alternativas consideradas · Consecuencias |
| `decisiones-tarea.yaml` | `tarea` y `decisiones: []` |
| `anexo-tarea.md` | Qué se hizo · Decisiones del diff · Medidas · Versiones incorrectas · Revisión · Pendiente |
| `revision-hito-N.md` | Bloqueantes · Mejoras · Preguntas para Pedro · Predicción de paradas (4.3) |
| `inventario-mvp.md` | Estructura · Stack detectado · Funcionalidades · Datos · Calidad · Riesgos (4.2) |
| `pull_request_template.md` | Resumen · Closes #N · Decisiones · Comprobaciones · Revisión propia · Pendiente · Métricas |
| Plantillas de issue | Tarea, bug e idea, y `config.yml` (sin issues en blanco); la de Tarea lleva las secciones del cuerpo que genera `spec publicar` (2.4), sin la marca |

**Sustitución de valores sin dependencias:** los huecos se escriben `{{clave}}`
(`{{proyecto.nombre}}`, `{{hito.numero}}`) y los rellena la CLI (`menairos.templates`). No hay
lógica dentro de las plantillas (nada de Jinja):

- los valores salen de `menairos.toml`, validado y con sus valores por defecto, con claves de
  tabla separadas por puntos, y de unas pocas claves que pasa quien llama: `hito.numero`,
  `hito.titulo`, `fecha`, `tarea.id`, `tarea.titulo`, `adr.numero`, `adr.titulo` y `adr.tipo`;
- un valor es un texto no vacío, sin saltos de línea ni caracteres de control, o un entero; un
  booleano, una tabla o una lista es un error;
- un hueco mal escrito (`{{ clave }}`, sin cerrar), un hueco sin rellenar o una clave que no existe
  es un error; salen todos a la vez, con su línea;
- un `{{` literal se escribe `\{{`; el texto se recorre una sola vez, así que un valor con `{{…}}`
  se queda tal cual;
- en las plantillas YAML, un texto solo va en un hueco entre comillas dobles (`"{{clave}}"`), y
  la CLI lo escapa como dentro de ellas; fuera de comillas, solo un entero;
- lo que escribe el autor va en comentarios HTML, nunca en un hueco.

### 3.3 Plantillas de stack y contrato común

Cada plantilla de stack es una carpeta en `src/menairos/plantillas/stacks/` (dentro del paquete,
para que viaje con la CLI) con un **manifiesto `plantilla.toml`** y una carpeta `ficheros/` que
refleja el proyecto. **Cada fichero lleva el sufijo `.plantilla`**, que la composición quita: así
git no lee el `.gitignore` anidado, ruff no toma el `pyproject.toml` anidado y pyright y
`check-yaml` no se topan con los huecos (decisión de Pedro, T-10). Los huecos son los de 3.2,
también en las rutas (`src/{{paquete}}/__init__.py`), más `{{paquete}}`: el nombre del proyecto en
minúsculas y con `-` → `_`. El nombre tiene que ser ASCII, empezar por letra y separar las palabras
con un solo `-` o `_`, y el paquete no puede ser una palabra reservada ni un módulo de la
biblioteca estándar; si no, la composición da un error (solo si alguna plantilla usa el hueco).

El manifiesto lo valida `esquemas/plantilla.schema.json`. Hay dos tipos: **`base`** (una sola, que
se llama así, y la llevan todos los proyectos) y **`lenguaje`** (al menos una por stack; las
extras llegarán con su tipo):

```toml
[plantilla]
nombre = "python-uv"
version = "1.0.0"
tipo = "lenguaje"
requiere = ["base"]

[herramientas]                   # lo que comprueba la capa local; lista cerrada, con su fecha
uv = ">=0.13.10"                 # comprobada con herramientas al crear la plantilla
python = "3.14"

[propiedad]                      # lo que es de la plantilla (solo las de lenguaje)
extensiones = [".py", ".pyi"]
carpetas = ["src/", "tests/"]

[ordenes]                        # el contrato común: /implementar y los hooks solo usan estas
formato = "uv run --frozen ruff format ."
formato_fichero = "uv run --frozen ruff format {fichero}"   # hook PostToolUse (5.5)
lint = "uv run --frozen ruff check ."
tipos = "uv run --frozen pyright"
tests_area = 'uv run --frozen pytest -m "not slow" {rutas}'

[permisos]                       # reglas de .claude/settings.json
permitir = ["Bash(uv run *)", "Bash(uv sync *)"]

[ficheros]
fusionables = [".gitignore", ".pre-commit-config.yaml", ".github/workflows/ci.yml", "AGENTS.md"]

[[comprobaciones]]               # las deliberadas (3.6)
nombre = "formato"
provoca = "un fichero Python mal formateado"
salta = "pre-commit"             # pre-commit | n3 | github
mensaje = "hook id: ruff-format"
```

`base` declara en `[ordenes]` las del proyecto (`n1`, `n2` y `n3`), en `[permisos]` las
prohibiciones (`denegar`), la regla `preguntar` de `menairos cierre N --aprobar` (6.3) y lo que se
permite, y en `[[comprobaciones]]` la clave falsa y las dos remotas.

- **Las versiones del manifiesto** se fijan al crear la plantilla, comprobadas con herramientas en
  ese momento, y se anotan con su fecha.
- **Propiedad** (decisión de Pedro, T-10): un fichero es de la plantilla cuya extensión coincide
  (lo que va tras el último punto del nombre, quitados los puntos del principio); si ninguna, de la
  dueña de la carpeta que lo contiene. Dos plantillas no comparten extensiones ni tienen carpetas
  que se solapen. `formato_fichero` se elige solo por extensión.
- **Cómo lo usan T-20 y T-22:** `menairos.stacks.contract()` da el `Contract`. El hook
  `PostToolUse` (5.5) llama a su `format_command(fichero)` en el mismo proceso. `/implementar`
  (5.2) ejecuta `scripts/n1.sh` con las rutas de tests, que las reparte solo. No hay una orden de
  la CLI para elegir el `tests_area` (decisión de Pedro, T-22): `templates_for` (un fichero tocado
  sin dueña, como `docs/…`, se ignora) y `tests_commands` (una ruta de test sin dueña es un error)
  quedan en la librería.
- **Composición:** la CLI aplica las plantillas en el orden de `requiere` (cada una detrás de las
  que requiere) y, entre las demás, en el de `stack.plantillas`. Son errores una plantilla que no
  existe, un `requiere` que no está en `stack.plantillas`, un ciclo, un stack sin plantilla de
  lenguaje y dos plantillas que traen el mismo fichero sin declararlo las dos fusionable. Los
  fusionables se combinan así:

  | Fichero | Regla |
  | --- | --- |
  | `.gitignore` | El de `base` tal cual y, tras una línea en blanco, las líneas nuevas de cada plantilla |
  | `.pre-commit-config.yaml` | Cada fragmento empieza por `repos:`; los cuerpos se unen con una línea en blanco (los hooks se suman) |
  | `.github/workflows/ci.yml` | `base` trae el job con una línea marcador; los pasos de cada plantilla de lenguaje (preparar su herramienta) la sustituyen |
  | `AGENTS.md` | El de `base` y la sección de cada plantilla |

- **Lo que genera el código** (no son plantillas, y ninguna plantilla los puede traer):
  `.claude/settings.json`, con las reglas de `[permisos]` de cada plantilla, el marketplace de
  Menairos fijado a `v<menairos.version>` (sin `ref` si es una versión previa, como `3.0.0-dev`,
  que aún no tiene etiqueta) y el plugin habilitado; `scripts/stack/plantillas.txt`, una línea
  por plantilla de lenguaje con lo que es suyo; y `scripts/entorno-nube.sh` (3.4), para que vaya en
  el mismo commit que las plantillas (decisión de Pedro, T-12). **En el H0, `.claude/settings.json` es igual en los
  tres modos** (decisión de Pedro, T-10): el fichero es uno por repo y el modo es por tarea, y un
  `ask` ya falla cerrado en Actions; las diferencias por modo, si hacen falta, llegan en el H1.
- **La N3 de un proyecto generado no valida su especificación** todavía (`abiertas.md`).

**`base`** (todo proyecto la lleva): `.gitignore`; pre-commit con gitleaks y las comprobaciones
de higiene (fin de fichero, espacios finales, YAML y TOML válidos); `SECURITY.md`; el workflow `ci`
fino, que llama a la orden `n3` del contrato; `AGENTS.md` y `CLAUDE.md` base; los scripts del
proyecto, que componen las partes de cada plantilla de lenguaje; y las plantillas de PR e issue de
`.github/` (#57), que la composición copia tal cual de las de documentos (3.2), su única copia: como
`.claude/settings.json`, ninguna plantilla de stack las puede traer.

**`python-uv`:** `pyproject.toml` (Python 3.14; ruff; pyright en modo estándar; pytest con
`timeout = 60` y la marca `slow`); `src/{{paquete}}/__init__.py`; `tests/test_humo.py`;
`.python-version`; hooks locales de ruff y pyright con `uv run --frozen`; los pasos de uv del CI;
y sus partes `scripts/stack/python-uv/n1.sh` (admite `--sin-tests`) y `n3.sh`.

| Script | Qué hace | Cuándo |
| --- | --- | --- |
| `scripts/n1.sh [rutas de tests…]` | Reparte las rutas por propiedad (una ruta sin dueña o fuera del repo es un error) y ejecuta la parte N1 de cada plantilla de lenguaje: con sus rutas, sin argumentos si no se dio ninguna, o con `--sin-tests` si ninguna es suya | Antes de cada commit |
| `scripts/n2.sh` | La N1 con sello: solo si el árbol cambió desde el último verde. La huella es el árbol de git de un índice temporal con todo lo no ignorado; el sello, en `.cache/menairos/` | Al final de cada turno (hook `Stop`) |
| `scripts/n3.sh` | La parte N3 de cada plantilla: formato comprobado, lint, tipos y todos los tests | Antes del push y en el CI |

Los tres ejecutan todas las partes aunque falle una, salen con `0` en verde y `1` en rojo (sea cual
sea el código de la parte) y dicen qué ejecutaron (lección de un proyecto anterior: un verde sin
decir qué revisó no vale). Son bash porque el CI de un proyecto no tiene la CLI (ver arriba) y el
contrato sirve para cualquier lenguaje. **Un test vigila que no se separen de Menairos**: `base` +
`python-uv` con el `menairos.toml` del repo dan sus scripts, su CI y sus hooks, salvo una lista
declarada de diferencias (decisión de Pedro, T-10).

### 3.4 `menairos entorno`

```
menairos entorno [local|repo|github|nube] [--comprobar] [--json] [--raiz RUTA]
```

Sin capa, recorre las cuatro en orden. Cada paso **comprueba, actúa si hace falta y vuelve a
comprobar**; repetir la orden no cambia nada si ya está todo puesto. Cada paso termina en uno de
cuatro estados: `ok` (ya estaba), `hecho` (lo ha hecho ahora), `manual` (le toca a Pedro, con
instrucciones) o `error`.

| Capa | Qué comprueba y hace |
| --- | --- |
| **local** | Herramientas del manifiesto y sus versiones (`git`, `gh` con sesión, `uv`, `claude`; `codex` si algún revisor de `menairos.toml` es Codex, y `docker` si una plantilla lo pide); el repo bajo `~/proyectos/` (si no, aviso) y nunca en una unidad de Windows (`/mnt/<letra>/`); `.wslconfig` con memoria y swap (solo aviso). Solo lee |
| **repo** | Aplica las plantillas sin sobrescribir; lo que necesita cada plantilla de lenguaje (en python-uv, `uv sync` y `pre-commit install`); primer commit en `main` si el repo es nuevo, con todo lo que no ignora el `.gitignore` y sin push |
| **github** | Comprueba la raíz, la sesión, el repo y todas las URL de `origin`. Crea el repo con la visibilidad de `menairos.toml` (`POST /user/repos`, `git remote add` y `git push` de `main` con la credencial de `gh`). Aplica los ajustes de 1.2: fusión solo por *squash* y borrar la rama al fusionar; ruleset de `main`; auto-merge permitido; escaneo de secretos y protección de push; alertas de Dependabot sin actualizaciones automáticas; informe privado de vulnerabilidades; aprobación de los PR de forks; las etiquetas base de `spec publicar` (las `area:*` son suyas); y CodeQL con su configuración por defecto. La GitHub App sale como paso no verificable |
| **nube** | Comprueba `scripts/entorno-nube.sh` y, si falta, lo escribe. El script instala la CLI y el plugin de Menairos (como en T-04), fijados a `v<versión>` o, en una versión previa, desde la rama por defecto; ejecuta `uv sync`, comprueba `gh` y, en Claude Code, amplía a 15 minutos el tiempo máximo de los comandos, para que quepa la N3. Exige decir la plataforma (`MENAIROS_NUBE=claude` o `codex`), así que no hace nada en el portátil. Da las instrucciones para dar acceso al repo a la app de Claude y para pegar el script en la nube de Claude Code y de Codex |

Decisiones de comportamiento:

- **La CLI no instala herramientas del sistema** (uv, gh, Docker…): las comprueba y, si faltan o
  son viejas, da la orden exacta para instalarlas como paso `manual`. Solo actúa dentro del
  proyecto y en GitHub.
- **En un repo que ya existe (modo MVP), nunca sobrescribe:** aplica lo que falta y lista los
  conflictos (un `pyproject.toml` que ya existe, un CI distinto) para que los resuelva
  `/preparar-entorno` con Pedro. La excepción es un `.gitignore` cuyas líneas no vacías ya están
  todas, tal cual, en el de la plantilla: lo sustituye por ese sin preguntar (`sustituidos`), y con
  `--comprobar` es `ok` (`sustituibles`) (#70).
- **Con `--comprobar`, un fichero de la plantilla con otro contenido no es un conflicto**, sino
  información (`cambiados_por_el_proyecto`): las tareas cambian `.gitignore` o `pyproject.toml`, como
  deben, y el paso sigue en `ok` (decisión de Pedro, #65). Siguen sin estar en verde el que falta, un
  enlace simbólico, algo que no es una carpeta o un fichero donde toca y el bit de ejecución (también el
  de un script cambiado). Al escribir no cambia nada: son conflictos.
- **`menairos.toml` lo crea `/crear-spec`**, porque es donde se decide el stack.
  `/preparar-entorno` lo necesita y para si no existe.
- **La capa repo para en su primer paso que no queda en `ok` o `hecho`**, y lista los que no
  ejecutó. Sin capa, solo se ejecuta si la local queda en verde. Con conflictos, no hay
  `uv sync`, ni `pre-commit install`, ni primer commit (decisiones de Pedro, T-11).
- **Salida:** `0` si todo queda en `ok` o `hecho`; `1` si hay algún `manual` o `error`; `2` si no
  se puede ejecutar (sin `menairos.toml`, o con uno no válido). Un aviso no cambia el estado.
- **Pasos no verificables:** lo que solo puede comprobar Pedro es `manual`, con lo que hay que
  mirar, pero lleva `"verificable": false` y no cuenta para el verde ni para la salida. La última
  línea dice cuántos hay.

Decisiones de las capas github y nube (Pedro, T-12):

- **Publicar solo con `menairos entorno github`:** crear el repo y hacer el primer push no se puede
  deshacer desde la CLI, así que sin nombrar la capa salen como `manual`, con los commits y ficheros
  que se publicarían. `menairos.toml`, las plantillas y `uv.lock` tienen que estar en un commit de
  `main`. Si el repo va a ser público y tiene más de un commit, recuerda pasar gitleaks por toda la
  historia. Nunca se hace push a un repo con ramas, ni se cambia la visibilidad.
- **Claves en la historia del MVP (T-16):** si `.menairos/estado-spec.toml` dice `mvp.secretos` distinto de
  `limpio` (`con_hallazgos` o `no_comprobado`), crear el repo o subir `main` a uno **público** es un `error`
  (también con `--comprobar` y sin permiso para publicar), sin escribir nada en GitHub; lo que se borró
  después de un commit se publica con el repo, y una historia sin comprobar puede tener claves. El mensaje
  cita `menairos spec secretos --anotar`. Con el repo privado, o sin `[mvp]`, no cambia nada; un estado
  ilegible también es un `error` para un repo público, porque no se puede saber.
- **Identidad:** si la sesión de `gh` no es la del dueño (también en los repos de una organización),
  el repo se renombró o alguna URL de `origin` es de otro, es un `error`, sin escribir nada.
- **Qué capas corren sin nombrar ninguna:** repo espera a local; github y nube esperan a repo (nube
  no espera a github). Con `--comprobar`, github y nube corren siempre.
- **Cuándo para la capa github:** en un paso previo (raíz, sesión, repo y `main`) que no queda en
  verde y en cualquier `error`. Los ajustes son independientes: un `manual` no la para. Repetir la
  orden completa lo que falte.
- **Un ruleset «Proteger main» distinto** es `manual`, con las diferencias, y nunca se reescribe. Un
  check obligatorio de más es solo un aviso; una regla desconocida o repetida, otra excepción o un
  `ci` ligado a una app son diferencias.
- **Repo privado:** lo que GitHub no ofrece es un aviso: el ruleset (sin GitHub Pro), CodeQL (sin
  GitHub Advanced Security), el auto-merge y el escaneo de secretos. Los dos últimos solo se saben
  al activarlos: si faltan, con `--comprobar` son pasos no verificables (pero si solo falta una de
  las dos opciones de secretos, el plan las tiene, y cuenta). El informe privado y los PR
  de forks no aplican. Nunca es un aviso un límite de uso, ni un 422 del ruleset o de CodeQL.
- **Actualizaciones automáticas de Dependabot activadas:** `manual`, porque la API solo las
  desactiva con un `DELETE`.
- **CodeQL** está en `ok` cuando tiene lenguajes analizados. Es `manual` si `main` aún no tiene
  código, si su primer análisis no ha terminado o si ya hay un CodeQL avanzado (que la configuración
  por defecto desactivaría).
- **GitHub tarda unos segundos en mostrar algunos cambios:** si un ajuste recién escrito sigue
  saliendo como pendiente, o aún no se ve el repo recién creado, la rama recién subida o que `main`
  es la rama por defecto, se repite solo la lectura, hasta 3 veces (esperas de 1, 2 y 4 s). Nunca se
  repiten las escrituras ni el push.

**Pasos manuales de Pedro**, los tres no verificables: crear la GitHub App `menairos-agente` e
instalarla (en H0 solo se deja preparado, y sin permisos GitHub solo deja instalarla en la cuenta,
sin elegir repos; se usa en H1), **dar acceso al repo a la app de Claude para GitHub** (sin él, una
sesión en la nube da 403 al hacer push y al poner etiquetas; T-14, desde el hallazgo de T-24) y pegar
el script en el entorno de la nube de Claude Code (y en el de Codex, si se usa). Objetivo: **15
minutos como mucho**, medido en el anexo.

**`--comprobar`** no escribe nada: el cliente de GitHub rechaza todo lo que no sea un `GET`.
Verifica por la API todo lo que se puede verificar (también lo que Pedro hizo en la web). Lo que la
orden haría sale como `manual`, con la orden exacta (`menairos entorno repo`, `github` o `nube`).

### 3.5 `/preparar-entorno`

El comando del plugin, una capa fina sobre la CLI:

1. Lee `menairos.toml`; si no existe, para y pide `/crear-spec`.
2. Ejecuta `menairos entorno --comprobar --json`, que no escribe nada, y lo explica en pocas
   líneas.
3. **Pide permiso antes de las escrituras en GitHub** (crear el repo, cambiar ajustes) en los
   modos manual y didáctico. Con el OK, prepara el repo (`menairos entorno repo`) y, si aún no está
   publicado, commitea las plantillas con Pedro; después ejecuta `menairos entorno github` y
   `menairos entorno nube`.
4. Si hay conflictos con ficheros que ya existen, los resuelve con Pedro, uno a uno.
5. Lanza las comprobaciones deliberadas (3.6).
6. Enseña la lista de pasos manuales y, cuando Pedro dice que están hechos, ejecuta
   `menairos entorno --comprobar` hasta tenerlo en verde.
7. Si la especificación del hito está aprobada y sin publicar (4.3; `spec estado`), ofrece
   publicarla ahora, con el `--seco` delante y el OK de Pedro. Sin aprobar, falta `/validar-spec`;
   un proyecto sin estado de `/crear-spec` se publica si Pedro dice que está aprobada.

En modo didáctico, explica antes qué es cada pieza (ruleset, pre-commit, gitleaks…).

### 3.6 Comprobaciones deliberadas automáticas

```
menairos entorno comprobaciones [--json]
```

- Las comprobaciones **locales** del manifiesto (formato, tipos, clave falsa, test que falla) se
  ejecutan en un **worktree temporal**: provoca el fallo, lanza el hook o la N3, comprueba que
  falla **con el mensaje esperado** y lo deshace. El árbol de trabajo nunca se toca.
- Las **remotas** (que el CI exige el check y que el ruleset rechaza el push a `main`) no se
  provocan: se verifican leyendo por la API la configuración del ruleset y del check obligatorio.
- La clave falsa se inventa en cada ejecución con el formato de un proveedor real y nunca se
  escribe fuera del worktree temporal.

Decisiones de T-13 (Pedro):

- **El worktree comparte `.git`**, así que un `git add` dejaría la clave como objeto suelto en el
  repo real. Los objetos nuevos van a una carpeta temporal (`GIT_OBJECT_DIRECTORY`) y el `.git` real
  se ve solo para leer (`GIT_ALTERNATE_OBJECT_DIRECTORIES`): al acabar, `.git` queda idéntico.
- **Se prueba `HEAD`**: los cambios sin commit se avisan y no entran; sin ningún commit, las locales
  son `manual`.
- **Las de pre-commit llevan control** (la misma orden con la versión buena del fichero, que tiene
  que pasar); la N3 no, pero su salida tiene que nombrar el test provocado.
- **Las provocaciones están en una tabla del código** por plantilla, no en el manifiesto.
- **Las remotas se leen, no se provocan**, y el paso lo dice. En un repo privado sin GitHub Pro son
  `manual` no verificable.
- `comprobaciones` no es una capa: `menairos entorno` sin capa no la ejecuta, y `--comprobar` se
  acepta y no cambia nada. Salida: 0, 1 o 2 como la de las capas.

### 3.7 Casos límite

Deben tener test (los de GitHub, con el doble con tope):

- carpeta vacía, carpeta con ficheros sueltos y repo con historia;
- el repo existe en GitHub pero no en local, y al revés;
- una plantilla que no existe; dos plantillas que traen el mismo fichero no fusionable;
- un hueco `{{…}}` sin rellenar, y una clave que no existe en `menairos.toml`;
- `gh` sin sesión iniciada; una herramienta por debajo de la versión del manifiesto;
- repo en `/mnt/c/…`;
- repo privado sin GitHub Pro (el ruleset devuelve error): aviso, no fallo;
- un fallo a mitad de la capa github: la siguiente ejecución completa lo que faltaba;
- `--comprobar` repetido dos veces seguidas: mismo resultado, ninguna escritura.

### 3.8 Hecho cuando

- `base` y `python-uv` existen con su manifiesto, y un proyecto generado con ellas en una carpeta
  temporal pasa su propia N3 (test marcado `slow`).
- Las comprobaciones deliberadas automáticas fallan donde deben, con su mensaje, y el árbol queda
  intacto.
- `menairos entorno` sobre `pdromer0/menairos-prueba` termina con `--comprobar` en verde.
- Los pasos manuales de Pedro se cronometran y caben en 15 minutos. Anotado en el anexo.
- Los casos límite de 3.7 tienen test.

---

## 4. H0.3 — Especificar

### 4.1 Qué se construye

- **`/crear-spec`**, en sus tres variantes: lluvia de ideas, MVP y `--siguiente`.
- El subagente **`inventario-mvp`**.
- **`/validar-spec`**, con su revisor configurable (subagente `revisor-spec` de Claude o Codex).
- Las órdenes de la CLI que los apoyan: `menairos spec nuevo`, `menairos spec estado` y las
  comprobaciones nuevas E14 y E15 de `spec validar`.

### 4.2 `/crear-spec`

```
/crear-spec [--mvp RUTA_O_REPO] [--siguiente]
```

**Dónde vive la especificación desde el primer minuto:** en una carpeta de git local
(`~/proyectos/<nombre>`), que `menairos spec nuevo` crea con `git init`, el esqueleto de
documentos de las plantillas y un `menairos.toml` de borrador. Así la especificación está
versionada desde el principio. El repo de GitHub lo crea después `/preparar-entorno`.

**El orden completo de un proyecto nuevo:**

```
/crear-spec  →  /validar-spec (OK de Pedro)  →  /preparar-entorno  →  publicación de los issues
```

La publicación necesita el repo en GitHub: si ya existe, la hace `/validar-spec`; si no,
`/validar-spec` deja la especificación **aprobada** y `/preparar-entorno` la publica al terminar
(3.5, paso 7).

**Las fases.** Cada fase hace preguntas cerradas (opciones para elegir, como mucho unas pocas por
turno), escribe su parte de los documentos al cerrarse y hace un commit:

| Fase | Qué se decide | Dónde se escribe |
| --- | --- | --- |
| 1. Visión y problema | Para qué y para quién | `producto.md` §Visión, §Problema |
| 2. Usuarios y casos de uso | Quién lo usa y qué hace (CU-xx) | `producto.md` §Usuarios, §Casos de uso |
| 3. Alcance y restricciones | Qué entra, qué no, límites, criterios de éxito | `producto.md` §Alcance, §Restricciones, §Criterios de éxito |
| 4. Stack y coste | Dos o tres opciones con sus pros y contras; decide Pedro | `diseno.md` §Stack, §Coste; ADR de tipo `stack`; `menairos.toml` [stack] |
| 5. Arquitectura y datos | Componentes, datos, riesgos | `diseno.md` §Arquitectura, §Componentes, §Datos, §Riesgos |
| 6. Entornos y modo | Dónde corre, visibilidad, modo de trabajo | `diseno.md` §Entornos; `menairos.toml` |
| 7. Hitos | Hoja de ruta con objetivos y demo funcional de cada hito | `hitos.md` |
| 8. Primer hito y tareas | La especificación detallada y las tareas | `hito-1.md`, `hito-1.tareas.yaml` |

- **Si el stack no tiene plantilla** (fase 4), avisa en ese momento de que el hito 0 incluirá
  crearla (punto 11) y lo anota en `abiertas.md`.
- **El primer hito especificado es el 1:** en un proyecto, el hito 0 es la preparación del
  entorno, que hace `/preparar-entorno` sin tareas. La excepción es un stack sin plantilla, donde
  el hito 0 sí tiene tareas (crear la plantilla).
- **Reanudar:** el progreso se guarda en `.menairos/estado-spec.toml`, versionado: fase actual,
  fases cerradas y un resumen de cada decisión. Tras un `/clear` o en otra sesión,
  `menairos spec estado` dice dónde se quedó y la conversación sigue desde los ficheros, no desde
  el historial.
- **Volver atrás:** si Pedro cambia una decisión de una fase cerrada, esa fase se reabre y las
  posteriores que dependen de ella se marcan «a revisar» (por ejemplo, cambiar el stack marca la
  5, la 6, la 7 y la 8). Las dependencias son `2←1; 3←1,2; 4←3; 5←2,4; 6←4,5; 7←3,5; 8←4,5,6,7`,
  con su cierre transitivo. Solo se reabre la nombrada: las marcadas se repasan en orden y se
  vuelven a cerrar.
- **Tokens:** la conversación la lleva Opus (punto 17); las lecturas grandes (un MVP, documentos
  largos) las hace un subagente que devuelve un resumen.

**Modo MVP** (`--mvp RUTA`; solo una carpeta local de git: un repo remoto se clona antes):

0. **Fase 0, antes de nada** (no es una de las ocho fases: no se cierra con `spec fase`). **gitleaks
   sobre toda la historia del MVP** antes de tocar nada (`menairos spec secretos RUTA`): una demo
   hecha deprisa puede tener claves en commits antiguos, y lo que se borró después sigue
   publicado. Después, Pedro decide si se **evoluciona** el repo del MVP (el esqueleto va dentro,
   en un commit encima) o se **empieza uno nuevo** (el MVP solo se lee), y `spec nuevo --mvp` lo
   anota en el estado (`[mvp]`: `origen`, `destino` y `secretos`; el origen sin el nombre de usuario:
   `~/…` bajo la carpeta personal, `.` si el esqueleto va dentro del MVP y `~otro/…` si estaba en la
   carpeta de otro usuario, que no se puede reconstruir; porque el estado se publica). `secretos` es `limpio`,
   `con_hallazgos` o `no_comprobado` (sin hallazgos, pero con un `.gitleaksignore`, un `.gitleaks.toml` o un clon
   superficial que pueden esconder claves, o con `--sin-secretos`). **Para publicar en abierto hace falta
   `limpio`** (4.4 y 4.6); tras limpiar la historia, `menairos spec secretos --anotar` la vuelve a escanear y lo anota.
1. El subagente `inventario-mvp` (Sonnet, **solo lectura**: `Read`, `Grep` y `Glob`) recorre el MVP
   y **devuelve** el texto de `docs/inventario-mvp.md`, que escribe `/crear-spec`: estructura,
   stack detectado, funcionalidades, datos, calidad (tests, CI) y riesgos. Cada **elemento** es un
   punto de lista de primer nivel con su hueco de decisión al final, que Pedro cambia de
   `pendiente` a **`mantener`**, **`cambiar: motivo`** o **`descartar: motivo`**:
   `- **Registrar vasos** — apunta un vaso (`src/vasos.py`). **Decisión:** pendiente`.
2. Las fases 1 a 8 son las mismas, pero cada una empieza por lo que hay en el inventario: la 1,
   por las funcionalidades; la 3 decide las funcionalidades; la 4, el stack detectado; la 5, la
   estructura y los datos; la 6, la calidad y los riesgos.
3. Al terminar, ningún elemento del inventario puede quedar sin decidir (E14, y por eso la fase 8
   no se cierra con alguno).

**`--siguiente`** (especificar el hito N+1):

- Entrada: `hitos.md`, el informe de cierre del hito anterior (decisiones «corregir», desviaciones y
  pendientes) y `abiertas.md`. **Las lecciones del método no entran**: van a Menairos (6.3, paso 7).
- **`menairos spec siguiente`** lo prepara (4.4): exige el hito N cerrado (su informe con una
  `Versión:` `X.Y.Z`), reabre la fase 7 (la 8 queda «a revisar»), anota `hito_actual = N+1` en el
  estado y crea `hito-N+1.md` y su YAML si faltan. Sin estado de `/crear-spec` (un proyecto hecho a
  mano) lo crea con las ocho fases «anteriores al estado» y lo dice. Repetirla no reabre nada y no hace
  commits.
  Si el informe tiene fallos `[!]`, avisa: antes va el mini-hito de corrección N.1, y Pedro decide.
- Solo recorre las fases 7 y 8; antes de la 7, la skill pregunta a Pedro si el informe pide cambiar
  el stack, la arquitectura o los entornos y, solo con su OK, reabre la 4, la 5 o la 6 (las que
  dependen de ella quedan «a revisar» y se repasan en orden). Las marcas de los hitos anteriores
  (`[hito.N]`) no se anulan al reabrir.
- **Decisiones «corregir»:** la fase 8 las enseña una a una y Pedro decide si entran como tarea del
  hito N+1 o se quedan en Backlog. Si entra, el título de la tarea acaba en
  ` (Corrige T-05-D1, #123)` (el issue de Backlog que da Pedro; sin número, solo la decisión). Sin
  campo nuevo en el YAML ni cambio en `spec publicar`: al publicar, `/validar-spec` dice qué issues
  de Backlog quedan cubiertos y da las órdenes que Pedro lanza para cerrarlos con un comentario que
  apunte a la tarea (alternativa automática en `abiertas.md`).
- **Mandan los documentos:** los `resumen` del estado son contexto; si no cuadran con los ficheros,
  prevalecen los ficheros y se le dice a Pedro.

### 4.3 `/validar-spec`

```
/validar-spec [--hito N]
```

1. **Capa 1:** `menairos spec validar`. Si hay errores, los enseña y para; el agente autor puede
   corregirlos con Pedro antes de repetir. E15 no para aquí: son los bloqueantes que quedan por
   tratar en el informe.
2. **Capa 2, según `revisores.spec` de `menairos.toml`.** `menairos spec revision preparar` escribe
   el *encargo* (hito, ronda, raíz, documentos y primer id), que es lo único que recibe el revisor
   además de sus instrucciones (las mismas para los dos):
   - `claude`: el subagente `revisor-spec` (Opus, solo `Read`, `Grep` y `Glob`, contexto limpio);
     su respuesta se guarda con `menairos spec revision guardar`;
   - `codex`: `menairos spec revision codex`, que comprueba la sesión (`codex login status`) y lanza
     `codex exec --sandbox read-only --ephemeral --ignore-user-config -c approval_policy="never"
     --cd RAÍZ --output-last-message SALIDA -`, con el prompt en un fichero por la entrada estándar y
     la salida a otro, los dos fuera del proyecto (opciones verificadas en T-18; la prueba real con
     Codex sigue pendiente, `abiertas.md`). Si Codex no está disponible (no está, sin sesión, sin
     cuota, falla, tarda más de 20 minutos o no escribe nada), lo dice y ofrece usar Claude.
3. **El revisor recibe solo los documentos** (`producto.md`, `diseno.md`, `hitos.md`, el hito y
   sus tareas, `abiertas.md`), nunca la conversación de `/crear-spec`, y revisa lo del punto 10:
   coherencia entre documentos, ambigüedad, criterios comprobables, cobertura de los casos de uso,
   tamaño de las tareas, etiqueta `critica` y predicción de paradas.
4. **Informe con formato fijo**, en `docs/specs/revision-hito-N.md`, que escribe la CLI:
   - una cabecera con la fecha y la ronda;
   - secciones **Bloqueantes**, **Mejoras**, **Preguntas para Pedro** y **Predicción de paradas**,
     cada una con sus hallazgos o la línea `Ninguno.`, y nada más: ni texto suelto ni comentarios
     HTML, y antes de la primera sección solo el título y la cabecera;
   - cada hallazgo con id (`R-01`), el documento (uno de los que recibe el revisor) y la sección a
     los que se refiere, el problema, el cambio que propone y un estado (`abierto`, `resuelto`,
     `descartado: motivo`):

     ```
     - **R-01** · `docs/specs/hito-1.md` § Sección — el problema.
       **Cambio:** lo que propone. **Estado:** abierto
     ```

   El revisor solo escribe `abierto`; el autor cambia el estado después.
5. **El autor aplica** los cambios que Pedro acepte; las preguntas se le hacen a Pedro; las
   **paradas predichas** se convierten en preguntas adelantadas (punto 15) y sus respuestas
   quedan como decisiones de Pedro en el hito (`hito-N.md`, §«Decisiones de Pedro»), enlazada en
   la `especificacion` de las tareas a las que afectan: quien implementa solo lee lo enlazado.
6. **Segunda ronda** si la primera dejó algún bloqueante que no se descartó, cuando no queda
   ninguno `abierto`. El revisor recibe además el informe de la primera y devuelve solo lo nuevo o
   sin resolver, que se añade sin tocar lo anterior. No hay tercera: si después de la segunda sigue
   habiendo bloqueantes, se vuelve a `/crear-spec` (punto 10), y el ciclo siguiente empieza cuando
   Pedro borra el informe.
7. **Aprobación y publicación:** con el OK de Pedro, `menairos spec aprobar` lo anota en el estado.
   Después `menairos spec publicar --seco`, que Pedro ve, y con otro OK la publicación de verdad.
   Si el repo aún no existe (`sin-repo`), la especificación queda aprobada y la publica
   `/preparar-entorno`. Tras publicar, si el título de una tarea acaba en `Corrige T-05-D1, #M`
   (`--siguiente`, 4.2), la skill dice qué issues de Backlog quedan cubiertos y da las órdenes
   (`gh api`, un comentario y el cierre) que lanza Pedro: ella no las ejecuta.

### 4.4 Lo que aporta la CLI

| Orden | Qué hace |
| --- | --- |
| `menairos spec nuevo NOMBRE [--repo DUENO/REPO] [--en CARPETA]` | Crea la carpeta (`./NOMBRE`), `git init`, el esqueleto de documentos (también el hito 1 y `docs/decisiones/README.md`, que `spec validar` necesita), el borrador de `menairos.toml` (con `proyecto.repo = pendiente/NOMBRE` si no se da `--repo`) y de `.menairos/estado-spec.toml`, un `.gitignore` con `.cache/` (#58; `entorno repo` lo sustituye por el de la plantilla, que ya tiene esa línea, #70) y el primer commit |
| `menairos spec nuevo [NOMBRE] --mvp RUTA [--evolucionar] [--sin-secretos]` | El modo MVP: pasa gitleaks por toda la historia de `RUTA` **antes de escribir nada** (sin gitleaks, sale con 2; `--sin-secretos` lo omite y el estado dice «sin comprobar»), y hace lo mismo que `spec nuevo` más `docs/inventario-mvp.md` con la plantilla y la tabla `[mvp]` del estado. `NOMBRE` va a una carpeta nueva y `RUTA` solo se lee. Con `--evolucionar`, el esqueleto (sin el `.gitignore`: el MVP tiene el suyo) va dentro del repo de `RUTA` (`NOMBRE` es opcional: por defecto el de la carpeta) y exige una rama, el árbol limpio y que no exista ninguno de los ficheros: no sobrescribe nada, y si falla una escritura lo deshace |
| `menairos spec secretos [RUTA] [--anotar] [--raiz RUTA] [--json]` | gitleaks sobre todos los commits de todas las ramas del repo (el binario del PATH o el que pre-commit compiló en su caché). Muestra la regla, el fichero, la línea y el commit; **nunca la clave** (`--redact`) ni el autor. El resultado es `limpio`, `con_hallazgos` o `no_comprobado` (sin hallazgos, pero con `.gitleaksignore`, `.gitleaks.toml` o un clon superficial, que avisa). Sale con 0 solo si es `limpio`, 1 con hallazgos o sin comprobar y 2 si no se puede ejecutar (sin git, sin gitleaks o, con `--anotar`, sin `[mvp]`). Con `--anotar` escanea el MVP del estado (`mvp.origen`; `RUTA` solo si es ese, o si el origen no se puede reconstruir) y escribe el resultado en `mvp.secretos` de `.menairos/estado-spec.toml` (`--raiz`): nunca anota el resultado de otro repo, y no hace el commit, lo propone. gitleaks se lanza con `--ignore-gitleaks-allow`, y `GITLEAKS_CONFIG` o `GITLEAKS_CONFIG_TOML` también dejan el resultado sin comprobar; un fallo de git al contar los commits es un error (2), no «sin historia» |
| `menairos spec estado [--json]` | Fase actual, hito que se especifica (`hito_actual`, o `null`: el 1), fases cerradas con su resumen, fases «a revisar» con su causa, lo que decidió la fase 0 (`mvp`, o `null`), y la fecha en que se aprobó y se publicó el último hito especificado (`hito`, `aprobada` y `publicada`; `null` sin marca) |
| `menairos spec revision preparar [--hito N] [--json]` | Pasa la capa 1 (sin contar E15), mira qué ronda toca y escribe el encargo del revisor. No escribe ficheros. Sale con 0, con 1 si ahora no se puede revisar (`capa-1`, `ronda` o `formato`) y 2 si no se puede ejecutar |
| `menairos spec revision guardar --de FICHERO [--hito N]` | Comprueba el formato de lo que devolvió el revisor (también que todo esté `abierto` y que los ids no se repitan ni vuelvan atrás) y escribe o amplía el informe. Anula la aprobación del hito si no está publicado (el informe aprobado ya no es el que hay). Sale con 1 sin escribir si no cumple o no toca otra ronda |
| `menairos spec revision codex [--hito N]` | La ronda que toca con `codex exec` (4.3): prepara, lanza y guarda; si el informe no cumple el formato, lo pide una vez más y, si falla, enseña el segundo. Sale con 0, 1 (ronda, capa 1 o formato) y 2 (Codex no disponible o no se puede ejecutar) |
| `menairos spec aprobar [--hito N]` | Anota `[hito.N] aprobado` en el estado. Exige `spec validar` sin errores, el informe y, si la primera ronda dejó bloqueantes sin descartar, la segunda; los avisos no lo impiden. Repetirla conserva la fecha. Sale con 1 si todavía no se puede y 2 sin estado de `/crear-spec` |
| `menairos spec fase cerrar N --resumen TEXTO` | Cierra la fase actual si lo que escribió cumple el formato: las secciones de la tabla de 4.2 existen y dicen algo (un comentario no cuenta); la 4, además, un ADR `stack` y plantillas de stack que existan; la 6, un `menairos.toml` válido y, en modo MVP con `mvp.secretos` distinto de `limpio`, que `proyecto.visibilidad` no sea `publico` (un estado ilegible tampoco deja cerrarla); la 7, la sección `## Hito M — …` del hito que se especifica en `hitos.md`; la 8, `spec validar` sin errores. Sale con 1 sin cambiar nada si falla |
| `menairos spec fase reabrir N [--motivo TEXTO]` | La fase pasa a pendiente y las posteriores cerradas que dependen de ella, a «a revisar» (A05). Anula la aprobación de los hitos sin publicar, salvo los anteriores al que se especifica (`hito_actual`). No hace commits: los hace `/crear-spec` |
| `menairos spec siguiente [--hito N] [--json]` | Abre la especificación del hito N+1 (4.2, `--siguiente`). N es el mayor hito con `docs/specs/hito-N/informe.md`. Exige su `Versión:` `X.Y.Z`; reabre la fase 7, anota `hito_actual`, crea el estado si falta y `hito-N+1.md` y su YAML si faltan (no sobrescribe), y da `corregir` y `fallos`. Escribe el estado al final y no hace commits. Repetirla no reabre nada: solo vuelve a crear los documentos del hito que falten. Con un estado sin `hito_actual` (el hito 1 ya se especifica), anota `hito_actual = 1` sin reabrir ninguna fase. Sale con 0, con 1 si no se puede todavía (hito sin cerrar o sin informe, `hito_actual` posterior, hito N+1 ya aprobado) y con 2 si no se puede ejecutar |

### 4.5 Comprobaciones nuevas de `spec validar`

| Código | Comprobación |
| --- | --- |
| E14 | Un elemento de `inventario-mvp.md` sin decisión (solo en modo MVP: hay `[mvp]` en el estado o existe el fichero). Elemento = punto de lista de primer nivel de las seis secciones, con su `**Decisión:**` (`mantener`, `cambiar: motivo` o `descartar: motivo`). También es E14: `pendiente` o un valor ajeno, `cambiar` o `descartar` sin motivo, un elemento sin hueco o con dos, una sección que falta o repetida, un inventario sin ningún elemento y, con `[mvp]`, que falte el fichero |
| E15 | `revision-hito-N.md` con bloqueantes en estado `abierto`: no se puede publicar. Un error por cada uno. También es E15 un informe que no se puede leer entero o no cumple el formato de 4.3 (no se sabe si queda alguno). Sin informe, no hay E15. El cierre de la fase 8 de `/crear-spec` no lo cuenta, porque a ella se vuelve cuando quedan bloqueantes |
| A05 | Fases marcadas «a revisar» en `.menairos/estado-spec.toml` (un aviso por fase, con la ruta `fase.N`; un estado ilegible también es un aviso; sin fichero de estado, ninguno) |

### 4.6 Casos límite

- La sesión se corta a mitad de una fase: se retoma desde la última fase cerrada, sin perder las
  anteriores.
- Pedro cambia el stack cuando ya está en la fase 8: se reabre la 4 y quedan «a revisar» la 5, la
  6, la 7 y la 8.
- Un stack sin plantilla: aviso en la fase 4, y `abiertas.md` y el hito 0 lo recogen.
- Un MVP grande: el inventario se hace por carpetas y el subagente devuelve un resumen por carpeta.
- Un MVP sin tests, sin CI o con claves en la historia: lo recoge el inventario como riesgo; las
  claves bloquean hacerlo público hasta limpiarlas (lo imponen `spec fase cerrar 6` y `entorno github`,
  no solo la skill).
- Codex sin sesión o sin cuota: se dice y se ofrece Claude (sale con 2 y no guarda nada).
- El revisor devuelve un informe que no cumple el formato: se le pide una vez que lo rehaga; si
  vuelve a fallar, se informa a Pedro.
- Dos hallazgos contradictorios: van los dos a «Preguntas para Pedro».
- Un hito que, tras la revisión, se queda sin tareas: E02 (el esquema exige al menos una).
- `--siguiente` con el hito N sin cerrar (sin informe o con `Versión: pendiente`): sale con 1 y no
  cambia nada. Repetir `spec siguiente` con el hito ya abierto no reabre ninguna fase; solo vuelve a
  crear `hito-N+1.md` o su YAML si faltan.
- `--siguiente` en un proyecto sin estado de `/crear-spec`: lo crea, con las fases 1 a 6 «anteriores
  al estado», y lo dice (el primer uso real es el H1 de Menairos: su `hitos.md` no tiene aún los
  `###` «Objetivo», «Contenido» y «Demo funcional» que la fase 7 exige).

### 4.7 Hecho cuando

- En el repo de prueba, `/crear-spec` con una idea pequeña recorre las ocho fases y deja los
  documentos con el formato de las plantillas; un `/clear` a mitad se retoma bien (demo, punto 1).
- `/validar-spec` detecta un ciclo de dependencias sembrado a propósito (demo, punto 2) y, con el
  revisor de Claude y con el de Codex, devuelve un informe con el formato de 4.3 (demo, punto 3).
- La publicación funciona en los dos caminos: con el repo ya creado y desde `/preparar-entorno`.
- El modo MVP funciona sobre un MVP de ejemplo pequeño (en los datos de test), con el inventario
  completo y E14 detectando un elemento sin decidir.
- `--siguiente` funciona con un informe de cierre de ejemplo: `spec siguiente` abre el hito N+1,
  recorre solo las fases 7 y 8 y, si Pedro lo acepta, reabre la 4, la 5 o la 6, con test.
- E14, E15 y A05 tienen test, y los casos límite de 4.6 tienen test donde son deterministas.

---

## 5. H0.4 — Implementar

### 5.1 Qué se construye

- **`/implementar`** en los modos manual y didáctico: el ciclo de `tarea.md` del método v2,
  generalizado y apoyado en la CLI.
- **`/sincronizar`**, el paso después de la fusión (el `/sincronizar` del método v2).
- Las órdenes **`menairos contexto`**, **`menairos decisiones validar`** y
  **`menairos sincronizar`**.
- Los subagentes **`revisor-plan`** y **`mutante`**, traídos del método v2.
- Los **hooks** del plugin: `SessionStart`, `Stop`, `PostToolUse` y el anti-bucle.

### 5.2 `/implementar`

```
/implementar N [notas efímeras] [--modo manual|didactico]
```

N es el número del issue. Las notas duraderas van como comentario del issue, como en el método v2.
Es una skill del plugin (`/menairos:implementar`) que solo lanza Pedro. `--modo` cuenta si son las
dos últimas palabras, y las notas nunca entran en una orden.

**Siempre** (T-22):

- **El issue y sus comentarios se leen solo con `menairos contexto`**, nunca con `gh`, las
  herramientas de GitHub (las sesiones en la nube traen algunas), MCP, la web ni `curl`. Es una
  regla del prompt, no un bloqueo técnico.
- **De los PR, solo el propio:** se busca con `head=dueño:rama` (sin el dueño, GitHub ignora el
  filtro) y `state=all`, sin sus textos, y su cuerpo solo sale si el autor y la rama son los
  nuestros. Sus comentarios no se leen: los ajustes los da Pedro en la sesión.
- **Reanudar:** tras `git fetch` y `menairos contexto`, sin rama ni PR empieza en la fase 1; con
  rama y sin PR, pregunta; con el PR abierto, va a la fase 4; con el PR cerrado o fusionado, para y
  pregunta. La pregunta por `en-curso` solo sale si se va a hacer un plan, o junto con la de la rama
  sin PR.
- **Si `contexto` sale con 2**, da su error y para: no es una CLI antigua.

**Fase 1 — en modo plan (solo lectura):**

1. **`menairos contexto N --json`** (5.3) reúne todo lo que la tarea necesita. Si el issue está
   cerrado, es un PR o de otra persona, tiene dependencias abiertas o es `donde: local` y la
   sesión está en la nube, **para y lo dice** (todos los motivos, en 5.3).
2. **El modo efectivo**, de más a menos prioridad: `--modo` del comando, la etiqueta `modo:*` del
   issue, el `modo` de la tarea en el YAML y `modo.defecto` de `menairos.toml` (decisión de Pedro,
   2026-11-29: el hito no tiene un modo propio). Lo resuelve `menairos contexto`, también con
   `--modo` (decisión de Pedro, T-22). Con `automatico`, para y pide `--modo`; si la tarea es
   `quien: codex` o ya lleva `en-curso` (ver «Reanudar»), lo dice y pregunta.
3. **Plan con los 8 apartados** de `tarea.md` (contexto; lo que el plan interpreta; diferencias
   con las notas; valores a mano con su cálculo ejecutado; casos límite; versiones incorrectas;
   comprobaciones; cuándo parar). Encabezado: rama, modo y su origen, si es crítica, el esfuerzo de
   `/code-review` (alto en las críticas, medio en el resto), el modelo y el esfuerzo recomendados
   para el plan y la implementación, y la orden que lanza la sesión. Antes del plan, si
   `origin/main` tiene cambios en `menairos.toml` o `docs/specs/` que faltan en la copia, para y
   pide actualizarla.
4. **En modo didáctico**, antes del plan: una sección **Conceptos** que explica lo nuevo de la
   tarea; el plan añade **«Qué vas a aprender»**; y Pedro pregunta hasta entenderlo antes de
   aprobar.
5. **Si la tarea es crítica**, el subagente `revisor-plan` revisa el plan con contexto limpio y su
   informe va al principio (como en el método v2). Usa la misma orden
   de `contexto` que la sesión, con su `--modo`. Corre en segundo plano: se espera su informe. Si
   su módulo no está `activo` o en `piloto`, no se lanza y el encabezado lo dice.
6. Pedro aprueba el plan, y justo después la hora se guarda en `.cache/menairos/plan-N`. Al
   reanudar con un plan ya aprobado no se crea, y con otro plan se conserva la primera hora.

**Fase 2 — implementación:**

1. La rama del issue (nunca la `claude/*` que propone la nube), desde `origin/main` y sin seguirla,
   y la etiqueta `en-curso`, por REST.
2. Un commit por paso lógico con la orden `n1` del contrato; la `n2`, en el hook `Stop`.
3. El **fichero de decisiones** de la tarea, `docs/specs/hito-N/decisiones/T-xx.yaml`, que se
   valida con `menairos decisiones validar T-xx` (5.4). Un issue sin marca no tiene fichero de
   decisiones ni anexo: las decisiones van en el PR, y es crítico si lleva la etiqueta `critica`
   (decisión de Pedro, T-22).

**Fase 3 — antes del push**: `/code-review` con el esfuerzo del plan, siempre escrito; clasificación
de todos los hallazgos antes de tocar nada; correcciones con N1; entrada del anexo; **una sola N3**
(orden `n3` del contrato), con todo en commits, que así comprueba justo lo que se sube (decisión de
Pedro, T-22); push; y
PR por REST, con la plantilla y `Closes #N`. Las Métricas llevan tres líneas fijas: `- Plan
aprobado:` y `- PR abierto:`, con su hora en UTC, y `- N3:`, con su duración.

**Fase 4 — ajustes de la revisión:** las mismas reglas que antes del push, con la sección
«Ajustes de la revisión» del PR y el anexo al día.

### 5.3 `menairos contexto`

```
menairos contexto N [--modo manual|didactico] [--json] [--raiz RUTA]
```

Reúne en una sola salida lo que necesita la sesión, para que el modelo no lo reconstruya con diez
llamadas:

| Campo | Qué es |
| --- | --- |
| `issue` | Número, URL, título, estado, etiquetas, cuerpo; error si es un PR o lo abrió otra persona |
| `tarea` | La entrada del YAML (por la marca oculta) con sus valores por defecto, y su hito |
| `dependencias` | Las «blocked by» nativas, también de otros repos: repo, número, estado y URL, sin el título, que puede ser de cualquiera. Bloquean las que no estén cerradas |
| `comentarios` | **Solo los del dueño de `proyecto.repo` y los de la App** (punto 18), en `validos`; de los demás, solo cuántos son (`ignorados`) |
| `especificacion` | Por cada enlace, su fichero, sus líneas y el texto de la sección, extraída por su ancla |
| `modo` | El modo efectivo y de dónde sale (`comando`, `etiqueta`, `tarea` o `defecto`) |
| `modelo` | La `clave` de `[modelos]` (`normal` o `critica`) y su `motivo` (`critica`, `delicada` o `normal`); el modelo y el esfuerzo de `plan`, `implementacion` y `revisor_plan`; y la `orden` de `claude` que lanza la sesión |
| `revision` | Si la tarea es `critica`, si toca `revisor_plan` y el nivel de `code_review` (`high` o `medium`) |
| `entorno` | Si la sesión es local o en la nube, y si choca con `donde` |
| `desfase` | Qué partes del YAML han cambiado desde que se publicó el issue, y si el cuerpo se editó a mano |

Además, la salida lleva `ok`, `repo`, `errores` y `avisos` (con `codigo` y `mensaje`). Sale con `0`
(aunque haya avisos), `1` si hay que parar y `2` en un error de uso: `menairos.toml` o el YAML del
hito faltan o no cumplen su esquema, el YAML dice ser de otro hito, o la tarea está repetida. Solo
hace peticiones `GET`. Sin
`--json` da un resumen sin los textos.

Decisiones de Pedro (T-19, 2026-11-29):

- **El filtro** es el mismo para los comentarios y para el autor del issue (ADR 0014):
  - acepta al dueño con `type: User` y a `menairos-agente[bot]` con `type: Bot`. El login se
    compara entero, sin distinguir mayúsculas, y tiene que ser ASCII;
  - de un issue ajeno no salen ni el título ni el cuerpo;
  - si el dueño es una organización, ningún issue de una persona pasa el filtro;
  - GitHub da el autor, no quién editó después el texto: no se ve si lo cambió alguien con permiso
    en el repo.
- **Cuando para**, da todos los motivos juntos, pero `issue.cuerpo`, `comentarios` y
  `especificacion` van a `null` («no se pasa»): Claude Code recorta la salida larga de una orden
  que falla. Con un PR o un issue ajeno no lee nada más.
- **Las secciones** caben si suman hasta 20 000 caracteres: entra, en orden, cada una que quepa en
  lo que queda. La que no cabe lleva `texto: null` y sus `rangos` de líneas para leerla por partes
  (la lección del método v2), cortados por encabezados.
- **Nube** es `CLAUDE_CODE_REMOTE=true`; cualquier otro valor, o ninguno, es local.
- **`desfase`** compara la huella de la marca (2.4) con la del YAML de esta copia. Marcar una
  casilla no es editar el cuerpo. Cambiar a mano el título o las etiquetas tampoco avisa. No ve lo
  que no está en la huella (`complejidad` y el texto de la especificación): con una copia atrasada
  no avisa, y lo comprueba `/implementar` (5.2).

Decisiones de Pedro (T-22, 2026-11-29):

- **`modelo`:** con marca manda el YAML; sin ella, la etiqueta `critica`. Sale también al parar,
  salvo que no se sepa qué tarea es (un PR, `issue-ajeno`, `marca-repetida` o `tarea-borrada`):
  entonces `modelo` y `revision` van a `null`.
- **`orden`** usa el modelo y el esfuerzo del plan, empieza en modo plan, incluye el `--modo` pedido
  y abre Remote Control con el nombre del repo y la tarea: `claude --remote-control "menairos T-13"
  --model sonnet --effort high --permission-mode plan "/menairos:implementar 21"`. Sin marca, el
  nombre lleva el número del issue (`menairos #21`). Es para el terminal. Con el modo efectivo
  `automatico` va a `null`, porque `/implementar` solo pararía (decisión del agente, T-22).

| Errores (para, código `1`) | Cuándo |
| --- | --- |
| `issue-cerrado`, `pr`, `issue-ajeno` | El issue está cerrado, es un PR o no lo abrió el dueño ni la App |
| `dependencias-abiertas` | Alguna «blocked by» no está cerrada |
| `donde-local` | La tarea es `donde: local` y la sesión está en la nube |
| `modo-ambiguo` | El issue tiene dos `modo:*` distintos y no se pidió `--modo` |
| `marca-repetida`, `tarea-borrada` | Hay más de una marca en el cuerpo, o la tarea de la marca no está en el YAML |
| `enlace-roto` | Una sección enlazada no se puede leer |
| `github` | Falla una llamada a GitHub |

| Avisos | Cuándo |
| --- | --- |
| `sin-marca` | El issue no es de una tarea publicada: solo se usa su cuerpo |
| `marca-ilegible` | La marca no se puede leer: cuenta como cambiada entera |
| `desfase`, `cuerpo-editado` | El YAML cambió después de publicar, o el cuerpo se editó a mano |
| `dependencias-sin-publicar` | El YAML pide una dependencia sin su relación «blocked by» en GitHub: no se sabe si sigue abierta |
| `modo-desconocido` | Un `modo:*` que no es de ningún modo: se ignora |
| `especificacion-grande` | Alguna sección va sin texto, solo con sus rangos |

### 5.4 El fichero de decisiones en los modos manual y didáctico

- **Lo que el plan interpreta** y Pedro aprueba al aprobar el plan se registra con
  `decidido_por: pedro` **[propuesta]**: quien lo decidió de verdad fue Pedro, aunque lo propusiera
  el agente.
- **Lo que el agente decide durante la implementación** y no estaba en el plan se registra con
  `decidido_por: agente`.
- Con esto, el registro ya funciona en el H0 y el H1 solo añade el modo automático encima.
- **`menairos decisiones validar [T-xx …] [--hito N] [--json] [--raiz RUTA]`** comprueba los
  ficheros de `docs/specs/hito-N/decisiones/` (los de las tareas pedidas, o todos): el esquema y
  la lectura (D01), las coherencias de 2.2 (D02), que el fichero se llame como su `tarea` (D03) y
  que esa tarea esté en `hito-N.tareas.yaml` (D04). Resume las decisiones por `decidido_por` y
  lista las marcadas, por fichero y en total. Sale con 0 sin errores, 1 con errores y 2 si no se
  puede ejecutar.

### 5.5 Hooks

Todos se implementan como **`menairos hook <nombre>`, en Python** **[propuesta]**, no en bash con
`jq` (en el método v2, sin `jq` los hooks fallaban; así no hay esa dependencia y tienen tests).

| Hook | Qué hace |
| --- | --- |
| `SessionStart` | Mete en el contexto la rama, la última etiqueta, el hito en curso, la tarea `en-curso` y `git status -sb`. Solo git local |
| `Stop` | Ejecuta la orden `n2` (la rápida con sello); no hace nada en modo plan; avisa de que empieza, para que la espera no parezca un cuelgue |
| `PostToolUse` (Edit, Write) | Formatea el fichero editado con el `formato_fichero` de la plantilla dueña de su extensión (`[propiedad]` del manifiesto, 3.3; `Contract.format_command`); si ninguna lo es, no hace nada |
| Anti-bucle (`PostToolUse`, `PostToolUseFailure` y `PreToolUse` de Bash) | `PostToolUse` (éxito) y `PostToolUseFailure` (fallo) anotan cada comando con su código de salida y una huella del árbol de trabajo; `PreToolUse` bloquea un comando si ya falló **3 veces seguidas sin que cambiara ningún fichero** entre medias (punto 17) |

- **El anti-bucle también está activo en manual** **[propuesta]**: es barato y protege igual. En
  manual, su mensaje le dice al agente que pare y pregunte a Pedro; en automático (H1), que escale.
- La huella del árbol se calcula con `git status --porcelain`, `git diff HEAD` y el contenido de los
  ficheros nuevos (que `git diff` no enseña), sin `.cache/menairos/`, y las anotaciones se guardan
  ahí. **`PostToolUse` solo se ejecuta si el comando salió bien**: un Bash que falla llega a
  `PostToolUseFailure`, con el código en `error` («Exit code N») (verificado en T-20).
- **Sin la CLI instalada, ningún hook bloquea nada** (decisión de Pedro, T-20): el plugin los lanza
  con `plugin/hooks/run.sh`, que sale con 0 si no encuentra `menairos`, y `session-start` avisa una
  vez con la orden de instalación.

### 5.6 `/sincronizar`

```
/sincronizar [PR]
```

Separado de `/implementar` **[propuesta]**, como en el método v2 (se lanza tras la fusión y después de
`/clear`), apoyado en `menairos sincronizar`: comprueba por REST que el PR está fusionado (`merged`
es `true`; nunca da un PR por fusionado sin esa comprobación); actualiza `main` con
`git pull --ff-only`; borra la rama local solo si todos sus commits entraron; quita la etiqueta
`en-curso`; `uv sync` (o la orden equivalente del stack) si cambiaron las dependencias; y enseña la
siguiente tarea desbloqueada del hito.

```
menairos sincronizar [PR] [--seco] [--json] [--raiz RUTA]
```

Lo que concreta T-23 (decisiones en `hito-0/decisiones/T-23.yaml`):

- **El PR:** el que se da o, sin él, el de la rama actual (`head=dueño:rama`, el de número mayor).
  Siempre se lee suelto (`GET pulls/N`): el listado no trae `merged`. Cuenta si es de confianza, su
  base es `main` y su rama es de este repo; si no, para sin tocar nada.
- **Los pasos, en este orden** (si uno falla, no se hacen los siguientes, y repetirla es seguro):
  `pr`, `arbol` (limpio), `main` (`git switch main` si hace falta y ninguna otra copia lo tiene;
  `git pull --ff-only origin main`), `rama`, `dependencias` y `etiqueta`. `dependencias` va antes
  que `etiqueta` (no se puede volver a ver en otra ejecución). Nunca push, merge, rebase ni reset.
- **La rama:** «todos sus commits entraron» es que su último commit sea ascendiente de la cabeza
  del PR, no de `main`: la fusión es un squash. Se borra con `git branch -D` tras esa comprobación;
  si no, se queda con un aviso. La rama remota no se toca.
- **`en-curso`:** del issue de la única línea `Closes #N` del PR, con el único `DELETE` que el
  envoltorio permite para ello (2.4); antes se lee el issue y solo se envía si la lleva.
- **`uv sync`:** si `main` cambió `pyproject.toml` o `uv.lock` y el stack incluye `python-uv`.
- **La siguiente tarea:** las del hito con su issue abierto y todas sus `depende_de` cerradas,
  contando como cerrado el issue del PR (GitHub lo cierra unos segundos después).
- **`--seco`** no escribe en git ni en GitHub. Sale con 0 si ningún paso falló (una rama que se
  queda es un aviso), 1 si hay que parar y 2 si no se puede ejecutar.

### 5.7 Subagentes

- **`revisor-plan`** (Opus, solo lectura): el del método v2. Lee el issue, las notas y la
  especificación, recalcula los valores a mano con código independiente y devuelve «Lo que el plan
  interpreta», «Diferencias con las notas» y «Valores que no cuadran». Activo por defecto. Usa el
  modelo y el esfuerzo de `modelos.revisor_plan`, y lee el issue solo con `menairos contexto`. **No
  está aislado:** necesita Bash para recalcular, y el agente de un plugin no puede fijar sus
  permisos. Lo limitan no tener Edit ni Write, heredar el modo plan y su prompt (T-22).
- **`mutante`** (Sonnet, en un worktree aislado): aplica una versión incorrecta, ejecuta los tests
  predichos, la deshace y devuelve «predicción frente a observado». Módulo **inactivo por
  defecto**, con el disparador del método v2 (más de 2 versiones incorrectas por tarea, o el árbol se
  ensucia).

### 5.8 Codex como implementador

Cuando una tarea es `quien: codex` (solo en modo manual), Codex no tiene el plugin: sigue el ciclo
desde `AGENTS.md`, que lo describe sin depender de Claude Code, y puede usar las mismas órdenes de
la CLI (`menairos contexto`, `decisiones validar`, `n1`–`n3`). Pide permiso para el push, como en
el método v2. El ciclo está en el `AGENTS.md` de este repo y en el de la plantilla `base`, con un
test que los compara. `/implementar` sigue el mismo, y aprobar su plan incluye el permiso para el
push (T-22).

### 5.9 Casos límite

- El issue está cerrado, es un PR o tiene dependencias abiertas: para y lo dice.
- Un issue creado a mano, sin la marca oculta: funciona solo con el cuerpo del issue, con un aviso.
- El YAML cambió después de publicar: `desfase` lo avisa.
- La rama ya existe y va por detrás de `main`: lo dice antes de seguir.
- `donde: local` en una sesión en la nube: para y lo dice.
- Falta la CLI o es antigua: para y da la orden para instalarla.
- La N3 pasa a segundo plano por tiempo: espera su código de salida, sin lanzar otra.
- La N3 falla dos veces: para y lo dice (como en el método v2).
- Comentarios de otros usuarios en el issue: no llegan al modelo; se dice cuántos se ignoraron.
- La sesión no está en modo plan al empezar: lo pide antes de presentar el plan.
- El anti-bucle: un comando que falla 3 veces **con** ediciones entre medias no se bloquea; sin
  ediciones, sí.

### 5.10 Hecho cuando

- Una tarea en modo manual **en una sesión en la nube** de punta a punta: plan de 8 apartados, PR
  con anexo y fichero de decisiones (demo, punto 5). Se hace con T-24.
- Otra tarea **en local y en modo didáctico**, con los conceptos explicados antes (demo, punto 6).
  Se hace con T-13. El issue de T-22 sigue abierto hasta cumplir todos sus criterios, y T-23 va
  después de cerrarlo (decisiones de Pedro, T-22).
- **Las tareas que quedan del H0 (H0.5) se hacen con `/implementar`.**
- `menairos contexto` tiene test del filtro de comentarios, de las dependencias abiertas, del
  `desfase` y del choque con `donde`.
- El anti-bucle tiene test con secuencias falsas: bloquea sin cambios en el árbol y no bloquea con
  cambios.
- `menairos sincronizar` tiene test con el doble de GitHub, incluido el PR que no está fusionado.

---

## 6. H0.5 — Cierre y prueba

### 6.1 Qué se construye

- **`/cerrar-hito` básico**, con `menairos informe` y `menairos cierre --aprobar`, sin las partes
  del modo automático (consumo, guardarraíles, ajuste de autonomía, resumen de aprendizaje), que
  llegan en el H1.
- **La prueba de punta a punta** en `pdromer0/menairos-demo`: la demo funcional del hito.
- **Las verificaciones pendientes** que alimentan el diseño del H1.
- **El cierre del propio H0** con el propio Menairos y la versión `v3.0.0`.

### 6.2 El informe del hito

```
menairos informe N [--json] [--raiz RUTA]
```

Genera `docs/specs/hito-N/informe.md`, que va en el PR `chore: cierre del hito N` (rama
`chore/hN-cierre`). Antes de las secciones lleva `Versión: pendiente` (P1 de T-25). En el H0 tiene
seis secciones:

| Sección | De dónde sale |
| --- | --- |
| **Decisiones marcadas** | Los ficheros de decisiones del hito; solo las marcadas (difíciles de revertir o de impacto alto). Cada una con una línea `Veredicto: pendiente` que Pedro cambia |
| **Validación funcional** | La sección del mismo nombre de `hito-N.md`, como lista de casillas |
| **Métricas** | Por REST: tareas, PR, tiempo de cada PR (de abierto a fusionado), hora de aprobación del plan y duración de la N3 (de las líneas `- Plan aprobado:` y `- N3:` de las Métricas del PR, 5.2) y rondas de revisión |
| **Desviaciones y pendientes** | Las secciones «Pendiente» y las desviaciones de las entradas del anexo |
| **Disparadores del método** | La comprobación de los disparadores de los módulos (lo que hacía `disparadores.sh` del método v2), pasada a la CLI |
| **Lecciones del método** | Sale con «Ninguna.»; Pedro la cambia por una lista, con un elemento por lección sobre Menairos (P5 de T-25) |

**Cómo marca Pedro** **[propuesta]**: directamente en el informe, que es lo que está leyendo.

- En las decisiones, cambia `Veredicto: pendiente` por `aceptada`, `corregir` o `elevar-a-adr`.
- En la validación funcional, marca `[x]` lo que funciona o escribe `[!] fallo: …` con lo que ha
  visto (detrás del texto, debajo con sangría o en su lugar). Una ✅ que no pasa también se puede
  cambiar a `[!]`; sin marcar, o en `[x]` con su «No pasa: …» debajo, para el cierre (P6 de T-25).
  Una 👁 que funciona con un matiz va en `[x]` con `nota: …` detrás de su texto, en la misma línea o
  debajo con sangría (#63): se queda en el informe y el cierre no hace nada más con ella. En una ✅,
  sin el texto delante o vacía, es un error con su línea.
- No escribe notas junto a un veredicto: no llegarían al issue, así que son un error con su línea.
- Cambia `Versión: pendiente` por `X.Y.Z` (vale con `v` delante; sin prerelease). Esa será la etiqueta
  `vX.Y.Z`. La orden no cambia la versión del paquete: si hay que subirla, va en el mismo PR.
- Escribe las lecciones sobre el método, o deja «Ninguna.».
- `--aprobar` vuelca después los veredictos a los ficheros de decisiones (campo `revision`), de
  forma que los YAML siguen siendo la fuente.

**Las comprobaciones ✅ llevan su orden** **[propuesta]**: en la validación funcional de
`hito-N.md`, cada comprobación ✅ termina con la orden que la comprueba
(`- ✅ La capa 1 detecta un ciclo — \`menairos spec validar --raiz tests/data/ciclo\``). El agente
las ejecuta antes de abrir el PR de cierre y deja marcadas las que pasan. E10 lo comprueba: una ✅
sin orden es un error. Las 👁 son solo de Pedro.

**Cómo lo hace la orden** (T-24; registro: `hito-0/decisiones/T-24.yaml`):

- **Formato fijo**, que lee `cierre --aprobar` (T-25): cada decisión marcada es un `### T-05-D1`
  seguido de una línea `Veredicto: …` (el `revision` del YAML, o `pendiente`); cada comprobación es
  un `- [ ]`, y Pedro lo cambia a `[x]` (en una 👁, con `nota: …` si hay un matiz) o a `[!]` con
  `fallo: …`. Lo que escribe otra persona (decisiones, anexo) va citado con `>`, y nada libre de
  GitHub llega al informe.
- **Las ✅ se ejecutan** sin shell (la orden se trocea con `shlex`), en la raíz del proyecto y con
  600 s de tope. Si sale con 0 queda `[x]`; si no, `[ ]` con una línea «No pasa: …». Se ejecutan al
  final, después de GitHub, y de su salida solo se guarda el código.
- **Salida:** 0 si el informe se escribió y todas las ✅ pasan; 1 si no se pudo escribir (errores
  `D01`–`D04`, `E10`, `I01` o `I02`) o alguna ✅ falla, y en ese caso se escribe igual; 2 si no se
  puede ejecutar.
- **Métricas:** por `GET`, los PR de la rama de cada tarea (`head=dueño:rama`), con autor de
  confianza y rama de este repo. El tiempo es `H:MM:SS` de abierto a fusionado; las rondas son las
  reviews `CHANGES_REQUESTED` y «Ajustes» es si el cuerpo tiene «Ajustes de la revisión».
- **Desviaciones:** los bloques «Pendiente», «Diferencias con…» y «Desviaci…» del anexo.
- **Disparadores:** el estado de cada módulo y el disparador escrito (hoy solo el de `mutante`);
  su evaluación es a mano.
- **Un informe con marcas de Pedro** que el nuevo no llevaría (también la versión, las lecciones y
  una nota junto a un veredicto) no se sobrescribe (`I01`): se borra para regenerarlo.

### 6.3 `menairos cierre N --aprobar`

El cierre en un solo comando (punto 16), en su versión del H0:

1. Comprueba que el informe está completo: ningún `Veredicto: pendiente` y ninguna casilla 👁 sin
   marcar. Si falta algo, para y dice qué.
2. Vuelca los veredictos a los ficheros de decisiones.
3. Crea un issue por cada decisión `corregir`, en el milestone del hito siguiente (o en
   «Backlog» si aún no existe). Con la marca oculta, como en `spec publicar`: repetir la orden no
   los duplica.
4. Si hay fallos funcionales (`[!]`), crea el milestone del **mini-hito de corrección** (N.1) con
   un issue por fallo. En el H0 se trabaja en modo manual; en el H1 arrancará solo.
5. Escribe un ADR por cada decisión `elevar-a-adr`, con «Decidido por: agente, validado por
   Pedro».
6. Fusiona el PR de cierre, crea la etiqueta `vX.Y.Z` y publica la Release.
7. Abre en el repo de Menairos los issues de lecciones sobre el método (para Menairos mismo, en su
   propio repo).
8. Termina diciendo qué sigue: el mini-hito de corrección o `/crear-spec --siguiente`.

**Protección** (propuesta aceptada por Pedro, T-25): como este comando fusiona, el
`.claude/settings.json` de las plantillas, y el de este repo, lo dejan con una regla `ask`,
`Bash(*menairos cierre *--aprobar*)`. El `*` del principio hace falta porque `python-uv` permite
`Bash(uv run *)`: sin él, `uv run menairos cierre 0 --aprobar` se lanzaría sin preguntar.

- **`ask` gana a `allow`:** «Rules are evaluated in order: deny, then ask, then allow»
  (<https://code.claude.com/docs/en/permissions>, «Manage permissions»). Ningún modo la aprueba sola,
  tampoco `bypassPermissions`, y `dontAsk` la deniega
  (<https://code.claude.com/docs/en/permission-modes>).
- **Las demás fusiones siguen prohibidas:** `gh pr merge`, `gh api` con `pulls/N/merge` y
  `merge-async`, y `gh api` con `repos/…/merges`. Además, el cliente de GitHub de la CLI rechaza toda
  fusión menos la de este comando: por squash y con el commit del PR.
- **No es una frontera de seguridad** (misma página, «What a Bash rule doesn't match»): no cubre, por
  ejemplo, un `python -c` que llame a la CLI, `gh -R … pr merge` ni GraphQL. Un *mod* o un hook
  `PermissionRequest` podrían contestar por Pedro; Menairos no instala ninguno.

**Etiqueta y Release:** si el token de la sesión no puede crearlas (con el método v2, la nube daba 403),
el comando lo dice y deja las órdenes exactas para lanzarlas en local. Sin la etiqueta no se intenta
la Release, porque GitHub crearía la etiqueta en `main`. Un límite de uso también es un 403, pero es
un error normal.

**Cómo lo hace la orden** (T-25; registro: `hito-0/decisiones/T-25.yaml`):

```
menairos cierre N (--aprobar | --seco) [--json] [--raiz RUTA]
```

- **`--seco`** (gana a `--aprobar`) no escribe nada. Enseña el método, la ruta y el cuerpo de cada
  escritura en GitHub, el diff de los ficheros y las órdenes de git.
- **Todo sale de un commit, no del disco:** la cabeza del PR de cierre (rama `chore/hN-cierre`) o, si
  ya está fusionado, `origin/main`. Si el informe del disco no es el de ese commit, para.
- **Antes de escribir comprueba:** el PR (propio, hacia `main`, ni borrador ni por detrás), la rama,
  el árbol y las URL de `origin`; los checks; el informe entero, comparado con los YAML y con
  `hito-N.md`; y la etiqueta. Con el PR abierto, `HEAD` es la cabeza del PR o **un solo commit con
  exactamente los ficheros calculados** (un intento cortado): nada que Pedro no haya visto en el PR
  se sube ni se fusiona.
- **Entre los pasos 5 y 6** hace el commit de los YAML, los ADR y su índice, lo sube al PR y espera
  hasta 20 minutos a los checks. Pedro es una excepción del ruleset, así que la orden no se fía de él:
  exige `ci` en `success` **en ese commit** (los demás checks exigidos admiten `skipped` y `neutral`)
  y la rama al día. Agotar la espera (`ci-en-marcha`) no es un fallo: se repite la orden.
- **También para un check que el ruleset no exige** (P14): mira **todos** los *check runs* y *commit
  statuses* de la cabeza del PR, antes de escribir y otra vez en el commit que fusiona. Si alguno
  acabó en `failure`, `cancelled`, `timed_out` o `action_required`, para; `skipped` y `neutral`
  valen, y los que siguen en marcha se esperan dentro de los mismos 20 minutos. También para con
  cualquier otro final (`stale`, o `error` en un *status*), y una lista incompleta no cuenta como
  verde. **Límite:** si un check no exigido aún no ha aparecido en GitHub cuando los demás ya están
  en verde, no se espera. Si hay varios con el mismo nombre, uno en rojo para el cierre aunque otro
  más nuevo esté en verde: se relanza el antiguo o se sube otro commit.
- **La fusión** lleva el `sha` de ese commit y nunca se repite. Después se lee el PR: hace falta
  `merged: true` y que su `merge_commit_sha` sea el `sha` de la respuesta.
  Si la lectura falla, o llega vacía o sin ese commit, se repite (1, 2 y 4 s); un límite de uso para en
  el acto. Si no se aclara, para con `fusion-dudosa` y dice lo que se sabe. `pr.fusionado` es `true`
  cuando lo dice una lectura, aunque la orden pare después; con `fusion-dudosa`, un `false` **no**
  quiere decir que no se fusionara. Un 2xx ilegible o vacío es una escritura de resultado desconocido.
- **Un `GET` que agota el tiempo (30 s) se reintenta como un 5xx** (P17): entre los dos, 3 reintentos
  como mucho, con esperas de 1, 2 y 4 s (hasta 127 s por lectura). Lo hace el cliente, así que vale
  para todas las órdenes. Desde la v3.0.1 (#70), también un error de red pasajero sin respuesta HTTP
  (`TLS handshake timeout`, `i/o timeout` o `connection reset by peer`, `TRANSIENT_ERRORS`), con los
  mismos reintentos. Ninguna escritura se repite, y los demás fallos sin respuesta tampoco.
- **Si la etiqueta ya existe en otro commit,** o la fusión ya tiene otra `vX.Y.Z`, para (P4).
- **Repetir es seguro:** los issues se reconocen por su marca (`<!-- menairos:cierre hito=N … -->`,
  solo de autores de confianza), los ADR por el `Origen` de su cabecera, y la fusión, la etiqueta y la
  Release por su estado en GitHub.
- **Los ADR** llevan el tipo `arquitectura` (P8) y «Decidido por: Pedro» si el YAML dice `pedro`. Su
  fecha es la del commit de la cabeza del PR o, si ya está fusionado, la de la fusión. El texto libre
  de issues y ADR va en un bloque de código. Con el PR fusionado, si otro PR ha ocupado el número de
  un ADR que espera en el disco, para (`adr-en-otro-fichero`) y dice cómo seguir. El título es la
  primera frase; es una aproximación, y alguna abreviatura puede cortarlo.
- **El mini-hito** es el milestone «Hito N.1 — Corrección». Las etiquetas que faltan se crean en el
  proyecto, pero no en el repo de Menairos. No se cierra el milestone del hito ni se mira si quedan
  tareas abiertas.
- **El PR lo abre `/cerrar-hito`** con «Sin issue: cierre del hito N». Solo si una tarea del hito tiene
  esa rama (en el H0, T-28), pide el número de su issue para poner `Closes #M` (P15). Si el repo no
  tiene plantilla de PR, lo dice y usa cuatro secciones fijas, y siempre enseña el cuerpo antes de
  pedir el OK. Antes de cada commit y push suyos pasa las comprobaciones de `AGENTS.md`, aunque solo
  cambie el informe (P16).
- **Salida:** 0 si el hito queda cerrado (con `--seco`, si nada lo impide); 1 si para o queda un paso
  `manual`; 2 si no se puede ejecutar.

### 6.4 La prueba de punta a punta

En `pdromer0/menairos-demo`, un repo nuevo que crea la propia demo con `/preparar-entorno`
(`menairos entorno github`), con una idea pequeña inventada para la prueba, se recorre la demo
funcional del hito (`../hitos.md`) de principio a fin: `/crear-spec` → `/validar-spec` con un ciclo
sembrado → publicación → `/preparar-entorno` → una tarea con `/implementar` en la nube → otra en
local y en modo didáctico → `/cerrar-hito` con `--aprobar`.

Se cronometran tus pasos (especificación, aprobaciones, pasos manuales, revisión del cierre) para
compararlos después con un hito manual del método v2 y con el piloto.

### 6.5 Verificaciones pendientes

Cada una se prueba con lo mínimo, sin construir todavía el modo automático, y su resultado va al
anexo, a `abiertas.md` y a la especificación del H1:

| Verificación | Cómo se prueba |
| --- | --- |
| `/implementar` en una sesión en la nube | Ya cubierta por la demo, punto 5 |
| El plugin en `claude-code-action` | Un workflow mínimo en el repo de prueba que lanza `claude-code-action` con el token OAuth de Max y pide la skill `hola` (`/menairos:hola`) |
| Sesiones largas con el token OAuth de Max | El mismo workflow con una tarea sintética de 20 a 30 minutos; se mira que no corte el token ni el tiempo del job |
| El consumo de cada sesión | Lo que devuelve ese workflow: si trae el uso de tokens, se documenta de dónde se lee |
| Codex como check bloqueante | Un PR de prueba con `@codex review` y un workflow que intenta convertir su revisión en un check; se documenta si es viable |
| Etiqueta y Release con el token de una App | Con la App `menairos-agente` ya creada (6.6) y un workflow que crea una etiqueta y una Release de prueba |
| Destinos de red del job del agente | Se ejecuta el workflow con una herramienta de control de salida en modo solo registro y se anota la lista de destinos que necesita |

### 6.6 Cierre del propio H0

- **La App `menairos-agente` se crea ya en el H0** **[propuesta]**, como paso manual de Pedro,
  porque la necesitan las verificaciones. Se usa de verdad en el H1.
- **El H0 se cierra con `/cerrar-hito 0` sobre el propio repo de Menairos** **[propuesta]**: el
  informe, la revisión de Pedro y `--aprobar`, que publica **`v3.0.0`**.
- Se retira la skill `hola` (`/menairos:hola`).
- **Se vuelve a fijar `version` en `plugin.json`**, quitada en T-22 para que los cambios del plugin
  llegaran durante el desarrollo, y cambia el test que exige que no esté.
- Se añade `/sincronizar` a la lista de comandos de `diseno.md`.
- El documento de seguimiento del Project se marca como archivado: desde aquí, el seguimiento vive en el
  repo.
- **La especificación del H1 se hace con `/crear-spec --siguiente`** sobre el propio repo de
  Menairos, con el informe del H0 como entrada: la primera vez que Menairos se especifica a sí
  mismo.

### 6.7 Casos límite

- El informe tiene un veredicto mal escrito (`aceptado` en lugar de `aceptada`): error con la
  línea.
- Repetir `--aprobar` después de un fallo a mitad: completa lo que faltaba sin duplicar issues,
  ADRs ni etiquetas.
- El PR de cierre ya está fusionado, o la etiqueta ya existe **en el commit de la fusión**: lo dice y
  sigue con el resto. Si la etiqueta está en otro commit, para (T-25, P4). Si a `main` le faltan los
  veredictos o los ADR, los deja en el disco para llevarlos por otro PR.
- La Release da 403: deja la orden para lanzarla en local.
- Un hito sin decisiones marcadas o sin fallos funcionales: las secciones salen vacías y el
  cierre sigue.
- Una ✅ cuya orden falla: queda sin marcar y se avisa a Pedro antes de abrir el PR de cierre.

### 6.8 Hecho cuando

- La prueba de punta a punta pasa las siete comprobaciones de la demo funcional, con tus tiempos
  medidos.
- Las siete verificaciones de 6.5 tienen resultado, anotado en el anexo y en `abiertas.md`.
- `menairos informe` y `menairos cierre --aprobar` tienen test de cada paso y de los casos límite
  de 6.7, con el doble de GitHub.
- El H0 está cerrado con su propio `/cerrar-hito`, y `v3.0.0` está publicada.

## Validación funcional

La demo funcional de `../hitos.md` (hito 0), en `pdromer0/menairos-demo`. Las ✅ las comprueba
el agente con su orden antes del PR de cierre (6.2); las 👁 las juzga Pedro.

- 👁 `/crear-spec` en modo lluvia de ideas con una idea pequeña: la conversación es guiada y los
  documentos salen con el formato de las plantillas.
- ✅ `/validar-spec`: la capa 1 detecta un ciclo de dependencias sembrado a propósito — `uv run pytest tests/demo/test_validar_ciclo.py`
- 👁 `/validar-spec`: el informe del revisor tiene sentido; con el OK, se publican el milestone,
  los issues, las dependencias y las etiquetas.
- ✅ `/preparar-entorno`: `--comprobar` en verde sobre `menairos-demo` — `menairos entorno --comprobar --raiz ../menairos-demo`
- 👁 `/implementar` de una tarea en una sesión en la nube: plan de 8 apartados, PR con anexo y
  fichero de decisiones.
- 👁 `/implementar` de otra tarea en local y en modo didáctico: los conceptos se explican antes.
- ✅ `/cerrar-hito` básico: el informe se genera y `--aprobar` cierra, etiqueta y publica la Release — `uv run pytest tests/demo/test_cierre.py`

## 7. Anexo

*Cada tarea añade aquí su entrada en el mismo PR.*

### T-01 — Repo, protección y pasos manuales

*Hecha el 2026-11-25, en local (WSL2), guiada paso a paso desde el chat. Sin issue ni PR (el repo
aún no existía); esta entrada vive en el Project hasta T-03.*

**Qué se hizo**

- `pdromer0/menairos`, público, creado con `gh repo create --source . --push` desde
  `~/proyectos/menairos`, con un commit inicial (`6d0c765`: `README.md` y `SECURITY.md`) firmado
  con el email privado de GitHub.
- Por la API: fusión solo por *squash*, borrar la rama al fusionar y auto-merge permitido; escaneo
  de secretos y protección de push; alertas de Dependabot sin actualizaciones automáticas; informe
  privado de vulnerabilidades; aprobación de los workflows de PR de forks para cualquier persona
  externa (`all_external_contributors`).
- Ruleset «Proteger main» (id `28079885`) sobre la rama por defecto: sin borrado ni push forzado;
  PR obligatorio (0 aprobaciones, solo *squash*); check `ci` obligatorio con la rama al día;
  excepción solo para el usuario de Pedro (`115772852`) y solo a través de un PR.
- Comprobación final por la API de los cinco criterios de aceptación: todos cumplidos.

**Decisiones del diff**

- Los cinco ajustes de §1.2, confirmados por Pedro: commit inicial antes del ruleset; job `ci`
  sin matriz y T-03 dependiente de T-02; CodeQL en T-02 por la API; excepción por usuario y solo
  por PR; aprobación de los PR de forks por la API.
- 0 aprobaciones en la regla de PR: GitHub no deja aprobar los PR propios; la revisión de Pedro es
  leer el PR y fusionarlo.
- Sin referencias a los proyectos del método v2 en el repo (decisión de Pedro): el `README.md` se
  corrigió enmendando el commit antes del primer push; la versión anterior nunca se subió.
- Licencia aplazada hasta antes de `v3.0.0`; anotada en `abiertas.md`.
- `gh` sin actualizar: nada de T-01 necesitaba una versión más reciente.

**Medidas**

- Versiones: git 2.43.0; gh 2.103.3 (la última publicada era la 2.105.0); token de `gh` con los
  permisos `repo` y `workflow`.
- Tiempo: unos 50 minutos del paso 0 al 6, de los que unos 20 fueron de configurar el editor.

**Diferencias con la documentación**

- `GET /repos/{o}/{r}/automated-security-fixes` con las actualizaciones desactivadas devolvió
  `200` con `{"enabled": false, "paused": false}`, no el `404` documentado: `--comprobar` (T-12)
  debe leer el campo `enabled`.
- El ruleset aceptó como obligatorio un check (`ci`) que nunca se había ejecutado: no hizo falta
  el plan B del ajuste 2.
- El actor `User` funciona en las excepciones de un repo personal: no hizo falta el plan B del
  ajuste 4.
- La aprobación de los PR de forks tiene ruta REST a nivel de repo
  (`/repos/{o}/{r}/actions/permissions/fork-pr-contributor-approval`); la documentación oficial
  consultada solo mostraba la de organización y empresa. Valor por defecto: `first_time_contributors`.
- Al crear la regla de PR, GitHub añade `require_extra_approval_for_unattributed_changes: true`;
  sin efecto con 0 aprobaciones.

**Versiones incorrectas**

- No aplica: T-01 no tiene código.

**Revisión**

- Cada paso lo comprobó el chat contra la salida de la terminal antes del siguiente. Sin PR, no
  hubo revisión de PR.

**Pendiente**

- El push directo a `main` (`GH013`) se comprueba en T-02 (§1.7).
- El check `ci` empieza a existir con el PR de T-02; hasta entonces, ningún PR se puede fusionar
  sin la excepción de Pedro.
- Para T-12: CodeQL y la aprobación de los PR de forks pueden salir de los pasos manuales de
  §3.4; la comprobación de las actualizaciones automáticas lee `enabled`.

### T-02 — Esqueleto del paquete, stack, CI y comprobaciones deliberadas

*Hecha el 2026-11-25, en local (WSL2), con Claude Code (Sonnet, esfuerzo medio, modo plan y
después auto) a partir de encargos del chat. Sin issue. PR #1, fusionado por squash en `42a6b6b`.*

**Qué se hizo**

- Paquete `menairos` `3.0.0.dev0` con layout `src`: CLI con argparse y `--version`, y un test de
  humo.
- Stack: uv; ruff (`E`, `F`, `W`, `I`, `UP`, `B`); pyright en modo estándar sobre `src` y
  `tests`; pytest con pytest-timeout (60 s) y la marca `slow`.
- pre-commit: higiene (fin de fichero, espacios finales, YAML y TOML), gitleaks, ruff format, ruff
  check y pyright, estos tres con `uv run --frozen`.
- `scripts/n1.sh [rutas…]` y `scripts/n3.sh`: dicen qué ejecutan y salen con 0 o 1.
- Workflow `ci`: un solo job `ci`, sin matriz, en `ubuntu-24.04`; permisos de solo lectura; sin
  secretos; acciones fijadas por SHA; uv fijado a 0.13.10; llama a `scripts/n3.sh`.
- Ficheros de trabajo: `AGENTS.md`; `CLAUDE.md`, que importa `AGENTS.md`; `.claude/settings.json`
  con las prohibiciones del método (push forzado, push a `main`, fusionar, `DELETE` por la API,
  `--no-verify`); `menairos.toml`; plantillas de issue (tarea, bug e idea, sin issues en blanco) y
  de PR.
- CodeQL activado por la API con `python` y `actions`; el primer análisis de `main` no dio ningún
  resultado.

**Decisiones del diff**

- Reparto de la estructura de §1.3 por tareas, y scripts `n1`/`n3` hasta la plantilla
  `python-uv` (T-10); la N2 llega con el hook `Stop` (T-20).
- Versión `3.0.0.dev0` en el paquete (PEP 440) frente a `3.0.0-dev` en `menairos.toml`: la misma
  versión escrita como exige cada formato.
- `pyright[nodejs]`: Node llega como dependencia de Python, sin instalarlo en el sistema.
- gitleaks con el hook `gitleaks` (Go): pre-commit descarga Go y lo compila en su caché.
- Entornos de `menairos.toml`: valores por defecto, no una restricción (decisión de Pedro).
- `.claude/settings.json` deja el push sin preguntar; siguen prohibidos el forzado y el push a
  `main` (decisión de Pedro).
- pyright revisa solo `src` y `tests`: ruff ya revisa todos los `.py`, y las plantillas de T-09 y
  T-10 tendrán huecos `{{…}}` que no son Python válido (decisión de Pedro).
- zizmor (analizador de workflows) como comprobación puntual, no como dependencia: sin hallazgos.
- Fusión desde la web: el commit lleva el mensaje por defecto de GitHub (la lista de los seis
  commits, incluidos el test deliberado y su revert); el contenido es idéntico al del PR (mismo
  árbol).

**Medidas**

- Versiones: uv 0.13.10 (actualizado desde 0.13.6), Python 3.14.10, Claude Code 2.1.325, pytest
  9.2.0, pytest-timeout 2.4.0, ruff 0.17.6, pyright 1.1.414, pre-commit 4.7.0, pre-commit-hooks
  v6.0.0, gitleaks v8.30.0, actions/checkout v7.0.1 (`3d3c42e5…`), astral-sh/setup-uv v10.4.0
  (`1db35dd8…`), zizmor 1.33.1. Ninguna dependencia de desarrollo desactualizada
  (`uv tree --outdated`); los SHA, comprobados también con `git ls-remote`.
- CI: entre 11 y 17 s. Primera ejecución de pre-commit: unos 17 minutos, casi todos para compilar
  gitleaks; las siguientes, segundos.
- Tiempo total: de 16:00 a 19:40, con hora y media de espera por una incidencia de GitHub.

**Comprobaciones deliberadas (§1.7)**

| Fallo provocado | Resultado |
| --- | --- |
| Fichero mal formateado | El commit falla: ruff format («files were modified by this hook») |
| Error de tipos | El commit falla: pyright (`reportAssignmentType`), con el fichero en `tests/` |
| Clave falsa (`ghp_` + 36 caracteres aleatorios) | El commit falla: gitleaks (`github-pat`) |
| Test que falla | `ci` en rojo (`1 failed, 3 passed`) y de nuevo en verde tras el revert |
| Push directo a `main` | `GH013`: «Changes must be made through a pull request» y «Required status check "ci" is expected» |

**Diferencias con la documentación e incidencias**

- Incidencia de GitHub (25-11, de 15:55 a 16:52 UTC): errores 502 y de GraphQL al abrir y editar el
  PR, y un primer push a `main` rechazado con «fatal error in commit_refs_rules» en lugar de
  `GH013`. Se repitió tras resolverse.
- `gh pr edit` usa GraphQL: la CLI de Menairos editará los PR por REST (ADR 0016).
- Reintentar en bucle una escritura que no es idempotente (crear un PR) puede duplicarla; aquí se
  creó una sola vez. A tener en cuenta en T-07 y T-08.
- `code-scanning/default-setup` devuelve `languages: []` y `updated_at: null` hasta que termina el
  análisis de configuración.
- Con pre-commit instalado, un commit en una rama sin `.pre-commit-config.yaml` falla; se usó
  `PRE_COMMIT_ALLOW_NO_CONFIG=1` solo para la prueba del push a `main`.

**Versiones incorrectas**

- Las cumplen las comprobaciones deliberadas. Lección: la prueba de tipos con el fichero en la raíz
  no falló, porque pyright solo revisa `src` y `tests`; un hook en verde no dice qué revisó.

**Revisión**

- Revisión propia de Claude Code en el PR. Revisión del chat leyendo la rama en GitHub: los 20
  ficheros del reparto, sin restos de las pruebas, sin datos personales ni nombres de proyectos
  anteriores, scripts ejecutables y árbol fusionado idéntico al del PR.
- El modo auto bloqueó un `git reset --hard` sobre el commit de prueba; se hizo con la autorización
  de Pedro.

**Pendiente**

- Para T-03: el hueco de §0 (issues «desde T-03», pero el publicador llega en T-08).
- Para T-10: los scripts `n1`/`n3` pasan a la plantilla `python-uv`.
- Para T-12: CodeQL por la API, comprobado; puede salir de los pasos manuales de §3.4.

### T-03 — Documentos al repo y los 20 ADRs

*Hecha el 2026-11-25, en local (WSL2), con Claude Code (Sonnet, modo plan y después auto) a partir
de un encargo del chat. Sin issue.*

**Qué se hizo**

- La especificación entra en `docs/`: `producto.md`, `diseno.md`, `hitos.md`, `abiertas.md`,
  `specs/hito-0.md` y `specs/hito-0.tareas.yaml`.
- 20 ADRs (0001–0020) con su índice `docs/decisiones/README.md`: punto → ADR, tipo y
  reversibilidad.
- `docs/proceso/lecciones.md` con las reglas de T-01 y T-02.
- `AGENTS.md` actualizado: el paso del issue remite a §0 hasta T-09 y la sección «Dónde está el
  resto» describe lo que ya hay en `docs/`.
- Los ficheros los preparó el chat a partir del Project y llegaron en un zip; esta sesión los
  comprobó y abrió el PR.

**Decisiones del diff**

Todas de Pedro, 2026-11-25.

- T-01 a T-08 sin issue; los issues del hito se publican en T-08.
- Los ficheros, preparados por el chat.
- Los proyectos del método v2, citados de forma genérica; las referencias al documento de
  seguimiento del Project, sustituidas por `docs/decisiones/` y su índice.
- Formato de los ADRs: metadatos en líneas de lista y «Alternativas consideradas» solo con las que
  constan.
- `lecciones.md` sí y diario no (quitado de §1.3).
- Desde T-04, los cambios de especificación entran en el PR de la tarea y el anexo lo escribe
  Claude Code en el mismo PR.

**Medidas**

- 28 ficheros en `docs/`; 20 ADRs (0001–0020), uno de tipo `stack` (el 0020).
- Duración de esta sesión: unos minutos desde la primera comprobación (20:23, hora local) hasta el
  push; la hora de apertura del PR consta en su cuerpo (Métricas).

**Comprobaciones**

- 28 ficheros en `docs/`.
- Búsqueda sobre todo el repo (sin `.git` ni `.venv`) de los nombres de proyectos anteriores y de
  la ruta del documento de seguimiento: sin resultados.
- Ningún email en `docs/`.
- `hito-0.tareas.yaml` carga con `yaml` y tiene 28 tareas; sus 42 enlaces de `especificacion`
  apuntan a encabezados existentes de `hito-0.md` (ancla calculada como GitHub).
- 20 ADRs, cada uno con su línea `- **Tipo:** …`; solo el 0020 es de tipo `stack`.
- Enlaces relativos y anclas entre los ficheros de `docs/`: ninguno roto.
- `uv run pre-commit run --all-files`: en verde, sin cambios en `docs/`; `scripts/n3.sh` en 0.

**Revisión**

- Revisión propia de Claude Code sobre el diff completo; los hallazgos, sin corregir en `docs/`,
  constan en el PR (restos de referencias al Project y a su documento de seguimiento en §0, §1.1, §1.4 y §6.6
  de `hito-0.md`, y el hueco de §0 que T-02 dejó para T-03, resuelto en `AGENTS.md`).

**Pendiente**

- Archivar en el Project los documentos que ya viven en el repo (lo hace el chat tras fusionar).
- Pedro revisa en el PR, sobre todo, la tabla de tipo y reversibilidad de
  `docs/decisiones/README.md`.

### T-04 — Verificación temprana del plugin (V-plugin) y repo de prueba

*Hecha el 2026-11-26, en local y en la nube, con Claude Code. Sin issue.*

**Qué se hizo**

- Marketplace en `.claude-plugin/marketplace.json` y plugin mínimo en `plugin/` con la skill
  `hola`.
- `tests/test_plugin.py`: comprobaciones del marketplace, del manifiesto del plugin y de la skill.
- Repo de prueba `pdromer0/menairos-prueba`, con su `.claude/settings.json` y la copia de la skill
  en `.claude/skills/hola/`.
- Las pruebas de §1.6, hechas por Pedro con Claude Code 2.1.326:

| Prueba | Entorno | Cómo llega el plugin | Resultado |
| --- | --- | --- | --- |
| A1 | Local | Solo por el `.claude/settings.json` de `menairos-prueba`, tras aceptar la confianza en la carpeta | **Carga**: `/menairos:hola` responde con una ruta de la caché local de plugins. A2 no hizo falta. La copia (`/hola`) responde con `${CLAUDE_PLUGIN_ROOT}` sin sustituir |
| B | Nube | Solo por el `.claude/settings.json` del repo | **No carga**: `/menairos:hola` no existe y `claude plugin list` no muestra `menairos`. Coincide con la documentación |
| C | Nube, entorno dedicado `menairos-prueba` | El script de entorno ejecuta `claude plugin marketplace add "pdromer0/menairos#ci/h0-v-plugin"` y `claude plugin install menairos@menairos`, con `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1` | **Carga**: `/menairos:hola` responde «menairos 3.0.0.dev0 · cargado desde: /root/.claude/plugins/cache/menairos/menairos/3.0.0.dev0». `claude plugin list` muestra `menairos@menairos` 3.0.0.dev0 dos veces, habilitado, con Scope `user` (lo instaló el script) y Scope `project` (el `enabledPlugins` del repo): es un solo plugin |
| D | Nube | La copia de la skill en `.claude/skills/` (plan B) | **Carga**: `/hola` responde con `${CLAUDE_PLUGIN_ROOT}` sin sustituir |

- **Decisión de Pedro (2026-11-26):** opción 1, plugin más script de entorno en la nube; el plan B,
  probado, queda como respaldo; los plugins de la cuenta de claude.ai, como alternativa sin probar.
  Resultado reflejado en `diseno.md` («Entornos» y «Riesgos»), `hitos.md`, el ADR 0002 y `abiertas.md`.

**Decisiones del diff**

- El plugin vive en `plugin/` y no en la raíz: la caché solo copia el plugin, y `claude plugin
  validate` no avisa del `CLAUDE.md` de la raíz.
- Skill `hola` (`/menairos:hola`), cuya respuesta dice desde dónde se cargó.
- `description` añadida al marketplace por el aviso de `validate`.
- Sin `LICENSE` ni icono: son requisitos del catálogo de Anthropic (`--profile directory`) que no
  cambian el veredicto; la licencia queda aplazada (`abiertas.md`).
- La prueba A se hizo en dos pasos (A1 y, solo si hacía falta, A2).
- Entorno dedicado en la nube para la prueba C.
- Decisión de Pedro: opción 1, plan B como respaldo y claude.ai como alternativa sin probar.

**Medidas**

- Claude Code 2.1.326.
- `claude plugin validate` de `.` y de `./plugin`: «Validation passed», sin avisos.
- Ruta de carga en la nube: `/root/.claude/plugins/cache/menairos/menairos/3.0.0.dev0`.

**Diferencias con la documentación**

- `plugins/loading.md` y `plugins/org.md` no coinciden para un marketplace `github` con plugin de
  ruta relativa; en la práctica (A1) carga en local solo con el `settings.json` del proyecto.
- En la nube, con el marketplace registrado por el script, el `enabledPlugins` del repo también
  surte efecto (el plugin aparece con Scope `user` y `project`).
- Los plugins sincronizados desde claude.ai («Synced from claude.ai», por ejemplo
  `cowork-plugin-management@synced`) llegan a las sesiones en la nube. No se probó con Menairos.

**Versiones incorrectas**

Las seis del plan, cada una deshecha sin commit y con el test de `tests/test_plugin.py` que falló:

| Versión incorrecta | Test que falló |
| --- | --- |
| `version` de `plugin.json` distinta de la del paquete | `test_la_version_de_plugin_json_es_la_del_paquete` |
| Versión de la skill distinta de la del paquete | `test_la_version_de_la_skill_es_la_del_paquete` |
| Skill sin la línea de respuesta | `test_la_version_de_la_skill_es_la_del_paquete` |
| `source` mal | `test_el_source_de_la_entrada_existe_y_contiene_el_plugin` |
| Nombre de la entrada distinto del del plugin | `test_la_entrada_del_marketplace_se_llama_como_el_plugin` |
| Marketplace sin `owner` | `test_marketplace_es_json_valido_con_sus_campos_obligatorios` |

**Revisión**

- Revisión propia de Claude Code. El chat leyó la rama y `menairos-prueba` en GitHub; la copia de
  la skill es idéntica byte a byte.

**Pendiente**

- Tras fusionar: quitar el ref de `.claude/settings.json` de `menairos-prueba` y cambiar el script
  del entorno `menairos-prueba` a `"pdromer0/menairos"` sin ref.
- La capa nube de T-12 genera ese script.
- Actions, en T-26.
- La versión del plugin durante el desarrollo, en T-22.
- La línea de instalación del `README`, cuando se documente cómo se instala Menairos.

### T-05 — Esquemas JSON

*Hecha el 2026-11-27, en local (WSL2), con Claude Code (Opus 5.5, modo plan y después auto) a partir
de un encargo del chat. Sin issue. El plan pasó dos rondas: la primera, con las dudas P1–P5; la
segunda, con las respuestas de Pedro y sus ajustes A1–A4, revisados en el chat.*

**Qué se hizo**

- Los tres esquemas en `src/menairos/esquemas/` (`menairos`, `tareas` y `decisiones`, JSON Schema
  2020-12), dentro del paquete y leídos con `importlib.resources`. Todos llevan `$schema`, `$id`,
  `additionalProperties: false` en cada objeto, un `default` en cada clave opcional (salvo las
  cuatro sin valor natural) y una `description` en español en cada clave.
- `src/menairos/schemas.py`:
  - `load_schema` y `load_document`: TOML con `tomllib` y YAML con una subclase de
    `yaml.SafeLoader` que rechaza las claves repetidas;
  - `validate`: el esquema con `Draft202012Validator` y, después, las comprobaciones estrictas
    (`1.0` donde va un entero, un salto de línea final en un patrón anclado). Devuelve `Issue`s
    con la ruta del formato de 2.3 y el mensaje en español;
  - `apply_defaults`;
  - `is_marked`, que calcula la marca;
  - `check_decisions`: el id es de la tarea, no se repite, y difícil + alto + agente es un error.
- `tests/data/esquemas/`: 158 casos (48 válidos y 110 inválidos). Cada uno declara en su cabecera
  la regla que prueba y, si es inválido, la ruta y la palabra clave del error esperado.
  `tests/test_esquemas.py` (220 tests) comprueba que cada caso da exactamente esos errores y que
  cada regla de 2.2 tiene al menos un caso válido y uno inválido.
- El registro de decisiones empieza: `docs/specs/hito-0/decisiones/T-05.yaml`, con 20 decisiones
  (17 de Pedro y 3 del agente) y validado por un test.
- Cambios de especificación: §1.3, §2.2 y §2.5 de este documento; la cabecera y el criterio 1 de
  T-05 en `hito-0.tareas.yaml`; `diseno.md`, «Fichero de decisiones de una tarea» (la marca no se escribe); un punto nuevo en
  `abiertas.md` (dónde viven las plantillas, para T-09); y la sección «Contratos» de
  `lecciones.md`.

**Decisiones del diff**

Las 20 de `decisiones/T-05.yaml`. Las de Pedro:

- Los esquemas, dentro del paquete; jsonschema y PyYAML como dependencias del paquete; el registro
  de decisiones desde T-05.
- Módulo `schemas.py` (P1).
- Sin `default` en `motivo_critica`, `por_que_no_escalo`, `agente` ni `revisor` (P2).
- `revisor_plan` activo por defecto (P3).
- Ancla opcional en `especificacion` (P4).
- Lo aprobado en el plan va con `decidido_por: pedro` (P5, según §5.4: el encargo decía lo
  contrario).
- Estricto ahora donde es barato (A1): solo espacios = vacío; `1.0` no es un entero; la versión no
  admite metadatos de build (P6); un patrón anclado no acaba en salto de línea (P7).
- Un id de decisión repetido es un error (A2).
- Una clave repetida en YAML es un error de lectura (A3).
- `quien: codex` solo en manual, para T-06 (A4).
- Y las interpretaciones del plan: tablas con `default: {}`, `uniqueItems` en tres listas, formato
  de los errores, la matriz en código, el `$id` en `main` y el test del wheel.

Del agente, durante la implementación (con `decidido_por: agente`):

- `SCHEMA_NAMES` y `format_path` públicos, para T-06 (T-05-D18).
- Tras la revisión propia, `rama` y `proyecto.repo` rechazan también lo que git y GitHub no
  admiten (T-05-D19), con el mismo principio de A1.
- Las comprobaciones estrictas siguen en su recorrido, con un test que limita las palabras clave
  de los esquemas (T-05-D20), en lugar de ampliar el validador.

**Medidas**

- Versiones, resueltas por `uv add`: jsonschema 4.26.0 (con attrs 26.1.0, jsonschema-specifications
  2025.9.1, referencing 0.37.0 y rpds-py 2026.9.1) y PyYAML 6.0.4, todas con soporte para
  Python 3.14 (3.14.10) y wheels `cp314` donde hay código compilado. `uv tree --outdated`: ninguna
  desactualizada.
- pyright 1.1.414 trae los stubs de PyYAML y jsonschema: no hizo falta ningún `types-*`.
- El wheel (`uv build --wheel`) lleva `menairos/esquemas/*.schema.json`. `uv tool install --python
  3.14 .` en carpetas temporales: `menairos --version` responde, y la CLI instalada carga los tres
  esquemas desde su `site-packages`.
- Los 220 tests de `test_esquemas.py`, en menos de medio segundo; los 229 del repo, también.
- Tiempo: plan desde las 09:50 (hora local), aprobado a las 10:47; implementación y revisión hasta las
  11:15. La hora de apertura del PR y el resultado de la N3 constan en su cuerpo (Métricas y
  Comprobaciones).

**Diferencias con la documentación y hallazgos**

- JSON Schema 2020-12 cuenta `1.0` como entero, y `jsonschema` evalúa `pattern` con `re` de
  Python: `$` acepta un salto de línea final (`"T-01\n"` pasaba `^T-[0-9]{2,3}$`) y `\d` admite
  cifras que no son ASCII. Por eso los patrones usan `[0-9]` y el código rechaza el `1.0` y el
  salto final.
- `yaml.safe_load` se queda en silencio con el último valor de una clave repetida. `tomllib` ya da
  error («Cannot overwrite a value»).
- El hook `check-yaml` de pre-commit también rechaza las claves repetidas, así que esos casos van
  dentro del test y no en `tests/data/`.
- El `\S` de Python no cuenta U+FEFF como espacio, y ECMA-262 sí: «no vacío» usa `[^\s\uFEFF]`.
- `[a-z0-9._-]+` dejaba pasar ramas que git rechaza (`a..b`, `.x`, `x.`, `x.lock`, comprobado
  con `git check-ref-format --branch`).
- `diseno.md` («Fichero de decisiones de una tarea») contaba «marcada» entre los campos del fichero de decisiones; la tabla de 2.2 se
  había quedado atrás en `area`, `modelos`/`revisores`, `modulos` y `especificacion`. Corregido.

**Versiones incorrectas**

Las 17 del plan, cada una aplicada sin commit, con los tests lanzados y deshecha con `git checkout`
(el árbol quedó limpio):

| Versión incorrecta | Tests que fallaron |
| --- | --- |
| Sin `additionalProperties: false` en `guardarrailes.max_turnos` | 2: el meta-test de objetos y `clave-desconocida-anidada` |
| `if` sin `required: ["critica"]` | 59: todos los válidos de tareas sin `critica`, empezando por `minimo` |
| Patrón de id sin anclas | 4, entre ellos `id-cuatro-digitos` |
| `texto_no_vacio` con `minLength: 1` | 4, entre ellos `nombre-solo-espacios` |
| `aviso_presupuesto_pct` con `exclusiveMaximum: 100` | 3, entre ellos `pct-100` |
| `revisor_plan` por defecto `inactivo` | 1: defaults = ejemplo de `menairos.toml` del diseño |
| `apply_defaults` con `default is not None` | 1: los defaults de una tarea (`modo: null`) |
| `apply_defaults` sin `deepcopy` | 1: las listas no se comparten |
| La comprobación de enteros sin seguir `$ref` | 4, entre ellos `paralelismo-uno-punto-cero` |
| La comprobación de enteros sobre cualquier `float` | 1: `paralelismo-decimal` (dos errores en vez de uno) |
| `is_marked` con `and` | 2: la marca con difícil + bajo y con reversible + alto |
| La matriz con `or` | 4: los tres válidos de la matriz y `T-05.yaml` |
| El id repetido comparado consigo mismo | 16: todos los válidos con decisiones |
| `yaml.safe_load` a secas | 1: la clave repetida en YAML |
| El cargador que cuenta `<<` como clave | 1: la fusión |
| Un cargador basado en `yaml.Loader` | 1: `!!python/tuple` |
| Índices como `.3` | 49: los inválidos con ruta de lista |

Y dos más tras la revisión propia: con `anyOf` en un esquema falla el test de palabras clave, y con
el `\S` de antes falla `titulo-solo-bom`.

La primera pasada de la novena no encontró su texto: `_strict` seguía los `$ref` al entrar y
`_children` también, así que quitar uno de los dos no lo habría detectado ningún test. Se dejó en
un solo sitio (commit `refactor:`) y entonces sí falló.

**Revisión**

- `/code-review` alto sobre el diff, antes de la N3: 10 hallazgos, clasificados antes de tocar
  nada.
- **Corregidos:**
  - un alias de YAML que se contiene a sí mismo hacía fallar `validate` con `ValueError` en lugar
    de dar un error (reproducido; ahora tiene test);
  - un texto que solo tiene U+FEFF pasaba como no vacío;
  - `rama` y `proyecto.repo` admitían nombres que git y GitHub rechazan;
  - las fechas salían en los mensajes como si fueran textos;
  - el patrón del id de tarea estaba copiado en `decisiones.schema.json` (ahora `$defs/id_tarea`,
    con un test de que coincide con el de tareas);
  - `SCHEMA_NAMES` repetía el `Literal` a mano;
  - los recorridos de las comprobaciones estrictas y de los defaults solo siguen `properties`,
    `items` y `$ref`: ahora un test limita los esquemas a esas palabras clave. La alternativa de
    ampliar el validador queda para T-06, si Pedro la prefiere.
- **Sin corregir:**
  - `1`/`true` o `1`/`1.0` como claves de YAML se dan por repetidas, porque en Python son la
    misma clave y una pisaría a la otra; los tres formatos solo usan claves de texto;
  - cachear el esquema y el validador: no hay ninguna medida que lo justifique; T-06 puede hacerlo
    si la hay.

**Pendiente**

- Para T-06:
  - `quien: codex` solo en modo manual (A4, decisión de Pedro);
  - A01 tiene que mirar el documento antes de aplicar los valores por defecto;
  - `spec validar` reutiliza `load_document`, `validate`, `Issue` y `format_path`.
- Para T-09: dónde viven las plantillas (`abiertas.md`; cerrado en T-09, T-09-D1).
- Para T-21: el nombre del fichero de decisiones frente a su `tarea` (hecho en T-21: D03).
- Casos conocidos que no se tratan: una `ventana_horaria` con inicio igual al fin, y las plantillas
  que no existen (E13).
- El `$id` de los esquemas no se fija a la etiqueta con `v3.0.0` (decisión de Pedro, T-28): queda para
  el H1.
- El grep de los nombres de los proyectos anteriores lo lanza Pedro o el chat: esta sesión no
  los conoce y no escribió ninguno.

### T-06 — `menairos spec validar`

*Hecha el 2026-11-27, en local (WSL2), con Claude Code (Opus 5.5, modo plan y después auto) a partir
de un encargo del chat. Sin issue. El plan llevaba las dudas P1–P7. Pedro lo aprobó sin
responderlas una a una, así que se aplicaron las recomendaciones. A mitad de la tarea, el chat
corrigió el encargo: E10 se comprueba siempre.*

**Qué se hizo**

- `menairos spec validar [--hito N] [--json] [--raiz RUTA]` (`src/menairos/cli.py`):
  - subórdenes de argparse;
  - salida legible o JSON `{"ok", "errores", "avisos"}`;
  - sale con 0, 1 o 2;
  - argparse en español: `uso:`, `opciones`, `-h` y los mensajes de error que da la orden.
- `src/menairos/spec_validation.py`:
  - E01–E12 y A01–A04, con `load_document`, `validate`, `apply_defaults` y `format_path` de
    `menairos.schemas`;
  - E07 con Tarjan iterativo: un error por componente fuertemente conexa, con el ciclo más corto
    como ejemplo;
  - si fallan E01 o E02, no se comprueban E03–E09, y E10–E12 siempre;
  - lo que falta es un error de uso; lo que no se puede leer, un error de su comprobación.
- `src/menairos/markdown.py`: los encabezados ATX fuera de los bloques cercados, su ancla como
  GitHub y sus secciones. T-09 y T-24 lo pueden reutilizar.
- `scripts/n3.sh` (y con él el CI) valida la especificación del propio repo, que pasa sin errores
  ni avisos.
- Tests:
  - `tests/test_markdown.py` (31): las anclas de `tests/data/spec_validar/anclas.md`, comparadas
    con las que dio GitHub;
  - `tests/test_spec_validar.py` (137): cada código, cada caso límite de 2.3, el JSON, los
    códigos de salida y el propio repo.
- Patrón del id de tarea: con tres dígitos no empieza por cero (P5). Hay casos nuevos en
  `tests/data/esquemas/`.
- Cambios de especificación:
  - §2.2, §2.3, §2.5, §4.5 y §4.7 de este documento (A04 de las fases pasa a A05);
  - T-06, T-10 y T-15 en `hito-0.tareas.yaml` (E13 pasa a T-10, que depende de T-06);
  - un punto nuevo en `abiertas.md` (`uv tool install` y el `uv.lock`, para T-22);
  - `lecciones.md`.

**Decisiones del diff**

Las 22 de `decisiones/T-06.yaml`.

De Pedro, en el encargo y en el plan:
- E13 pasa a T-10 y N3 valida el repo;
- verificar las anclas con la API de contenidos (P1);
- A04 y A05 (P2);
- el título de T-06 (P3);
- el lector propio de Markdown (P4);
- el patrón del id (P5);
- el hito del nombre frente al del YAML (P6);
- argparse en español (P7);
- y las interpretaciones del plan: errores de uso, orden de las comprobaciones (con la
  corrección de E10), E07 por componente, enlaces y anclas, rutas en Markdown, avisos y regla de
  anclas según GitHub.

Del agente (`decidido_por: agente`):
- dos casos de anclas que GitHub no confirmó (T-06-D17);
- `--hito` sin ceros delante y sin abreviaturas (T-06-D18);
- E09 para un destino ilegible y E08 para una carpeta (T-06-D19);
- escapes para los caracteres invisibles, también en un test de T-05 (T-06-D20);
- los commits 5 a 7 del plan, en uno (T-06-D21);
- tras la revisión, las listas numeradas y anidadas también valen en E10 (T-06-D22).

**Medidas**

- **`POST /markdown`** (`gh api markdown -f mode=gfm`), lanzado una vez con los casos difíciles:
  da los `<h2>`, pero sin `id`.
- **API de contenidos** con `Accept: application/vnd.github.html+json`:
  - sí da los `id`. Sobre `hito-0.md` de `main` (9b1f887), la regla coincidió en los 64
    encabezados;
  - sobre `tests/data/spec_validar/anclas.md`, subido a la rama antes del PR y leído una vez,
    dio los 50 valores que son ahora los esperados de `test_markdown.py`. Por ejemplo:
    - `idioma_docs-y-stackplantillas`;
    - `snake_case-y-a_b_c`;
    - `init-y-doble-y-doble`;
    - `hecho--y--revisado-`;
    - `c--c--10--23`;
    - `entidades---`;
    - `imagen--fin`;
    - `repetido`, `repetido-1`, `repetido-1-1`, `repetido-2`, `repetido-3`;
    - `é-combinado` (con la marca combinante);
    - `ελληνικά-漢字--` (sin `①` ni `²`);
    - `i̇stanbul-ß`;
    - `tabseparado`;
    - `norompible`;
    - `-1` para `¿?` (detrás de `## ✅`, que no tiene `id`).

    También dio `id` a los encabezados setext y a los de una lista o una cita (que Menairos no
    cuenta), y ninguno a `##` vacío.
- **El propio repo:** `uv run menairos spec validar` sale con 0, sin errores ni avisos; los 43
  enlaces de `hito-0.tareas.yaml` resuelven.
- **Tests:** 401 en el repo, todos en 2,6 s. Los 168 de T-06 tardan unos 2 s, y el ciclo de 1000
  tareas, menos de un segundo.
- **Tiempo:**
  - plan desde las 11:49 (hora local);
  - primer commit a las 11:53;
  - implementación y versiones incorrectas hasta las 12:11;
  - revisión propia y correcciones hasta las 12:14.

  La apertura del PR y la N3 constan en su cuerpo.

**Diferencias con la documentación y hallazgos**

- **`POST /markdown`:** no da `id` a los encabezados, así que no sirve para comprobar anclas. La
  API de contenidos con HTML sí los da.
- **La regla de 2.3** («se quitan los signos de puntuación salvo guiones») era incompleta:
  - GitHub conserva `_` y las marcas combinantes;
  - quita los símbolos, los emoji, los tabuladores, el espacio de no separación y cifras como `①`;
  - descodifica las entidades;
  - ignora las imágenes;
  - un sufijo que choca añade otro (`repetido-1-1`).

  2.3 está corregida. El `\w` de Python no sirve: quita las marcas y conserva `①`. Hace falta
  `\p{L}\p{M}\p{Nd}\p{Pc}`, el `\p{Word}` de Ruby.
- **A04** ya estaba usado en §4.5 para las fases «a revisar», que pasa a A05.
- **T-001 y T-01** cumplían los dos el patrón del id y eran ids distintos.
- **argparse:**
  - calcula el `prog` de las subórdenes con `prefix=""`, así que un `prefix or "uso: "` repetía
    «uso:» tres veces;
  - con `allow_abbrev`, `--js` valía por `--json`.
- **Caracteres invisibles:** escribir `"\ufeff"` en el código acabó, en este entorno, como un BOM
  literal invisible en el fichero. Lo detectó una versión incorrecta cuyo texto no aparecía.

**Versiones incorrectas**

38: las 25 del plan, algunas desglosadas, y las que salieron al implementar. Cada una se aplicó sin commit, se lanzaron los tests de T-06 y se
deshizo con `git checkout`; el árbol quedó limpio.

| Versión incorrecta | Tests que fallaron |
| --- | --- |
| Slug que quita `_` / con el `\w` de Python | 1 / 1: las anclas de GitHub |
| Slug que junta guiones | 7, entre ellos `63-menairos-cierre-n---aprobar` |
| Slug que quita acentos (NFKD) | 21 |
| Repetidos desde `-2` | 4, entre ellos `repetido-1` |
| Repetidos sin comprobar el choque (`if` en vez de `while`) | 0 al principio; con el test nuevo `a`, `a-1`, `a`, 1 |
| Encabezados de un cercado que cuentan | 9 |
| Cercado cerrado por el otro carácter | 3 |
| Markdown sin quitar el BOM | 1: BOM y CRLF |
| Entidades sin descodificar / imágenes con su texto | 1 / 1: las anclas de GitHub |
| Tarjan recursivo | 1: el ciclo de 1000 tareas |
| Un error por ciclo elemental | 2 |
| Componentes en el orden de un `set` | 1: varios ciclos a la vez |
| Autodependencia en el grafo | 0: equivalente, el filtro de tamaño ya la quita |
| Autodependencia como componente de E07 | 1: E06 sin E07 |
| E03–E09 con E01/E02 | 15 |
| E10 omitido con E01/E02 | 2 |
| E11 y E12 omitidos con E01 | 2 |
| A02 sobre los valores por defecto | 2 |
| A04 solo con `tareas[].modo` / con `== "automatico"` | 2 / 2 |
| Enlaces desde `--raiz` | 84 |
| Enlace sin ancla como E09 | 70 |
| Ancla en minúsculas antes de comparar | 1 |
| ✅ sin orden aceptada / con varios fragmentos | 6 / 1 |
| Justificación buscada en todo el fichero | 1 |
| E12 con «stack» en cualquier sitio / que cuenta README.md | 2 / 2 |
| Hito elegido por orden de texto | 1 |
| Hito del YAML sin comparar con el nombre | 1 |
| Salida 1 en un error de uso / con avisos | 5 / 1 |
| Error de uso en stdout | 5 |
| JSON con `ensure_ascii` | 1 |
| Prefijo de uso con `or` | 7 |
| El patrón de id de antes (`[0-9]{2,3}`) | 5, entre ellos `id-tres-digitos-con-cero` |

**Revisión**

- `/code-review` alto sobre la rama, antes de la N3: 8 hallazgos, clasificados antes de tocar
  nada.
- **Corregidos**, cada uno con un test que fallaba antes de la corrección:
  - una `--raiz` con `..` (`docs/..`) daba E08 en los 43 enlaces del repo (reproducido): la raíz
    se normaliza al empezar;
  - una ✅ con otra raya antes de la orden (« — `a` falla — `uv run x`») daba un falso E10;
  - las listas numeradas (`1. ✅ …`) y los subelementos sangrados se juntaban con el elemento
    anterior y daban un falso E10;
  - una carpeta que no se puede leer salía como una traza: ahora es E08, E12 o un error de uso;
  - `--json=x` daba el detalle de argparse en inglés.
- **Corregido en la especificación:** el E02 de un `hito` que no coincide con el nombre no corta
  E03–E09 (P6), pero el «Orden» de 2.3 no lo decía.
- **Sin corregir:**
  - un ADR que es un symlink a un fichero de fuera del repo cuenta para E12: es hipotético, y E12
    solo comprueba que exista uno;
  - el rendimiento (listar las carpetas en cada enlace): con 43 enlaces son milisegundos y no hay
    ninguna medida que lo justifique.

**Pendiente**

- **Para T-10:** E13, contra las plantillas de stack del paquete.
- **Para T-22:** si `uv tool install` respeta el `uv.lock` (`abiertas.md`).
- **Para T-15:** A05 (antes A04).
- **Sin verificar con GitHub:** si `##` vacío cuenta para los repetidos, y el orden «`a`, `a-1`,
  `a`» (T-06-D17).
- **El grep de los nombres de los proyectos anteriores:** lo lanza Pedro o el chat. Esta sesión no
  los conoce y no escribió ninguno.

### T-07 — Envoltorio de `gh api` y doble de GitHub con tope

*Hecha el 2026-11-27, en local (WSL2), con Claude Code (Opus 5.5, modo plan y después auto) a partir
de un encargo del chat. Sin issue. El plan llevaba las dudas P1–P4. Pedro lo aprobó sin
responderlas una a una, así que se aplicaron las recomendaciones. La excepción del `DELETE` venía
decidida en el encargo.*

**Qué se hizo**

- `src/menairos/github.py`, en dos capas:
  - **transporte `GhCli`:**
    - una orden `gh api --method M --include --header … -- RUTA` por petición;
    - el cuerpo va en JSON por stdin (`--input -`);
    - 30 s de tiempo máximo y `GH_PROMPT_DISABLED=1`;
    - lee la línea de estado, las cabeceras y el cuerpo de la salida de `--include`;
  - **cliente `GitHub`:**
    - `request`, `get`, `get_all`, `post`, `patch`, `put` y `delete`;
    - valida la ruta y rechaza GraphQL;
    - rechaza todo `DELETE` salvo el de `_ALLOWED_DELETES` (quitar una relación «blocked by»);
    - pagina siguiendo `Link: rel="next"`, con `per_page=100`;
    - reintenta solo un `GET` con 5xx, como mucho 3 veces, con esperas de 1, 2 y 4 s;
    - convierte los fallos en `GitHubError` o `RateLimited`, con el código HTTP y un mensaje en
      español.
- `tests/doble_github.py`:
  - `FakeGitHub`, que guarda en memoria etiquetas, milestones, issues y PRs y relaciones «blocked
    by»;
  - registra las llamadas, pagina como GitHub y admite fallos programables (por número de llamada,
    método o ruta, una o varias veces, y con la escritura hecha);
  - lanza `RunawayLoop` al pasar su tope (500 por defecto).
- `tests/conftest.py`:
  - la fixture `doble_github`, que conecta el doble a `menairos.github` y anota las esperas sin
    esperar;
  - la fixture autouse `_sin_github_real`, que hace fallar cualquier ejecución de `gh`, en dos capas:
    - en el proceso de pytest, un `subprocess.Popen` que la rechaza con `RealGitHubCall` (también tras
      `env`, en `sh -c` y en cada orden de una línea de shell);
    - en los procesos hijos y en `os.system`, un `gh` falso, primero en el `PATH`, que sale con 97.
- Tests:
  - `tests/test_github.py` (137): argv, salida, rutas, `DELETE`, GraphQL, errores, reintentos y
    paginación;
  - `tests/test_doble_github.py` (47): paginación, fidelidad, fallos, tope y fixture;
  - `tests/test_sin_github_real.py` (34): la fixture autouse y el test estático, que recorre con
    `ast` los módulos de `src/menairos/` salvo `github.py`.
- Cambios de especificación:
  - §2.4 de este documento: la excepción del `DELETE` y dónde están el envoltorio y el doble;
  - el 4.º criterio de T-07 en `hito-0.tareas.yaml`;
  - en `abiertas.md`, la nota sobre la ruta de «blocked by» (para T-08) y un punto nuevo, la
    versión de `gh` en la nube;
  - `lecciones.md`.

**Decisiones del diff**

Las de `decisiones/T-07.yaml`.

De Pedro, en el encargo y en el plan:
- la excepción del `DELETE`, sin tocar `.claude/settings.json` ni `AGENTS.md` (P4);
- dónde van el envoltorio, el doble y la fixture;
- las dos capas;
- la paginación propia con `Link`;
- solo cuatro opciones de `gh`, con la versión mínima comprobada (P2);
- solo REST;
- los errores;
- los reintentos (P1);
- la fidelidad del doble;
- `RunawayLoop` como `BaseException`;
- las dos barreras;
- la comprobación real;
- el criterio nuevo (P3).

Del agente (`decidido_por: agente`):
- rutas más estrictas que en el plan: solo ASCII visible, sin tramos vacíos ni `.`/`..`, sin
  cuerpo en `GET`/`DELETE` y con `--` antes de la ruta (T-07-D15);
- `Response.text` y las piezas públicas para probarlas por separado (T-07-D16);
- el doble rechaza también los parámetros y campos que no modela (T-07-D17);
- tras la revisión, la barrera en dos capas (T-07-D18);
- tras la revisión, más reglas de la ruta, los parámetros, el `next` y las cabeceras de límite
  (T-07-D19).

**Medidas**

- **Comprobación real**, una vez y en solo lectura, contra `pdromer0/menairos-prueba` con
  `GitHub(GhCli())`:
  - `get_all("repos/pdromer0/menairos-prueba/labels", {"per_page": 2})` dio 10 etiquetas en 5
    páginas, de unos 1,2 s cada una;
  - el `Link` de cada página apunta a `https://api.github.com/repositories/1473593649/labels?per_page=2&page=N`
    (no a `repos/{dueño}/{repo}`), con `prev`, `next`, `last` y `first` en ese orden. La primera
    página solo lleva `next` y `last`, y la última, `prev` y `first`. El doble copia esa forma;
  - un `GET` de una etiqueta que no existe: `gh` sale con 1 y escribe `gh: Not Found (HTTP 404)`
    en stderr, pero la línea de estado, las cabeceras y el cuerpo salen por stdout. El cuerpo es
    `{"message": "Not Found", "documentation_url": …, "status": "404"}`, con `status` como texto;
  - en la salida de `--include`, la línea de estado acaba en LF y las cabeceras en CRLF.
- **Versiones de `gh`:**
  - `--method`, `--include`, `--input` y `--header` ya están en el código fuente de `gh` en sus
    versiones 1.0.0 y 2.0.0 (leído por la API de contenidos): la versión mínima es 1.0.0;
  - WSL2: 2.103.3;
  - Actions (`ubuntu-24.04`, según la lista de software de la imagen del runner): 2.105.0;
  - la nube: sin comprobar desde aquí (`abiertas.md`).
- **Tests:** 620 en el repo, en unos 3 s; los 218 de T-07, en 0,3 s, sin ninguna espera real.
- **Tiempo:**
  - plan desde las 13:31 (hora local);
  - primer commit a las 13:34;
  - comprobación real a las 13:39;
  - implementación y versiones incorrectas hasta las 13:49;
  - revisión propia y correcciones hasta las 14:01.

  La apertura del PR y la N3 constan en su cuerpo.

**Diferencias con la documentación y hallazgos**

- **Ayuda de `gh api`:** sin `--slurp`, `--paginate` no junta las páginas en un solo JSON. Con él
  haría falta una versión reciente de `gh` que en la nube no está comprobada.
- **El `Link` de GitHub** cambia `repos/{dueño}/{repo}` por `repositories/{id}`: quien siga las
  páginas no puede reconstruir la URL a mano, y el doble tiene que aceptar las dos formas.
- **`--input` y `-f`** cambian el método por defecto de `gh api` a POST: el envoltorio pasa
  siempre `--method`.
- **`gh api` también sustituye `:owner`, `:repo` y `:branch`** en la ruta (lo dice su código, no
  su ayuda): un nombre de etiqueta como `estado:repo` sin codificar iría a otra ruta.
- **Patrón del `DELETE`:** sin prohibir los tramos `..`, `repos/x/../issues/1/…` lo pasaría, con
  `..` como nombre de repo. Por eso las rutas rechazan `.` y `..`.

**Versiones incorrectas**

35: cada una se aplicó sin commit con un script, se lanzaron los tests de T-07 y se deshizo con
`git checkout`; el árbol quedó limpio.

| Versión incorrecta | Tests que fallaron |
| --- | --- |
| `DELETE` con `match` en vez de `fullmatch` / con ceros delante | 5 / 2 |
| `DELETE` comprobado después de llamar al transporte | 23 |
| Método sin pasar a mayúsculas | 13 |
| GraphQL solo con `== "graphql"` | 4 |
| Ruta que empieza por `-` / con llaves / con `.` y `..` | 1 / 1 / 2 |
| Sin `--method` / cuerpo con `-f` / sin `timeout` | 2 / 1 / 1 |
| Separador de cabeceras solo con LF / cabeceras sensibles a mayúsculas | 4 / 5 |
| Paginación por página corta y `page+1` / sin `per_page=100` / sin detectar el `next` repetido | 5 / 8 / 1 |
| Reintento en escrituras / en 4xx | 9 / 14 |
| 2 reintentos / 4 reintentos | 4 / 2 |
| Espera constante / sin inyectar | 3 / 6 |
| 403 de límite como permiso / 422 sin el detalle | 4 / 4 |
| Tope con `>=` / `RunawayLoop(Exception)` | 5 / 1 |
| Tope que no se repite | 0: equivalente, porque las llamadas solo crecen. El indicador se quitó (commit `refactor:`) |
| Doble con `state=all` por defecto / con `id == number` / con etiquetas sensibles a mayúsculas | 1 / 2 / 1 |
| `fail(call=N)` desde 0 / `apply` que no escribe | 3 / 1 |
| Sin la fixture autouse (con un `gh` falso primero en el `PATH`, para no llamar a GitHub) | 9 |
| Sin el `gh` falso de la fixture (con otro `gh` falso que sale con 3) | 2: el proceso hijo y `os.system` |
| Test estático que solo ve `"gh"` exacto | 4 |

**Revisión**

- `/code-review` alto sobre la rama, antes de la N3: 10 hallazgos, clasificados antes de tocar
  nada.
- **Corregidos**, cada uno con su test. Los 14 tests nuevos del envoltorio fallan con el código de
  antes. Los de la barrera no se lanzaron contra la barrera de antes, porque habrían ejecutado el
  `gh` real; la capa del `PATH` se comprobó con su versión incorrecta (tabla de arriba):
  - la barrera solo vigilaba el proceso de pytest: un proceso hijo, `os.system` o `cd x && gh …`
    lanzaban el `gh` real (ahora, el `gh` falso en el `PATH` y un `launches_gh` que mira más
    allá de la primera palabra);
  - `gh` sustituye `:owner`, `:repo` y `:branch` en la ruta (comprobado en su código);
  - una lista o `None` en los parámetros se mandaba como texto de Python;
  - un `next` de otro host (GitHub Enterprise) se habría seguido con el prefijo `/api/v3` repetido;
  - un `Retry-After` con `²` o un `X-RateLimit-Reset` fuera de rango rompían el mensaje de error;
  - preparar el doble con una etiqueta, un milestone o un issue que no existen daba la excepción
    interna del doble (ahora, un `ValueError` que dice qué falta);
  - el doble rehacía su tabla de rutas en cada llamada;
  - `abiertas.md`, el registro y este anexo nombraban otros proyectos por su nombre (`AGENTS.md`):
    ahora se citan de forma genérica.
- **Sin corregir:** la doble comprobación de las etiquetas al crear un issue en el doble (422 en la
  ruta y `ValueError` en `add_issue`) se queda: son dos errores distintos, para el código probado y
  para quien prepara el test.

**Pendiente**

- **Para T-08:**
  - verificar la ruta de «blocked by» y, si cambia, el patrón de `_ALLOWED_DELETES` y las rutas
    del doble a la vez;
  - ampliar el doble con lo que necesite, sin relajar su «más estricto ante la duda»;
  - los tests de `spec publicar` usan la fixture `doble_github`.
- **Versión de `gh` en la nube:** Pedro la mira con `gh --version` en una sesión en la nube, o se
  cierra en T-22 (`abiertas.md`).
- **Un ancla del anexo de T-06** («istanbul» con U+0307 tras la i) lleva la marca combinante
  literal, porque es el ancla que dio GitHub. Ya estaba en `main`, y T-07 no la toca.
- **El grep de los nombres de los proyectos anteriores:** lo lanza Pedro o el chat. Esta sesión no
  los conoce y no escribió ninguno.

### T-08 — `menairos spec publicar`

*Hecha el 2026-11-27, en local (WSL2), con Claude Code (Opus 5.5, modo plan y después auto) a partir
de un encargo del chat. Sin issue. Tarea crítica: antes de enseñarlo, un subagente revisó el plan a
la contra (18 hallazgos, incorporados). Pedro lo revisó en el chat y aprobó P1–P8 con la
recomendación, más un añadido: las dependencias entre tareas del hito solo se gestionan en el
YAML.*

**Qué se hizo**

- `menairos spec publicar [--hito N] [--seco] [--json] [--raiz RUTA]` (`src/menairos/cli.py`):
  - comparte `--hito`, `--json` y `--raiz` con `spec validar`;
  - salida legible o JSON;
  - sale con 0, 1 o 2.
- `src/menairos/spec_publication.py` (`publish_spec`):
  - la precondición de `spec validar` y los límites de GitHub, antes de cualquier llamada;
  - primero lee todo y comprueba las marcas repetidas; después escribe etiquetas, milestone,
    issues y dependencias, con 1 s entre escrituras;
  - la tabla de idempotencia de 2.4, con el issue releído antes de cada `PATCH`;
  - las dependencias, sincronizadas siempre y solo entre issues con marca del hito, por id;
  - ante un fallo de GitHub, dice qué escritura quedó con resultado desconocido.
- `src/menairos/task_issues.py`:
  - el título, el cuerpo y las etiquetas del issue de una tarea;
  - la marca, con la huella de tres partes;
  - la lectura de la marca, en dos niveles;
  - las etiquetas de la vez anterior, deducidas de la huella.

  T-19 lo puede reutilizar para el `desfase`.
- `src/menairos/labels.py`: el catálogo de `diseno.md` («Etiquetas de GitHub»), con el color y la descripción de cada
  etiqueta, y los límites de GitHub. T-12 lo reutilizará.
- `src/menairos/github.py`:
  - `GitHub(write_interval=…)`, la pausa entre escrituras;
  - el patrón del único `DELETE` ya era el bueno: solo cambia su comentario.
- `tests/doble_github.py`, más fiel y más estricto:
  - `POST` de «blocked by» devuelve el issue bloqueado;
  - el duplicado y la autodependencia dan 422 con solo un `message`;
  - `add_foreign_blocked_by` crea un bloqueante de otro repo;
  - los límites de longitud de GitHub dan 422.
- `tests/data/spec_publicar/ejemplo/`: un proyecto sintético, el hito 0 con 4 tareas y 2 áreas, que
  pasa `spec validar` sin errores ni avisos. Lo usan los tests y es lo que se publicó en
  menairos-prueba.
- Tests (169 nuevos):
  - `tests/test_spec_publicar.py` (118): la tabla de idempotencia, los casos límite de 2.4 y del
    plan, la CLI y los dos barridos de fallos;
  - `tests/test_cuerpo_issue.py` (31): los cuerpos esperados, escritos a mano, y la huella,
    recalculada con `hashlib`;
  - `tests/test_etiquetas.py` (5): el catálogo frente a la tabla de 3.4;
  - 10 en `tests/test_doble_github.py` y 4 en `tests/test_github.py`.
- Cambios de especificación:
  - §2.4 de este documento, reescrita: la huella, el cuerpo, las etiquetas, el milestone, lo que se
    lee antes de escribir, los límites, la tabla de idempotencia, la regla de las dependencias, la
    pausa, la salida y lo verificado;
  - `abiertas.md`: se cierra la ruta de «blocked by» (resultado abajo) y se abre la unificación de
    la plantilla de issue con el cuerpo generado, para T-09;
  - `lecciones.md`.

**Decisiones del diff**

Las 21 de `decisiones/T-08.yaml`.

De Pedro, en el encargo y en el plan:
- la huella en la marca, en tres partes (decisión 1 y P1);
- la actualización por partes, con el issue releído (P2);
- las dependencias, siempre y solo entre issues del hito, y solo desde el YAML (P3 y el añadido);
- el título del milestone (P4);
- la verificación de la ruta (P5);
- el ejemplo (P6);
- la pausa (P7);
- la plantilla de issue (P8);
- el cuerpo generado;
- las etiquetas propias y el modo;
- leer antes de escribir;
- la salida;
- ninguna escritura fuera de menairos-prueba (decisión 2).

Del agente (`decidido_por: agente`):
- la lectura y la escritura en un solo commit (T-08-D14);
- cuatro ejecuciones reales más (T-08-D15);
- los avisos `titulo-reescrito` e `issue-cambiado` (T-08-D16);
- el test del CRLF endurecido (T-08-D17);
- tras la revisión:
  - las etiquetas siempre propias (T-08-D18);
  - la marca fuera de los bloques de código (T-08-D19);
  - los mensajes de un fallo de escritura (T-08-D20);
  - un solo camino para el modo seco (T-08-D21).

**Medidas**

- **La ruta de «blocked by»**, primero en la documentación de GitHub (issue-dependencies,
  2022-11-28) y después contra `pdromer0/menairos-prueba`. Se crearon los issues de prueba #1 (A),
  #2 (B) y #3 (C, cerrado), y los tres quedaron cerrados al terminar.

  | Llamada | Resultado |
  | --- | --- |
  | `POST …/issues/1/dependencies/blocked_by {"issue_id": <id de B>}` | 201, con el issue **bloqueado** (#1), no el que bloquea |
  | El mismo `POST` repetido | 422: «An error occurred while adding the blocking issue to the issue. Validation failed: Target issue has already been taken», solo con `message`, sin `errors` |
  | `{"issue_id": <id de A>}` en A | 422: «… Target issue cannot be the same as the source issue» |
  | `{"issue_id": <id de C>}` (cerrado) | 201 |
  | `{"issue_id": 0}` | 404 |
  | `GET …/issues/1/dependencies/blocked_by` | B y C, con su `id` (C cerrado) |
  | `DELETE …/issues/7/dependencies/blocked_by/<id>`, lanzado por la CLI | 200, con el issue bloqueado (#7) |

  - **Ruta:** `…/issues/{n}/dependencies/blocked_by` y, para quitar, `…/blocked_by/{issue_id}`.
  - **Id o número:** el **id** del issue que bloquea, en el cuerpo y en el `DELETE`.

  Coincide con el patrón de `_ALLOWED_DELETES` y con las rutas del doble, que no cambian. El doble
  sí cambia: devolvía el issue que bloquea y un 422 con `errors`. No se probó un número de issue
  como `issue_id`: los id son globales, y uno pequeño puede ser el de un issue real de otro repo.

  El listado de issues trae `issue_dependencies_summary`, y en él `total_blocked_by` cuenta
  también los cerrados; `spec publicar` no lo usa todavía.
- **Publicación real en menairos-prueba**, con `--raiz tests/data/spec_publicar/ejemplo` y siempre
  con `menairos.github`. Lo que se creó: las 12 etiquetas (las 10 de 3.4, `area:datos` y
  `area:entorno`), el milestone #1 «Hito 0 — Ejemplo de spec publicar (T-08)», los issues #4 a #7
  (T-01 a T-04) y las relaciones #5 ← #4, #6 ← #4 y #7 ← #5, #6.

  | Ejecución | Escrituras | Tiempo |
  | --- | --- | --- |
  | `--seco` | 0 (haría 21) | — |
  | 1.ª | 21 | 51 s (20 pausas de 1 s) |
  | 2.ª | **0** (7 GET) | 8 s |
  | 3.ª, con una variante en el scratchpad (T-04 sin depender de T-03 y un criterio de T-02 cambiado) | 3: 2 `PATCH` del cuerpo y el `DELETE` | 16 s |
  | 4.ª, la misma variante | 0 | — |
  | 5.ª y 6.ª, con un transporte que anota las respuestas: el original y otra vez la variante | 3 y 3 (las respuestas, en la tabla de arriba) | — |
  | 7.ª, el original | 3: deja el repo como el ejemplo | — |
  | 8.ª, después de guardar con `gh api` el cuerpo de #4 con CRLF (GitHub lo guarda tal cual, también al final) | **0** | — |
  | 9.ª, el original, con el código final (tras la revisión) | **0** | — |

  Las huellas de los cuatro issues reales son las del test de valor fijo
  (`test_las_huellas_del_ejemplo_no_cambian_sin_querer`). En el HTML del issue #6, la marca no
  aparece y la casilla es una `task-list-item`. Los enlaces dan 404 porque el ejemplo no está en
  ese repo.
- **`--seco` contra `pdromer0/menairos`** (rama de T-08, solo GET, 4 s; repetido con el código
  final, con la misma salida): haría 91 escrituras, que
  son 17 etiquetas, el milestone, los 28 issues y las 45 dependencias. No hay ningún aviso: el repo
  no tiene issues con marca, solo los 6 PR de T-02 a T-07, que se ignoran. La salida:

  ```text
  spec publicar · hito 0 · pdromer0/menairos
  En seco: no se escribe nada en GitHub; esto es lo que haría.

  Se crearían (91):
    etiqueta     tipo:tarea
    etiqueta     tipo:bug
    etiqueta     tipo:idea
    etiqueta     critica
    etiqueta     modo:manual
    etiqueta     modo:didactico
    etiqueta     modo:automatico
    etiqueta     en-curso
    etiqueta     necesita-pedro
    etiqueta     aprobado-pedro
    etiqueta     area:arranque
    etiqueta     area:contratos
    etiqueta     area:plantillas
    etiqueta     area:entorno
    etiqueta     area:especificar
    etiqueta     area:implementar
    etiqueta     area:cierre
    milestone    (nuevo) Hito 0 — Núcleo en modo manual
    issue        (nuevo) T-01 · Repo, protección y pasos manuales
    issue        (nuevo) T-02 · Esqueleto del paquete, stack, CI y comprobaciones deliberadas
    issue        (nuevo) T-03 · Documentos al repo y los 20 ADRs
    issue        (nuevo) T-04 · Verificación temprana del plugin (V-plugin) y repo de prueba
    issue        (nuevo) T-05 · Esquemas JSON
    issue        (nuevo) T-06 · menairos spec validar (E01–E12 y avisos)
    issue        (nuevo) T-07 · Envoltorio de gh api y doble de GitHub con tope
    issue        (nuevo) T-08 · menairos spec publicar
    issue        (nuevo) T-09 · Plantillas de documentos y sustitución {{…}}
    issue        (nuevo) T-10 · Plantillas base y python-uv, manifiesto y composición
    issue        (nuevo) T-11 · menairos entorno: capas local y repo
    issue        (nuevo) T-12 · menairos entorno: capas GitHub y nube, y --comprobar
    issue        (nuevo) T-13 · Comprobaciones deliberadas automáticas
    issue        (nuevo) T-14 · /preparar-entorno
    issue        (nuevo) T-15 · /crear-spec (lluvia de ideas) con spec nuevo, estado y fase
    issue        (nuevo) T-16 · Modo MVP, inventario-mvp y E14
    issue        (nuevo) T-17 · /crear-spec --siguiente
    issue        (nuevo) T-18 · /validar-spec, revisor (Claude y Codex), informe y E15
    issue        (nuevo) T-19 · menairos contexto
    issue        (nuevo) T-20 · Hooks en Python (incluido el anti-bucle)
    issue        (nuevo) T-21 · menairos decisiones validar
    issue        (nuevo) T-22 · /implementar (manual y didáctico) y revisor-plan
    issue        (nuevo) T-23 · /sincronizar y mutante
    issue        (nuevo) T-24 · menairos informe
    issue        (nuevo) T-25 · menairos cierre --aprobar y /cerrar-hito
    issue        (nuevo) T-26 · Verificaciones en Actions (App menairos-agente)
    issue        (nuevo) T-27 · Prueba de punta a punta
    issue        (nuevo) T-28 · Cierre del H0 y v3.0.0
    dependencia  (nuevo) T-02 depende de (nuevo) T-01
    dependencia  (nuevo) T-03 depende de (nuevo) T-02
    dependencia  (nuevo) T-04 depende de (nuevo) T-02
    dependencia  (nuevo) T-05 depende de (nuevo) T-02
    dependencia  (nuevo) T-06 depende de (nuevo) T-05
    dependencia  (nuevo) T-07 depende de (nuevo) T-02
    dependencia  (nuevo) T-08 depende de (nuevo) T-06
    dependencia  (nuevo) T-08 depende de (nuevo) T-07
    dependencia  (nuevo) T-09 depende de (nuevo) T-05
    dependencia  (nuevo) T-10 depende de (nuevo) T-09
    dependencia  (nuevo) T-10 depende de (nuevo) T-06
    dependencia  (nuevo) T-11 depende de (nuevo) T-10
    dependencia  (nuevo) T-12 depende de (nuevo) T-11
    dependencia  (nuevo) T-12 depende de (nuevo) T-07
    dependencia  (nuevo) T-13 depende de (nuevo) T-10
    dependencia  (nuevo) T-14 depende de (nuevo) T-12
    dependencia  (nuevo) T-14 depende de (nuevo) T-13
    dependencia  (nuevo) T-15 depende de (nuevo) T-09
    dependencia  (nuevo) T-16 depende de (nuevo) T-15
    dependencia  (nuevo) T-17 depende de (nuevo) T-15
    dependencia  (nuevo) T-18 depende de (nuevo) T-06
    dependencia  (nuevo) T-18 depende de (nuevo) T-08
    dependencia  (nuevo) T-18 depende de (nuevo) T-15
    dependencia  (nuevo) T-19 depende de (nuevo) T-06
    dependencia  (nuevo) T-19 depende de (nuevo) T-07
    dependencia  (nuevo) T-20 depende de (nuevo) T-10
    dependencia  (nuevo) T-21 depende de (nuevo) T-05
    dependencia  (nuevo) T-22 depende de (nuevo) T-19
    dependencia  (nuevo) T-22 depende de (nuevo) T-20
    dependencia  (nuevo) T-22 depende de (nuevo) T-21
    dependencia  (nuevo) T-23 depende de (nuevo) T-07
    dependencia  (nuevo) T-23 depende de (nuevo) T-22
    dependencia  (nuevo) T-24 depende de (nuevo) T-21
    dependencia  (nuevo) T-24 depende de (nuevo) T-07
    dependencia  (nuevo) T-25 depende de (nuevo) T-24
    dependencia  (nuevo) T-26 depende de (nuevo) T-04
    dependencia  (nuevo) T-27 depende de (nuevo) T-14
    dependencia  (nuevo) T-27 depende de (nuevo) T-16
    dependencia  (nuevo) T-27 depende de (nuevo) T-17
    dependencia  (nuevo) T-27 depende de (nuevo) T-18
    dependencia  (nuevo) T-27 depende de (nuevo) T-22
    dependencia  (nuevo) T-27 depende de (nuevo) T-23
    dependencia  (nuevo) T-27 depende de (nuevo) T-25
    dependencia  (nuevo) T-28 depende de (nuevo) T-26
    dependencia  (nuevo) T-28 depende de (nuevo) T-27

  Resultado: haría 91 escrituras.
  ```
- **Tests:** 789 en el repo, en unos 8 s; los 154 de los tres ficheros nuevos, en unos 5 s. El
  barrido de la actualización (18 llamadas × 2) tarda 1,4 s.
- **Tiempo:**
  - plan desde antes de las 15:55 (hora local);
  - aprobación a las 16:15;
  - verificación de la ruta, de 16:15 a 16:16;
  - primer commit a las 16:17;
  - implementación hasta las 16:40;
  - versiones incorrectas, de 16:36 a 16:40;
  - publicación real, de 16:40 a 16:45;
  - revisión propia y correcciones, de 16:47 a 17:02.

  La apertura del PR y la N3 constan en su cuerpo.

**Diferencias con la documentación y hallazgos**

- **La documentación de issue-dependencies no dice qué issue devuelven** el `POST` y el `DELETE`:
  es el bloqueado. Tampoco da la forma del 422, que solo trae `message`.
- **GitHub guarda el cuerpo tal como llega, CRLF incluido**: quien busque la marca anclada al
  final de la línea tiene que pasar antes a LF.
- **2.4 decía «Milestone «Hito N — título»»**, pero el `titulo` del YAML ya empieza así (P4).
- **La revisión a la contra del plan** encontró, entre otros:
  - escribir sobre una lectura de minutos antes, que podía deshacer un `en-curso`;
  - una prueba con un número de issue como `issue_id`, que podía escribir fuera del repo de
    prueba;
  - que el listado de bloqueantes tenía que incluir los cerrados;
  - que el CRLF tenía que pasarse a LF antes de buscar la marca.

**Versiones incorrectas**

34. Cada una se aplicó sin commit con un script, se lanzaron los tests de T-08 (y los del
envoltorio y del catálogo) y se deshizo con `git checkout`; el árbol quedó limpio.
- Una no hizo fallar su test a la primera: la del CRLF. El test se endureció (T-08-D17) y después
  falló.
- Después de las correcciones de la revisión, se lanzaron otra vez las 34 sobre el código final; la
  tabla da esa segunda pasada.
- Como el script deshace con `git checkout -- src`, se lanza siempre con las correcciones ya en un
  commit.

| Versión incorrecta | Tests que fallaron |
| --- | --- |
| Huella sin la parte de las etiquetas | 12, entre ellos `test_modo_de_publicar_se_quita` |
| Contenido comparado con la marca dentro | 13 |
| Issues buscados por título | 7 |
| `GET issues` sin `state=all` | 4 |
| Los PR sin filtrar | 1 |
| `get` en vez de `get_all` | 2, entre ellos el de más de 100 issues |
| Marcas repetidas comprobadas tras crear las etiquetas | 2 |
| Dependencia con el número en vez del id | 89 |
| Relaciones comparadas por número / se quitan todas las que sobran | 1 / 1: `test_relaciones_ajenas_no_se_tocan` |
| Dependencias escritas junto a cada issue | 3, entre ellos la dependencia hacia delante |
| Relaciones de publicar = solo las de las tareas del YAML | 1 |
| Dependencias solo con la huella distinta | 18, entre ellos los barridos de fallos |
| `PATCH` sin releer el issue | 6 |
| Issue cerrado tratado como abierto | 3 |
| Se quita cualquier `modo:*` / sin deducir, un `modo:*` se quita / no se quita el de publicar | 4 / 4 / 2 |
| Choque de modo: se añade igual | 1 |
| Cuerpo reescrito aunque su parte no cambie / aviso de cuerpo reescrito siempre | 2 / 8 |
| Marca sin anclar a la línea | 3 |
| CRLF sin pasar a LF | En la primera pasada, 0; con el test endurecido, 3 |
| Etiquetas comparadas con mayúsculas / milestones sin `state=all` | 1 / 1 |
| `--seco` que escribe / sin la precondición / sin comprobar los límites | 3 / 2 / 3 |
| Sin pausa / pausa antes de la primera escritura / pausa en los GET | 1 / 4 / 3 |
| Sale con 0 tras un fallo / JSON con `ensure_ascii` | 2 / 1 |
| Etiqueta de área sin límite en el catálogo | 2 |

**Revisión**

- `/code-review` alto sobre la rama, antes de la N3: 10 hallazgos, clasificados antes de tocar
  nada.
- **Corregidos**, cada uno con un test que falla con el código de antes (9 tests nuevos, los 9
  comprobados contra el commit anterior a las correcciones):
  - una `critica` o un `area:*` de más se quedaban cuando la huella deducía las etiquetas de antes,
    y se quitaban cuando no; ahora se quitan siempre, porque son de publicar;
  - un issue cerrado durante la publicación (`issue-cambiado`) recibía igual sus dependencias;
  - un `ForbiddenRequest` del envoltorio (un `next` fuera de api.github.com) salía como una
    traza, sin informe;
  - un bug que citara el cuerpo de un issue dentro de un bloque de código se llevaba su marca: o
    paraba todo con `marca-repetida`, o se quedaba el issue;
  - con la marca ilegible, el título se reescribía sin aviso, y el cuerpo sí avisaba;
  - un 4xx en una escritura se presentaba como «resultado desconocido»;
  - `_stop` no se usaba;
  - el modo seco tenía su propio camino para el informe, que podía separarse del real.

  Ahora hay un solo `_apply`, cuyo `_send` no llama a GitHub en seco.
- **Corregido en la especificación:** el texto de 2.4 decía que las dependencias se sincronizan
  «entre los issues» con marca, también los de tareas borradas. Se podía leer que el issue de una
  tarea borrada también se sincroniza, y no se hace: «no se toca» (P3). El texto lo aclara.
- **Sin corregir:**
  - la marca no tiene que ser la última línea: Pedro escribe sus notas al final del cuerpo, y
    pasaría a crearse un issue duplicado;
  - en un choque de modo, la huella guarda el modo del YAML. Si Pedro cambiara después su
    etiqueta justo por esa y el YAML quitara el modo, publicar la quitaría. Es la contrapartida
    elegida en el plan: con la huella de las etiquetas que se ponen, la orden no convergería y
    escribiría en cada ejecución.

**Pendiente**

- **Para Pedro, tras fusionar:**
  - publicar el hito 0 en `pdromer0/menairos` con `uv run menairos spec publicar`, con `--seco`
    delante (el de arriba es el de esta rama);
  - cerrar los issues de T-01 a T-08 con un enlace a su PR (§0). `spec publicar` nunca cierra
    nada.
- **En menairos-prueba quedan:**
  - los issues #4 a #7 del ejemplo, abiertos;
  - el milestone #1;
  - las 12 etiquetas.

  Pedro puede cerrarlos cuando quiera. Si se publicara otra vez el ejemplo, no se duplicaría nada.
- **Para T-09:** unificar la plantilla de issue «Tarea» con el cuerpo generado (`abiertas.md`;
  cerrado en T-09, T-09-D2).
- **Para T-19:** el `desfase` puede reutilizar `task_issues` (la marca y la huella).
- **Sin probar en real**, para no crear etiquetas que no se pueden borrar:
  - los límites de longitud de GitHub (50, 256 y 65 536), que salen de su documentación y de sus
    mensajes de error;
  - asignar un milestone cerrado a un issue nuevo.
- **Al reescribir un cuerpo**, las casillas marcadas a mano se pierden; el aviso `cuerpo-reescrito`
  lo dice.
- **El grep de los nombres de los proyectos anteriores:** lo lanza Pedro o el chat. Esta sesión no
  los conoce y no escribió ninguno.

**Corrección tras la auditoría** (2026-11-27, rama `fix/h0-spec-publicar-cuerpo`; T-08-D22 a D27)

- **El cuerpo nombra las dependencias solo por id** (`T-02, T-03`). Con el título, renombrar una
  tarea reescribía el cuerpo de las que dependen de ella y borraba sus casillas marcadas.
- **La marca lleva el modo en claro** (`… hito=0 modo=didactico huella=… -->`): es el modo de la
  tarea si el issue lo lleva cuando se escribe la marca.
  - Sustituye a «las etiquetas de la vez anterior, deducidas de la huella» (arriba), que fallaba
    cuando el área vieja ya no estaba en ningún sitio.
  - Deja de valer el segundo «Sin corregir», porque en un choque la marca ya no reclama el modo.
  - La parte de etiquetas de la huella se queda (P1).
- **Prueba real**, con el código final y la CLI:

  | Ejecución | Resultado |
  | --- | --- |
  | `--seco` en menairos-prueba | 3 cuerpos que cambiar (T-02 a T-04) y 0 avisos |
  | 1.ª | 3 `PATCH` solo con `body`, 0 avisos, 14 s. T-01 no se toca: su marca no cambia |
  | 2.ª | **0** escrituras, 7 s |
  | `--seco` en `pdromer0/menairos` | 91 escrituras y 0 avisos; la salida legible, la de arriba |

  Las huellas del test de valor fijo pasan a ser estas: T-02 `…8322ddfaa2e11a4c…`, T-03
  `…c8747acd4eb1cfa4…` (con `modo=didactico`) y T-04 `…690b9f7ba2acfcc0…`. La de T-01 no cambia.
- **Tests:** 808 en el repo, 19 más que antes. Hay 12 versiones incorrectas, y todas hacen
  fallar algún test, también sobre el código final.
- **Revisión:**
  - **del plan, a la contra:** 15 hallazgos, cribados en una tabla;
  - **`/code-review` alto:** 9 hallazgos. Se corrigieron 2 (el cuerpo, formado en un solo sitio, y
    una ayuda de los tests) y se aclaró 2.4. Se aceptaron sin código las marcas viejas, que solo
    hay en menairos-prueba, y la reescritura única de los cuerpos con dependencias.
- **Pendiente:** cambiar el texto fijo del cuerpo (T-09) reescribe todos los cuerpos abiertos
  (`abiertas.md`; cerrado en T-09, que no cambia el cuerpo: T-09-D2).

### T-09 — Plantillas de documentos y sustitución `{{…}}`

*Hecha el 2026-11-27, en local (WSL2), con Claude Code (Opus 5.5, modo plan y después auto), a
partir del issue #17 y de un encargo del chat. Tarea no crítica: plan corto, sin revisión a la
contra. Pedro aprobó P1–P5 con la recomendación.*

**Qué se hizo**

- Las plantillas de 3.2 están en `src/menairos/plantillas/docs/`, dentro del paquete:
  - los documentos `producto.md`, `diseno.md`, `hitos.md`, `hito-N.md`, `abiertas.md`, `adr.md`,
    `anexo-tarea.md`, `revision-hito-N.md` e `inventario-mvp.md`;
  - los YAML `hito-N.tareas.yaml` y `decisiones-tarea.yaml`;
  - las copias exactas de la plantilla de PR y de las de issue (con `config.yml`).
- `menairos.templates` (`read`, `values`, `fill` y `render`) hace la sustitución `{{clave}}`, con
  las reglas de 3.2.
- `.github/ISSUE_TEMPLATE/tarea.md` tiene ahora las secciones del cuerpo de `spec publicar`. El
  cuerpo generado, `task_issues.py` y las huellas no cambian.
- `hito-0.md` 1.3, 3.2 y 3.3 y `diseno.md` («Plantillas») dicen dónde viven las plantillas. Se cierran dos
  puntos de `abiertas.md`.

**Decisiones del diff** (registro: `hito-0/decisiones/T-09.yaml`, de T-09-D1 a D8)

- D1, las plantillas dentro del paquete. D2, manda el cuerpo de `spec publicar`: la huella de
  T-09, calculada desde el YAML, es la de la marca del issue #17.
- D3, valores de `menairos.toml` y de una lista cerrada de claves de quien llama, textos o
  enteros. D4, un `{{` literal se escribe `\{{` (Handlebars). D5, en YAML, un texto va entre
  comillas dobles y se escapa.
- D6, encabezados sin número, `config.yml` y `diseno.md` alineado con 3.2. D7 (agente):
  `check-yaml` no mira `hito-N.tareas.yaml`, que no es YAML sin rellenar. D8 (agente, de la
  revisión): ni caracteres de control ni textos YAML fuera de comillas.

**Medidas**

- 16 plantillas: 11 documentos, la de PR, las 3 de issue y `config.yml`. `templates.py` tiene
  232 líneas; `test_plantillas.py`, 547 líneas con 156 tests, uno de ellos lento (el wheel).
- El esqueleto da exactamente E02, E10 y E12 (con el hito 0 y con el 3). Con el contenido mínimo
  (la tarea de ejemplo descomentada, una ✅ con su orden y un ADR de stack desde `adr.md`) pasa
  sin errores ni avisos.

**Versiones incorrectas**

Las ocho del plan fallan en su test:
1. un hueco desconocido que se deja tal cual;
2. `True` aceptado como número;
3. `if not value`, que rechaza el hito 0;
4. el YAML sin escapar;
5. la sustitución en bucle;
6. un `- ✅` dentro del comentario de «Validación funcional»: E10 lo cuenta, porque no salta los
   comentarios HTML;
7. un encabezado cambiado;
8. `## Datos` cambiado en `tarea.md`.

**Revisión**

- **`/code-review`:** 10 hallazgos. Se corrigieron 8:
  - el YAML con caracteres que no admite (`\x7f`, `\x9f`, sustitutos sueltos): ahora un valor con
    caracteres de control es un error;
  - un texto en un hueco YAML sin comillas (`hito: {{hito.numero}}` con `"1 # x"` cargaba 1):
    ahora solo admite enteros, y el comentario de `decisiones-tarea.yaml` ya no lleva un texto;
  - los caracteres invisibles de este anexo;
  - §3.3, que todavía ponía las plantillas de issue y de PR en `base`;
  - la exclusión de `check-yaml`, limitada a `hito-N.tareas.yaml`;
  - las referencias de T-06 y T-08 a puntos de `abiertas.md` ya cerrados;
  - el recuento de líneas, que ya no es cuadrático.

  No se corrigieron 2:
  - `_NOT_BLANK`, repetido de `schemas.py`, que no se toca en esta tarea;
  - que `markdown.parse` no salte los comentarios HTML, que va a Pendiente.

  Las correcciones suman menos de 100 líneas de `src/`, así que no hubo segunda revisión.
- Se repitió la lección de T-06: los escapes de U+FEFF y U+2028 acabaron escritos como los
  caracteres, en `templates.py`, en los tests y en este anexo. U+2028 es de la categoría Zl, que la
  búsqueda no miraba; ahora busca también Zl y Zp.

**Pendiente**

- T-15 (`spec nuevo`) decide dónde se escribe cada plantilla y qué valores pasa.
- **Para Pedro:** `spec validar` no salta los comentarios HTML. Si alguien deja comentado un
  `- ✅ …` en «Validación funcional», o un `###` en `abiertas.md`, E10 lo cuenta como comprobación
  y E11 como punto. Las plantillas evitan esas líneas en sus comentarios; arreglarlo en
  `markdown.parse` cambia E10 y E11, y queda para una tarea de `spec validar` (por ejemplo T-18).
- No se migran los documentos del propio Menairos a las plantillas (decisión del encargo).

### T-10 — Plantillas base y python-uv, manifiesto y composición

*Hecha el 2026-11-27, en local (WSL2), con Claude Code (Opus 5.5, modo plan y después auto), a
partir del issue #18 y de un encargo del chat. Tarea crítica: plan revisado a la contra por un
subagente (15 hallazgos, criba en el plan) y en el chat; Pedro aprobó P1–P8 con la recomendación
y añadió la prueba de faltas de la N3 de Menairos.*

**Qué se hizo**

- `base` y `python-uv` en `src/menairos/plantillas/stacks/`: `plantilla.toml` (validado por
  `esquemas/plantilla.schema.json`) y ficheros con el sufijo `.plantilla`.
- `menairos.stacks`: carga y ordena las plantillas (`requiere` y `stack.plantillas`), compone en
  memoria con cuatro reglas de fusión (`.gitignore`, pre-commit, CI con marcador y `AGENTS.md`),
  genera `.claude/settings.json` y `scripts/stack/plantillas.txt`, y da el `Contract`.
- Scripts del contrato: `n1.sh` reparte las rutas de tests por propiedad, `n2.sh` sella con la
  huella del árbol (índice temporal y `git write-tree`) y `n3.sh` ejecuta las partes de cada
  plantilla. Menairos los usa ya.
- E13 en `spec validar`. §3.3 reescrita; 1.3, 2.3, 2.5 y 5.5, `diseno.md` («Plantillas», «Stack» y «Calidad»),
  `AGENTS.md` y un punto nuevo en `abiertas.md`.

**Decisiones del diff** (registro: `hito-0/decisiones/T-10.yaml`, de T-10-D1 a D13)

- D1: Menairos adopta los scripts compuestos; la equivalencia admite dos diferencias. D2: la N3
  generada no valida la especificación. D3: el contrato sirve para varias tecnologías. D4: los
  ajustes, iguales en los tres modos en el H0.
- D5–D11: solo `base` es un error, gitleaks v8.30.1, CI fusionable, el sufijo, `{{paquete}}`, las
  rutas de tests y E13 por lista. D12 (agente): `if`/`then`/`else` en el esquema. D13 (agente):
  los mensajes de las comprobaciones.

**Medidas**

- Versiones (2026-11-27, PyPI, `git ls-remote` y `--version`): ruff 0.17.6, pyright 1.1.414,
  pytest 9.2.0, pytest-timeout 2.4.0, pre-commit 4.7.0, uv 0.13.10, pre-commit-hooks v6.0.0 y
  gitleaks v8.30.1 (la única nueva). Las acciones conservan los SHA de T-02.
- `stacks.py` tiene 767 líneas. Hay 154 tests nuevos (111 de composición y contrato, 41 de los
  scripts y 2 lentos); el del proyecto generado tarda unos 5 s con la caché de uv.
- Mensajes comprobados provocando cada falta en un proyecto generado:

  | Falta | Mensaje |
  | --- | --- |
  | Formato | `hook id: ruff-format` |
  | Tipos | `hook id: pyright` |
  | Clave `ghp_` inventada | `leaks found` (`github-pat`) |
  | Test que falla | `1 failed` |
- **La N3 nueva de Menairos no da un verde falso** (añadido de Pedro). Una falta de cada tipo en
  el repo, deshecha después, y en todas `scripts/n3.sh` salió con 1 y nombró el paso:

  | Falta | Paso que falló |
  | --- | --- |
  | Mal formato | `ruff format --check`, con el fichero |
  | Error de tipos | `pyright`, con la línea |
  | Test que falla | `pytest`, con el test |
  | Punto sin justificación | `spec` (E11) y `pytest`, por `test_el_propio_repo_valida` |

**Versiones incorrectas**

Las 22 del plan fallan en su test; un script aplica cada una, ejecuta su test y la deshace.
Entre ellas: la N1 que para en la primera parte, el `GIT_INDEX_FILE` solo en `git add`, el
marcador que queda, una línea más en un script de Menairos y un fichero oculto fuera del wheel.

**Revisión**

- **`/code-review` (alto):** 10 hallazgos. Se corrigieron 6:
  - un nombre propio en el `CLAUDE.md` de `base`;
  - las rutas relativas, que por un enlace simbólico salían del repo (reproducido, con test);
  - toda plantilla de lenguaje requiere `base`;
  - `plantillas.txt` sin una plantilla del stack es un error;
  - dos limpiezas.

  No se corrigieron 4: `git push *` permitido (decisión de T-02, y el ruleset es la primera
  barrera); bash 4 y el `realpath` de GNU (el entorno es WSL2 o Linux); `--frozen` sin `uv.lock`
  (el `uv sync` es de T-11); y `contract()` relee las plantillas en cada llamada (milisegundos).
  Menos de 100 líneas de `src/`, sin segunda revisión.

**Pendiente**

- T-11: escribir sin sobrescribir, con el bit de ejecución, y `uv sync` antes del primer commit.
  T-13: provocar las comprobaciones por `salta`. T-20: `Stop` lanza `scripts/n2.sh` y
  `PostToolUse` usa `Contract.format_command`. T-22: la orden de `tests_commands`.
- **Para Pedro:** los scripts necesitan bash 4 y el `realpath` de GNU: no van en un macOS de serie.

### T-11 — `menairos entorno`: capas local y repo

*Hecha el 2026-11-27, en local (WSL2), con Claude Code (Opus 5.5, modo plan y después auto), a
partir del issue #19 y de un encargo del chat. Tarea delicada, no crítica: plan corto, sin revisión
a la contra; Pedro aprobó P1–P6 con la recomendación.*

**Qué se hizo**

- `menairos.environment` (paquete: `core`, `local` y `repo`): pasos con los cuatro estados de 3.4,
  el informe por capas y el protocolo `System`, que los tests sustituyen por un doble.
- **Capa local**, que solo lee: ruta, herramientas y versiones de los manifiestos, sesión de `gh`,
  `codex` si algún revisor lo es y `.wslconfig`.
- **Capa repo**: la composición de T-10 sin sobrescribir nunca, `git init -b main`, `uv sync`,
  `pre-commit install` y el primer commit, sin push. Para en el primer paso que no queda en verde.
- `menairos entorno [local|repo] [--comprobar] [--json] [--raiz RUTA]`. §3.4 corregida y un punto
  nuevo en `abiertas.md` (bash 4 y el `realpath` de GNU).

**Decisiones del diff** (registro: `hito-0/decisiones/T-11.yaml`, de T-11-D1 a D10)

- D1: lo que prepara cada plantilla de lenguaje va en una tabla del código. D2: `pre-commit
  install`, en la capa repo. D3: el primer commit lleva todo (`git add -A`), y nunca con
  conflictos. D4: con `--comprobar`, lo que se haría es `manual`. D5: sin capa, repo solo tras una
  local en verde. D6: cualquier `/mnt/<letra>/`. D7: lo que interpreta el plan.
- D8 (agente): un paquete en vez de un módulo de 880 líneas. D9 (agente): el bit que falta se pone;
  un enlace en el camino es un conflicto; la identidad, con `git var`. D10 (agente): git con
  `LC_ALL=C` y la orden de `core.hooksPath` con `--show-origin`.

**Medidas**

- `environment` tiene 931 líneas en cuatro ficheros. Hay 90 tests nuevos (42 de local, 33 de repo
  y 15 de la CLI); git es el real en `tmp_path`, sin la configuración de la máquina.
- Comprobado con las herramientas: `uv sync --check` no escribe; con un `uv.lock` desfasado,
  `--check --locked` sale con 1 y `uv sync --locked` falla sin tocarlo (`uv lock --check` lo
  distingue). `pre-commit install` no instala con `core.hooksPath`, y su hook lleva la marca
  `# File generated by pre-commit`. `git var` sin identidad sale con 128.
- **Prueba real** (una vez, en esta máquina):

  | Orden | Resultado | Tiempo |
  | --- | --- | --- |
  | `entorno local` en Menairos | todo `ok`, también `.wslconfig` | 1,8 s |
  | `entorno repo` en un proyecto nuevo en `/tmp` | 5 pasos `hecho`: 17 ficheros, `uv.lock`, hook y un commit de 19 ficheros, sin remoto | 5,4 s |
  | `scripts/n3.sh` del proyecto nuevo | verde: formato, lint, tipos y tests | 2,9 s |
  | `entorno repo` otra vez | los 5 pasos, `ok` | 0,2 s |
  | `entorno --comprobar` en Menairos | 10 conflictos listados, nada escrito | — |

  El primer commit tardó poco porque gitleaks ya estaba compilado en la caché de pre-commit.

**Versiones incorrectas**

Las 18 del plan (la 13, en sus dos sentidos) fallan en su test; un script aplica cada una, ejecuta
su test y la deshace. Entre ellas: escribir sobre un fichero distinto, un `git init` con
`--comprobar`, versiones comparadas como texto, `3.140` por `3.14`, solo `/mnt/c`, un commit con
conflictos o con historia, un push, un enlace seguido y la barrera quitada.

**Revisión**

- **`/code-review` (alto):** 10 hallazgos. Se corrigieron 9:
  - la orden de `core.hooksPath` no quitaba un valor global;
  - un `--version` que falla daba `ok` sin versión mínima;
  - un fallo de `rev-parse` que no es «no es un repo» llevaba a `git init`;
  - `RealSystem` pasaba `GIT_DIR` y compañía;
  - `%USERPROFILE%` en la página de códigos OEM;
  - un `OSError` salía como traceback;
  - `python` sin uv era `error`;
  - la raíz del JSON no estaba resuelta;
  - el entorno de gh, en dos copias.

  No se corrigió uno: `stacks.resolve` corre tres veces (milisegundos).
- **Segunda revisión ligera** (unas 100 líneas de `src/`): con git en español, «not a git
  repository» no casaba y un proyecto nuevo no arrancaba. Se corrigió con `LC_ALL=C` en los git,
  junto con la orden exacta de `core.hooksPath` (`--show-origin`) y el aviso del bit. Tras las
  correcciones, la prueba real se repitió en una carpeta nueva y quedó igual de verde.

**Pendiente**

- T-12: las capas github y nube sobre los mismos pasos; el «repo existe en GitHub pero no en local,
  y al revés» de 3.7. T-14: `/preparar-entorno` lee `--json` y resuelve los conflictos con Pedro.
- Cuando llegue una segunda plantilla de lenguaje, la tabla de D1 pasa al manifiesto.

### T-12 — `menairos entorno`: capas GitHub y nube, y `--comprobar`

*Hecha el 2026-11-29, en local (WSL2), con Claude Code (Opus 5.5, modo plan y después auto), a
partir del issue #20 y de un encargo del chat. Tarea crítica: el plan pasó por una revisión a la
contra (22 hallazgos) y por el chat. Pedro aprobó P1 y P3–P13 con la recomendación, P2 con la
alternativa y, durante la prueba real, P14 y P15.*

**Qué se hizo**

- **Capa github** (`github_layer`, `github_settings` y `github_ruleset`): raíz, sesión, repo,
  `origin` y `main`; después, los ajustes de 1.2. El repo se crea con `POST /user/repos`, y `main`
  solo se sube a un repo vacío y con `menairos entorno github`.
- **Capa nube** (`cloud`) y `scripts/entorno-nube.sh`, que entra en la composición.
- **`--comprobar`:** cliente de solo lectura, barrera para git y el disco, y pasos no verificables.
- El test de equivalencia compara en los dos sentidos con los ajustes reales de Menairos, leídos
  una vez y guardados sin metadatos. Cambian 3.3 a 3.5, `diseno.md` («Entornos»), `abiertas.md` y lecciones.

**Decisiones del diff** (registro: `hito-0/decisiones/T-12.yaml`, de T-12-D1 a D21)

- D1 a D14: P1–P14, en orden; D15 y D16: el encargo y el resto del plan; D21: P15.
- D17 a D20 (agente): el ruleset en su módulo; lo que `--comprobar` no puede saber en un repo
  privado; `menairos.toml` y la orden del commit antes de publicar; y un push sin etiquetas,
  submódulos, askpass ni usuario ajeno.

**Medidas**

- El paquete `environment` tiene 2316 líneas (ningún módulo nuevo pasa de 600). Los cinco ficheros
  de tests nuevos suman 273 tests.
- **Prueba real** en `menairos-prueba`. Su PR #8 trajo el CI: `ci` corrió en el propio PR con el
  ruleset ya activo, y Pedro lo fusionó.

  | Orden | Resultado |
  | --- | --- |
  | `entorno github --comprobar` | 7 pasos pendientes; los ajustes, idénticos antes y después |
  | `entorno`, 1.ª vez | 5 ajustes `hecho` y un error falso en «PR de forks» (P14) |
  | `entorno`, 2.ª vez | todo en `ok`, salvo CodeQL: `main` aún no tenía código |
  | `entorno`, tras fusionar el PR | activa CodeQL, que termina en unos 45 s (`actions` y `python`) |
  | `--comprobar`, `entorno` y `--comprobar` | salida 0 las tres: 29 `ok`, ningún `hecho` y 3 no verificables; los dos `--comprobar`, idénticos, y los ajustes, sin cambios. Repetido con el código final: 20, 14 y 16 s |

- **En `pdromer0/menairos`, solo `--comprobar`**, también con el código final:

  | Capa | Resultado |
  | --- | --- |
  | local | los 9 pasos, en `ok` |
  | repo | `manual`: 10 conflictos conocidos, y falta el script |
  | github | los 14 pasos verificables, en `ok` y sin avisos; la App, `manual` no verificable |
  | nube | `manual`: falta `scripts/entorno-nube.sh` |

  Sale con 1, como se esperaba, y no cambia ningún ajuste.
- Las órdenes del script terminan con 0 en local, también al repetirlas, en carpetas temporales.

**Diferencias con la documentación**

- `PUT …/fork-pr-contributor-approval` guarda el cambio, pero la lectura inmediata puede dar el
  valor anterior (P14). `PATCH …/default-setup` funciona sin `languages`.

**Versiones incorrectas**

Las 38 del plan, las de P14 y P15 y las de las dos revisiones fallan en su test: 93 variantes,
todas ejecutadas con el código final, antes de fusionar T-21 (que no toca los módulos que cambian).

**Revisión**

- **`/code-review` (alto):** 10 hallazgos. Se corrigieron 6 y, en parte, el de git esperando una
  contraseña (no en SSH). El de las relecturas al publicar fue P15. No se corrigieron un 404
  documentado de Dependabot ni las comillas simples en el script (`abiertas.md`).
- **Segunda revisión (medio), sobre las correcciones:** 10 hallazgos, 6 corregidos: un 404 también
  se relee, los secretos a medias en un repo privado, `uv lock`, ocultar credenciales, el askpass solo
  en el push y el usuario de `origin`. Quedan sin cambiar SSH, una fusión a medias (lo dice git), la
  rama por defecto en otra ejecución y las esperas de P14.

**Pendiente**

- **Pedro:** probar el script en la nube (o en T-22) y elegir el repo de T-27 (`abiertas.md`).
- Crear el repo, el primer push y P15 solo se han probado con el doble. Las relecturas tras escribir
  no hicieron falta en GitHub después de añadirlas. El push por SSH puede pedir la clave.
- T-13 lee el ruleset con `ruleset_differences`; T-14 sigue el nuevo orden de 3.5.

### T-21 — `menairos decisiones validar`

*Hecha el 2026-11-29, en local (WSL2), con Claude Code (Sonnet 5.5, modo plan y después auto), a
partir del issue #29 y de un encargo del chat. Tarea normal y sencilla: plan corto, sin revisión a
la contra; Pedro aprobó el plan con las cinco recomendaciones (P1–P5).*

**Qué se hizo**

- `menairos.decision_validation`: `validate_decisions(raíz, hito, tareas)` y su informe, con las
  cuentas por fichero y en total.
- `menairos decisiones validar [T-xx …] [--hito N] [--json] [--raiz RUTA]`, con la salida y los
  códigos de `spec validar`. Los ids de tarea se validan con el patrón del propio esquema.
- Errores D01 (lectura y esquema), D02 (`check_decisions`), D03 (el nombre del fichero es su
  tarea) y D04 (la tarea está en el YAML del hito). §5.4 lo cuenta en una viñeta.
- `load_validated` (antes `_load`) pasa a ser pública y la usan las dos órdenes. El test de T-05 que
  valida el repo llama a la orden nueva, por hito: ahora comprueba también D03 y D04.

**Decisiones del diff** (registro: `hito-0/decisiones/T-21.yaml`, de T-21-D1 a D9)

- D1 a D7 (plan): la orden, las reglas D03 y D04, el resumen, un YAML de tareas inservible como
  fallo de uso, el fichero pedido que falta como D01, qué cuenta como «todos» y la función
  compartida.
- D8 (agente): los errores salen agrupados por fichero. D9 (agente): el JSON lleva `comprobados`.

**Medidas**

- El módulo tiene 189 líneas y la CLI crece 125. Hay 50 tests nuevos en
  `tests/test_decisiones_validar.py`; uno de T-06 cambia, porque el mensaje de «orden no válida»
  lista ahora `decisiones`.
- Valores a mano: un fichero de cuatro decisiones (dos de Pedro, dos del agente; marcadas, D1
  difícil, D3 de impacto alto y D4 difícil) da 2, 2 y 3 marcadas; con un segundo fichero de una
  decisión de Pedro marcada, el total es 5, 3, 2 y 4.
- En el repo: 7 ficheros, 119 decisiones (89 de Pedro, 30 del agente, 17 marcadas) y ningún error.

**Versiones incorrectas**

Las ocho del plan fallan en su test; un script aplica cada una, ejecuta el test y la deshace:
contar `decidido_por` al revés, marcar solo por `dificil` o solo por `alto`, saltarse D03, D04 o
`check_decisions`, validar todos los ficheros con tareas pedidas, salir con 0 con errores y dejar
fuera del resumen los ficheros con errores de coherencia.

**Revisión**

- **`/code-review` (medio):** 8 hallazgos. Se corrigieron 3 (unas 30 líneas de `src/`, sin segunda
  revisión):
  - la librería no validaba los ids de tarea y la CLI releía el esquema por cada argumento: ahora
    los dos usan `is_task_id`, con el patrón cacheado;
  - una tarea pedida sin fichero contaba como fichero comprobado;
  - el test del repo, por hito, aprobaba una carpeta vacía: un test exige los ficheros del hito 0.

  No se corrigieron cinco: `hito` dentro del YAML de tareas (es E02 de `spec validar`), `.yml`
  (P4), los ficheros con D02 en el resumen (P5), el código interno `D00` y su mensaje con solo el
  primer error.

**Pendiente**

- T-22: `/implementar` llama a esta orden tras escribir el fichero de la tarea.
- `menairos informe` (hito 5) puede reutilizar el resumen por `decidido_por` y las marcadas.

### T-19 — `menairos contexto`

*Hecha el 2026-11-29, en local (WSL2, en un worktree), con Claude Code (Opus 5.5, modo plan y
después auto), a partir del issue #27 y de un encargo del chat. Tarea delicada por el filtro, no
crítica: plan corto, sin revisión a la contra; Pedro aprobó P1–P8 con su recomendación y añadió que
T-26 compruebe el id de la App.*

**Qué se hizo**

- `menairos.task_context` (`build_context`) y `menairos contexto N [--json] [--raiz RUTA]`, solo con
  `GET`. Los campos, las paradas y los avisos están en 5.3; 5.2 ya no habla del modo del hito.
- `is_trusted` es el único filtro, para el autor del issue, los comentarios y los issues que
  bloquean cuando se busca su marca.
- Se reutilizan la marca y la huella de T-08, con `changed_parts` y `edited_by_hand` nuevas en
  `task_issues`. Pasan a ser públicas `target_problem` y `read_markdown`; `load_required` sale de
  `decisiones validar`. `spec publicar` no cambia.
- El doble de GitHub tiene autores y comentarios.

**Decisiones del diff** (registro: `hito-0/decisiones/T-19.yaml`, de T-19-D1 a D15)

- D1 a D10 (plan): el filtro, el issue ajeno, las dependencias sin título, qué sale al parar, el
  umbral, el modo, el desfase, las demás paradas, la nube y la App.
- D11 a D15 (agente): el YAML se comprueba tras leer el issue, porque el hito sale de la marca (el
  plan decía antes); los errores van primero en el JSON; un texto enlazado vacío es un enlace roto;
  el aviso `dependencias-sin-publicar`; y el hito del YAML tiene que ser el de la marca.

**Comprobado en la documentación**

- **Nube:** `CLAUDE_CODE_REMOTE` es `true` en la VM de la sesión y nunca en local (`env-vars`,
  `hooks` y `cloud-environments`). La sesión de esta tarea, local y con Remote Control, no la tiene.
- **Salida de Bash:** unos 30 000 caracteres si la orden va bien y unos 10 000, sin el centro, si
  falla (`tools-reference`).
- **GitHub:** los comentarios van por id ascendente y `user` puede ser `null`. En la API real,
  `ghost` es `User`, y `dependabot[bot]` y `github-actions[bot]` son `Bot`.
  `menairos-agente` daba 404.

**Prueba real** (solo `GET`, en `pdromer0/menairos`)

| Issue | Resultado |
| --- | --- |
| #27 (T-19, abierto) | Sale con 0, sin desfase ni avisos; #14 y #15 cerrados. 5.3 sale entera: líneas 1146–1208 y 3950 caracteres tras la última edición |
| #22 (T-14, abierto) | Sale con 1 por `dependencias-abiertas` (#21); #20 cerrado. 1817 caracteres de JSON |
| #17 (T-09, cerrado) | Sale con 1 por `issue-cerrado`. 1614 caracteres de JSON |
| #16, solo `read_comments` | 1 comentario válido y 0 ignorados (ningún issue abierto tiene comentarios) |

Los tres primeros salen sin desfase. En #22 y #17, el cuerpo, los comentarios y la especificación
van a `null`. Las partes de título y etiquetas de #27 y #22 coinciden con las de `sha256sum`. No
había comentarios ajenos reales: ese caso solo está probado con el doble.

**Medidas:** el módulo tiene 522 líneas y la CLI crece 118. Hay 143 tests en
`tests/test_contexto.py`, además de los nuevos del doble, la huella y las anclas; uno de T-06 cambia
por la lista de órdenes.

**Versiones incorrectas:** las 15 del plan y 4 de las correcciones (la relación sin mirar el autor,
el repo o el hito, y no comprobar el hito del YAML) fallan en su test; un script aplica cada una, lo
ejecuta y la deshace.

**Revisión** (`/code-review` medio, 10 hallazgos)

- **Corregidos** (unas 60 líneas de `src/`, sin segunda revisión): la relación «blocked by» que
  falta, los motivos que ocultaba un fallo de GitHub, el hito del YAML y el coste cuadrático de los
  rangos. El límite de los textos editados por otros queda escrito en el módulo y en 5.3.
- **Sin corregir:** con un YAML inservible sale con 2 aunque el issue esté cerrado (P7); un aviso
  de edición falso si el YAML ya trae una casilla marcada y se marca otra; y el fichero se lee una
  vez por enlace. Los otros dos están en «Pendiente».

**Pendiente**

- **Pedro:** decidir si `dependencias-sin-publicar` debe parar.
- **`spec publicar`, anterior a T-19:** una marca con miles de cifras en `hito=` hace fallar `int()`,
  y esa orden lee los issues de cualquiera. Arreglarlo cambia qué cuenta como marca.
- El cuerpo publicado aún dice «el del hito»: cambiarlo reescribe el cuerpo de los issues abiertos.
- T-22: ver `CLAUDE_CODE_REMOTE` desde Bash en la nube. T-26: el id de la App (`abiertas.md`).

### T-20 — Hooks en Python (incluido el anti-bucle)

*Hecha el 2026-11-29, en local (WSL2), con Claude Code (Sonnet 5.5, modo plan y después auto), a
partir del issue #28 y de un encargo del chat. Tarea normal y sencilla: plan corto, sin revisión a
la contra; Pedro aprobó el plan con las seis recomendaciones (P1–P6).*

**Qué se hizo**

- `menairos hook session-start | stop | format | anti-bucle` (`src/menairos/hooks/`): JSON por
  stdin, código de salida y JSON por stdout, sin `jq`. Todos son no-op sin `menairos.toml`, y un
  error interno sale con 1, que no bloquea.
- `plugin/hooks/hooks.json` y `run.sh`: sin `menairos` en el `PATH` nada bloquea y `session-start`
  avisa una vez por proyecto. Con una CLI antigua sin `hook` (argparse sale con 2) el puente sale
  con 1: un 2 bloquearía `Stop` y `PreToolUse`.
- `stop` ejecuta `scripts/n2.sh` (no en modo plan) y, en rojo, bloquea una vez. `format` usa
  `Contract.format_command`. El anti-bucle anota en `.cache/menairos/anti-bucle.jsonl`.
- §5.5 y `diseno.md` corregidas (`PostToolUseFailure`, la huella, el puente).

**Formato de Claude Code** (`code.claude.com/docs/en/hooks.md`, `plugins/components.md` y
`plugins/manifest-reference.md`; las citas, de un resumen, se contrastaron con la prueba real)

- Stdin: `session_id`, `cwd`, `permission_mode` (`plan` en modo plan), `hook_event_name`,
  `tool_input.command` / `.file_path`, `stop_hook_active`. Bloqueo de `PreToolUse`:
  `hookSpecificOutput.permissionDecision: "deny"` con `permissionDecisionReason`. Contexto:
  `hookSpecificOutput.additionalContext`. `Stop`: `{"decision": "block", "reason"}`.
- **`PostToolUse` solo corre si la herramienta tuvo éxito**; el fallo de un Bash va a
  `PostToolUseFailure` con `error: "Exit code 1"` (real, no en `tool_response`).
- `statusMessage` («Custom status message to display in spinner while hook runs») está en el
  esquema de 2.1.326; el spinner no se ve en `-p`, así que es lo único que no se vio en pantalla.

**Decisiones del diff** (registro: `hito-0/decisiones/T-20.yaml`, de T-20-D1 a D13)

- D1 a D8 (plan): los cuatro nombres, `PostToolUseFailure`, el puente sin CLI, el bloqueo único de
  `stop`, hito y tarea locales, la racha por sesión y comando, la huella y los no-op.
- D9 a D13 (agente): nombres `on_*`, `git add` cuenta como cambio, umbral 3 con configuración
  rota, los `timeout` y el `statusMessage`.

**Medidas**

- `hooks/` tiene 6 ficheros y unas 480 líneas; `run.sh`, 27. 86 tests nuevos (11 + 5 + 12 + 14 + 30
  + 14); cambia uno de T-06 (la lista de órdenes).
- Valores a mano (script independiente, sus 7 casos coinciden con los tests): con umbral 3, dos
  fallos no bloquean; tres sin cambios, sí; tres con el árbol cambiado, no; un éxito rompe la
  racha; otro comando entre medias, no; con umbral 2, dos fallos bloquean.
- **Prueba real** (`claude -p` 2.1.326, haiku, `--plugin-dir plugin/`, proyecto de prueba con la CLI
  envuelta para volcar cada evento):

  | Hook | Resultado |
  | --- | --- |
  | `session-start` | `additionalContext` con rama, hito y `git status -sb` |
  | `format` | `Write` de `x=1` → el fichero queda `x = 1` |
  | `stop` | corre la N2 (marca creada); con `--permission-mode plan`, no |
  | anti-bucle | `false` tres veces: `Exit code 1`; la cuarta, denegada con el mensaje |
  | sin CLI | las cuatro `false` pasan; aviso en la 1.ª ejecución y no en la 2.ª |

**Versiones incorrectas**

Las 14 del plan (22 variantes) fallan en su test; un script aplica cada una, lanza el test y la
deshace: el árbol sin comparar, el umbral fijo o con `>`, el éxito que no rompe la racha, la racha
sobre todos los comandos, sin sesión, la huella sin ficheros nuevos o con el registro dentro, solo
`PostToolUse`, el deny sin `deny`, un error interno con 2, `stop` en modo plan o bloqueando con
`stop_hook_active`, `format` sin dueña o que rompe, `run.sh` con 1 o que avisa siempre, y el
`hooks.json` sin la clave `hooks` o con un nombre inexistente.

**Revisión**

- **`/code-review` (medio):** 10 hallazgos; se corrigieron 6 (unas 30 líneas de `src/`): el puente con una CLI antigua (exit 2), la huella calculada para eventos que no se
  usan, el recorte del registro (ahora atómico), el umbral ante una configuración rara, la raíz
  subiendo desde `cwd` si Claude entró en una subcarpeta y el YAML ilegible en `session-start`.
- No se corrigieron 4: la racha usa solo la huella tras cada intento (un comando que escribe un
  fichero propio en cada ejecución nunca se bloquea, y editar y revertir cuenta como no cambiar);
  `format` con `menairos.toml` roto sale con 1 en cada edición; `stop` repite la N2 roja en cada
  turno (por diseño: el sello solo guarda lo verde); y el formateador va por `shell=True` con las
  órdenes de los manifiestos, que son nuestras.

**Pendiente**

- T-22: `/implementar` puede suponer los hooks activos; el modo automático (H1) cambiará el mensaje
  del anti-bucle a «escala». T-26: probar los hooks en Actions. Pedro: la orden de instalación del
  aviso (`uv tool install git+https://github.com/pdromer0/menairos`) vale hasta que haya etiqueta.

### T-22 — `/implementar` (manual y didáctico) y `revisor-plan`

*Hecha el 2026-11-29, en local (WSL2), con Claude Code (Opus 5.5, esfuerzo alto, modo plan y después
auto), a partir del issue #30 y de un encargo del chat. Tarea crítica: un subagente con contexto
limpio revisó el plan a la contra (19 hallazgos, con su criba en el PR) y Pedro lo aprobó en el
chat. **#30 sigue abierto:** faltan las pruebas de «Pendiente».*

**Qué se hizo**

- La skill `/implementar` y el subagente `revisor-plan` (5.2 y 5.7). `AGENTS.md` y su plantilla
  tienen el mismo ciclo, sin depender de Claude Code (5.8).
- `menairos contexto`: `--modo` y los campos `modelo`, con la orden que lanza la sesión, y
  `revision` (`menairos.models`). Esfuerzo en `[modelos]` y `complejidad` en las tareas (2.2).
  `task_issues.py` no cambia.
- Tres líneas fijas en las Métricas del PR, `plugin.json` sin `version` y cotas superiores en las
  dependencias.

**Decisiones del diff** (registro: `hito-0/decisiones/T-22.yaml`, de T-22-D1 a D23)

- D1 a D18 (Pedro): las pruebas con T-13 y T-24, los modelos, `complejidad`, la lectura solo con
  `contexto`, el orden anexo–N3–push, la versión y las cotas.
- D19 a D23 (agente): qué CLI usa la skill, el permiso para el push, el esfuerzo por defecto en dos
  sitios, la fase 4 en modo plan y ninguna orden en modo automático.

**Comprobado en la documentación** (`code.claude.com/docs/en/…`, Claude Code 2.1.326)

- **Skills** (`skills`): `$ARGUMENTS` es todo lo escrito; `allowed-tools` dura un turno; al compactar
  quedan los primeros 5000 tokens; y una orden `` !`…` `` que sale con 1 impide cargar la skill, así
  que `contexto` se llama con Bash, con la CLI instalada o como diga `AGENTS.md`.
- **Agentes** (`sub-agents`, `plugins/components`): un plugin no puede fijar `permissionMode` ni
  hooks; el modelo de la llamada gana al del agente, que hereda el modo plan y corre en segundo plano.
- **Modelo y sesión** (`model-config`, `cli-reference`, `remote-control`): los niveles de esfuerzo y
  las opciones de la orden. `/code-review` recuerda el último nivel (`code-review-local`).
- **Actualizaciones** (`plugins/loading`, «Versions and updates»; `plugins/host-marketplace`,
  `plugins/cli-reference` y `cloud-environments`): sin `version`, es el commit del directorio
  instalado, y no se actualiza solo.
  - **Local:** `uv tool install --reinstall git+https://github.com/pdromer0/menairos` y
    `claude plugin update menairos@menairos`, y después `/reload-plugins` o una sesión nueva.
  - **Nube:** el script de entorno instala los dos, pero su resultado se guarda unos 7 días. Para
    renovarlo, se cambia el script (basta un comentario) y se abre una sesión nueva.
- **Límite:** la nube trae herramientas que leen issues y PR (`cloud-environments`). Leer solo con
  `contexto` es una regla del prompt, no un bloqueo. `revisor-plan` tampoco está aislado.

**uv y el lock:** con jsonschema 4.20.0 en el lock, `uv run --frozen` usa esa versión y
`uv tool install` instala la 4.26.0, desde una ruta y desde `git+file` (uv 0.13.10). La orden sin
`--reinstall` también trajo un commit nuevo desde `git+file`. Las dependencias indirectas siguen
sin cota.

**Medidas:** `models.py` tiene 49 líneas, `task_context.py` crece 62 y la CLI, 42. La skill tiene
8531 caracteres (tope, 10 000). Hay 88 tests más (1909). `spec publicar --seco` no haría ninguna
escritura: sus 27 dependencias son las de las 13 tareas abiertas; las otras 18, hasta 45, son de las
15 cerradas, que no toca ni cuenta.

**Prueba de humo** (`claude -p`, clon desechable, solo `GET`): #17 para por `issue-cerrado`; #21, en
didáctico, da los Conceptos antes del plan y, como pedían las notas, no pasa de ahí; y
`revisor-plan` (Opus) cambia un 43 falso por 45, también sin la CLI en el `PATH`. No prueba el ciclo
entero, ni que la skill lance al revisor.

**Versiones incorrectas:** las 21 del plan (58 variantes) y 9 de las correcciones fallan en su test;
un script aplica cada una, ejecuta el test y la deshace.

**Revisión** (`/code-review` alto, 10 hallazgos, clasificados antes de corregir)

- **Corregidos ocho:** la orden de `contexto` y el `--modo` del revisor, la copia atrasada, el
  código 2, las mayúsculas del filtro del PR, la N3 con cambios sin commit, `en-curso` y el test de
  las cotas.
- **Dos, en parte:** la hora ya no se inventa al reanudar, pero con otro plan se conserva la primera;
  y no hay orden en `automatico`, pero sí con `codex`. En `src/menairos/*.py` son 11 líneas
  nuevas y 3 quitadas: sin segunda revisión.

**Pruebas de hecho cuando** (5.10; cerradas el 2026-11-30)

- **T-13, en local y en didáctico:** hecha en WSL2 en modo didáctico (ver su entrada).
- **T-24, en la nube y en manual:** el ciclo entero con la rama del issue: `contexto`, plan de 8
  apartados, N1 por commit, `/code-review`, anexo, una N3 (101 s), push y PR (#46).
- **Cerrado de `abiertas.md`:** `gh` 2.89.0 (vale); `CLAUDE_CODE_REMOTE=true` desde Bash; y el
  script de entorno: CLI en `/usr/local/bin` y plugin `69a21e3d9320` (el de `main`), Python 3.14.6 de
  uv con `releases.astral.sh` permitido, `BASH_DEFAULT_TIMEOUT_MS` y `BASH_MAX_TIMEOUT_MS` a 900 000
  y la N3 dentro del tiempo. **Sigue abierto:** el tiempo máximo en Codex.
- **Hallazgo:** la app de Claude para GitHub tiene que tener acceso de escritura al repo: sin ella,
  la etiqueta `en-curso` y el push daban 403 (T-24-D20), y con ella salieron. Ahora la skill para
  antes de implementar si la etiqueta da 403.

**Pendiente**

- **Pedro, antes:** la CLI y el plugin en local (`--scope user`; el marketplace apunta a una rama
  borrada) y renovar la caché de la nube.
- **Pedro:** decidir si la prueba de humo basta para el cuarto criterio (la siguiente tarea crítica
  es T-25) y cerrar #30; después, T-23. **T-28:** volver a fijar `version`.

### T-13 — Comprobaciones deliberadas automáticas

*Hecha el 2026-11-30, en local (WSL2), con Claude Code (Sonnet 5.5, modo plan y después auto, modo
didáctico), a partir del issue #21. Tarea normal, no crítica: plan sin revisión a la contra; Pedro
aprobó P1–P6 con la recomendación.*

**Qué se hizo**

- `menairos entorno comprobaciones [--json] [--raiz RUTA]`: provoca las seis comprobaciones de los
  manifiestos (3.6). No es una capa: las cuatro no la ejecutan, y `--comprobar` no cambia nada.
- `environment.worktree`: un worktree de `HEAD` en una carpeta temporal, con los objetos nuevos
  aparte. `provocations`: la clave falsa y la tabla de fallos. `deliberate`: las cuatro locales, con
  control, mensaje y limpieza. `remote_checks`: las dos de GitHub, leídas con el cliente de solo
  lectura.
- `System.run` admite `env`, y el doble y `foto_git` (todo `.git`, carpetas incluidas) se amplían.

**Decisiones del diff** (registro: `hito-0/decisiones/T-13.yaml`, de T-13-D1 a D13)

- D1 a D9 (plan): la copia con objetos aparte, `HEAD`, el control, la tabla, las remotas leídas, el
  test lento, la orden y su guarda `MENAIROS_COMPROBACIONES` y el parámetro `env`.
- D10 a D13 (agente): los alternates del repo (un clon `--shared`), un solo aviso con el recuento de
  diferencias del ruleset, la copia vuelta a `HEAD` entre comprobaciones, y una evidencia más
  estricta en la N3.

**Medidas**

- Cuatro módulos nuevos con 753 líneas; la CLI crece 24 y el paquete `environment`, 53 + 19. Hay 84
  tests nuevos en seis ficheros, uno de ellos lento (16 s con la caché caliente).
- **Valores a mano** (calculados): la clave son 40 caracteres (`ghp_` + 36); la entropía de 20 000
  claves al azar va de 3,996 a 5,059 (umbral de gitleaks: 3).
- **Experimento antes de escribir `worktree.py`** (repo de juguete, pre-commit y gitleaks reales):
  con los objetos redirigidos, `.git` queda con el mismo hash, 4 objetos antes y después, y sin
  `.git/worktrees`; el objeto de la clave está en la carpeta temporal. Sin la carpeta de objetos
  creada, git dice «not a git repository».
- **Prueba real** (una vez, en este repo, a las 10:34 UTC): las 7 en verde, con la N3 entera de
  Menairos dentro de la copia, en **2 min 9 s** (566 MB de memoria como máximo). `.git` idéntico
  (hash de ficheros y de carpetas, ningún objeto nuevo, un solo worktree) y ninguna carpeta
  temporal. Solo `GET` a GitHub.

**Versiones incorrectas**

Las del plan, salvo una, y las de las correcciones fallan en su test (las apliqué a mano, cada una
con su test, y las deshice): sin redirigir los objetos, clave constante, mirar solo el código de salida,
sin control, `ok` con la orden en verde, tipos fuera de `src/`, sin limpiar tras una excepción,
clave sin tapar, cliente sin `read_only`, `enforcement` ignorado, excepción `always`, `ci` sin
exigir y sin `reset` entre comprobaciones. **No se mutó** la 2 (escribir en la raíz en vez de en la
copia: la vigilan `cwd != raiz` y la foto de `.git`) ni el separador de `GIT_ALTERNATE_…`, que en Linux
(`os.pathsep`) ya es `:`.

**Revisión**

- **`/code-review` (medio):** 8 hallazgos, clasificados antes de corregir. Se corrigieron 5 (unas 85
  líneas de `src/`, sin segunda revisión): un `git add` ignorado, la limpieza entre comprobaciones,
  los restos de limpieza de un `CopyError`, una clave de poca entropía y el texto de la docstring.
  En parte, 3: la N3 sin control (es el P3; la evidencia pasó a ser más estricta), los alternates
  encadenados (git los sigue: se añadió el test) y las remotas (el texto prometía «su dueño»).
  No se corrigió uno: los mensajes de `_read` ante una carrera improbable.

**Lección del camino:** un commit encadenado con `;` salió con la N1 en rojo (tests sin el doble de
GitHub, que ahora también usan las locales): se enmendó antes de subir. Desde entonces, `&&`.

**Pendiente**

- **CI:** el test lento compila gitleaks la primera vez en un entorno limpio; hay que mirar cuánto
  tarda la N3 del CI con él (límite de 15 minutos).
- T-14: `/preparar-entorno` lanza `menairos entorno comprobaciones` (paso 5 de 3.5). No hay prueba de
  la N3 dentro de la copia en una nube.
- El primer `uv sync --frozen` y el de gitleaks no se midieron en frío.

### T-24 — `menairos informe`

*Hecha el 2026-11-30, en la nube (sesión de Claude Code con Sonnet 5.5, modo plan y después auto), a
partir del issue #32. Tarea normal, no crítica: plan sin revisión a la contra; Pedro aprobó el plan
con las seis recomendaciones (P1–P6). El `en-curso` y el push dieron 403 hasta que Pedro dio acceso
de escritura a la app de Claude; se hicieron después.*

**Qué se hizo**

- `menairos informe N [--json] [--raiz RUTA]` (6.2): escribe `docs/specs/hito-N/informe.md` con las
  cinco secciones. El formato es fijo y es el contrato con T-25 (6.2 lo cuenta ahora).
- `milestone_metrics`: los PR de la rama de cada tarea, por `GET`, con el tiempo, la hora del plan,
  la N3 y las rondas. `milestone_report`: las decisiones marcadas, las ✅ (ejecutadas sin shell),
  el anexo, los módulos y el texto del informe.
- `spec_validation` hace públicas `list_items`, `check_command`, `check_functional_section` y
  `section_checks`: E10 y el informe leen las ✅ con las mismas funciones.
- El doble de GitHub modela los PR y sus reviews, y sin `dueño:` en `head` ignora el filtro.

**Decisiones del diff** (registro: `hito-0/decisiones/T-24.yaml`, de T-24-D1 a D21)

- D1 a D13 (plan): la orden y sus códigos, el formato como contrato, qué llega de GitHub, la
  ejecución de las ✅, los veredictos, los disparadores, las marcas de Pedro, las rondas, el PR de
  cada tarea, las desviaciones, el tiempo y el doble.
- D14 a D19 (agente): el orden (red antes que las ✅), las funciones públicas, regenerar si el YAML
  ya tiene el veredicto, no usar `normalize_body`, el protocolo `CommandRunner` y los códigos I01 e I02.
- D20 y D21 (Pedro, en los ajustes): la skill para si `en-curso` da 403, y cómo se cierra `abiertas.md`.

**Diferencias con el plan**

- La versión incorrecta 7 («no pasar CRLF a LF») no se podía hacer fallar: `markdown.parse` ya
  trocea los CRLF. Se quitó `normalize_body` (D17) y el test de CRLF queda como guarda.
- D8 se midió contra lo que el informe nuevo escribiría, no contra «cualquier veredicto distinto de
  pendiente» (D16): así se puede regenerar tras `cierre --aprobar`.

**Medidas**

- Módulos de 204 y 532 líneas; la CLI crece 183. Hay 112 tests nuevos (`test_informe.py` y
  `test_informe_metricas.py`), 11 en el doble y 1 de la skill; uno de T-06 cambia por la lista de órdenes.
- Valores a mano, comprobados con la prueba real: 32 decisiones marcadas de 213 y 0 de 3 ✅ que
  pasan; 9015 s dan `2:30:15` y 90000 s, `25:00:00`. Con T-24, el hito 0 tiene 234 y 35 marcadas.

**Prueba real** (copia desechable de `docs/`, `GET` a `pdromer0/menairos`)

- `menairos informe 0` sale con 1 por las 3 ✅ (`tests/demo/` y `../menairos-prueba` aún no
  existen: códigos 4, 2 y 4) y escribe el informe: 32 `### T-xx-Dn` con su `Veredicto: pendiente`,
  28 tareas, 16 PR fusionados y 25 bloques del anexo, todos citados. En 18 s.
- Solo T-13 y T-22 traen la hora del plan; T-19 sale «ilegible» (no era UTC) y T-05 enseña su N3 tal
  cual, porque no seguía la plantilla.

**Versiones incorrectas**

Las 12 del plan, salvo la 7, y otras que salieron al escribir los tests (27 en total: 11 de las
métricas, 11 del informe, 3 de la orden y 2 de la revisión) fallan en su test; un script aplica cada
una, lo ejecuta y la deshace. Dos no lo hacían al principio: la rama del PR (el doble nunca devolvía
otra) y el CRLF (código muerto, arriba).

**Revisión** (`/code-review` medio, 6 hallazgos, clasificados antes de corregir)

- **Corregidos** (unas 15 líneas de `src/`, sin segunda revisión): el `OSError` al escribir, que
  daba un traceback tras ejecutar las ✅; un párrafo que empieza en negrita cortaba un bloque del
  anexo (un rótulo es ahora una línea en negrita sola o con un paréntesis); y el test de
  `ForbiddenRequest`.
- **Sin corregir:** el filtro de la N3 deja pasar texto corto que no es una duración (es un filtro
  de seguridad, no un validador); `shlex` en modo POSIX con barras invertidas; y 124 y 127 se leen
  siempre como tiempo y programa que falta.

**Ajustes de la revisión** (de Pedro, para cerrar la prueba en la nube de T-22, #30)

- `abiertas.md` se cierra con lo comprobado (D21), con una lección y el apartado «Pruebas de hecho
  cuando» de T-22; y la skill para si `en-curso` da 403, con su test (D20). #30 lo cierra Pedro.
- **`/code-review` medio de los ajustes** (4 nits): corregidos el aviso de Codex y Actions que se
  perdía en `abiertas.md` y este recorte; sin corregir los otros dos, en «Pendiente».

**Pendiente**

- **T-25:** `cierre --aprobar` lee el formato de 6.2 (`### T-xx-Dn`, `Veredicto:`, `- [ ]`).
- **T-27:** crear `tests/demo/` y el repo de prueba: hasta entonces, las 3 ✅ de `hito-0.md` fallan.
- **Disparadores:** el `disparadores.sh` del método v2 no está en el repo; solo `mutante` tiene su
  disparador escrito y ninguno se evalúa por código (D7). Decidir si hace falta.
- **Métricas:** solo cuentan los PR de la rama del YAML (D10); un `fix/…` posterior sale «sin PR».
- **403:** la skill atribuye cualquier 403 de `en-curso` a la app (D20), y el ciclo de `AGENTS.md`, que
  sigue Codex, aún no para. Llevarlo ahí exige cambiar también la plantilla `base`.

### T-14 — `/preparar-entorno`

*Hecha el 2026-11-30, en local (WSL2), con Claude Code (Sonnet 5.5, modo plan y después auto, modo
manual), a partir del issue #22 y de un encargo del chat. Tarea normal, no crítica: plan sin revisión
a la contra; Pedro aprobó el plan (P1–P7 con la recomendación) y añadió después el paso «App de
Claude» y los ajustes de la prueba real.*

**Qué se hizo**

- La skill `/menairos:preparar-entorno` (3.5): los siete pasos sobre `menairos entorno`, con permiso
  de Pedro antes de escribir en GitHub en cualquier modo, los conflictos uno a uno, las
  comprobaciones deliberadas y el `--seco` delante al publicar. 5647 caracteres (tope, 10 000).
- **Paso manual nuevo «App de Claude»** en la capa nube de la CLI (`cloud.py`), no verificable:
  hallazgo de T-24, sin acceso de la app de Claude al repo la nube da 403 al hacer push y al poner
  etiquetas. Sube a 4 los «pasos que solo puedes comprobar tú». 3.4 y tres lecciones lo cuentan.
- Textos de los pasos manuales corregidos con la prueba real (abajo). Se actualizan 3.4,
  `abiertas.md` (candidato de T-27) y `lecciones.md`.

**Decisiones del diff** (registro: `hito-0/decisiones/T-14.yaml`, de T-14-D1 a D11)

- D1 a D8 (Pedro): P1–P6 del plan, el paso «App de Claude» y los textos tras la prueba real.
- D9 a D11 (agente): `allowed-tools` solo de lectura, la frase del `export` y el rebase sobre T-24.

**Prueba real** (`pdromer0/menairos-demo`, público y desechable; carpeta `~/proyectos/menairos-demo`
con un `menairos.toml` escrito a mano; CLI de la rama y plugin con `--plugin-dir` más `--settings`
con `menairos@menairos` en false; la sesión la lanzó Pedro)

- **Antes:** `entorno --comprobar --json` sobre la carpeta con solo el toml: salida 1, nada escrito;
  repo, github y nube en `manual`, con 14 pasos de github sin ejecutar.
- **Después** (yo, solo lectura): `menairos entorno --comprobar` sale con 0, «todo en verde; 4 pasos
  que solo puedes comprobar tú». Local, repo (18 plantillas iguales, `uv sync`, pre-commit y
  commit `chore: estructura inicial (menairos entorno)`) y github (14 pasos, con CodeQL en `actions` y
  `python`), todos `ok`; en la nube, el script `ok` y los 4 manuales. El árbol de la demo no cambió.
  `entorno comprobaciones` (la 5 de 3.5): las 7 `ok` en 14 s.
- **Tiempos de Pedro: unos 8 minutos en total** para los pasos manuales (GitHub App, app de Claude
  y entorno de la nube), **sin cronometrar por separado**: cabe en los 15 del criterio. Codex no se usó.
- **Lo que vio Pedro y cambió los textos:** (A) la App sin permisos no deja elegir repos: solo
  «Install on your personal account» con lectura de recursos públicos (llegará con T-26); (B) no
  apuntó los nombres de la página de la app de Claude, así que el texto no los afirma y lo dice;
  (C) la red del entorno va en «Custom» con la lista por defecto y `releases.astral.sh`.
- **Discrepancia sin resolver:** Pedro dijo que el script ya traía `export MENAIROS_NUBE=claude` en
  la segunda línea. El `scripts/entorno-nube.sh` de la demo no la tiene (su segunda línea es un
  comentario, que explica que hay que poner ahí el `export`; `git status` limpio). El texto dice ahora
  «tiene que ser…, y si no la trae, añádela» y no «pega tal cual».
- **No se vio, porque la sesión era de Pedro:** lo que respondió la skill paso a paso, ni la salida
  de `claude --plugin-dir … plugin list` ni la ruta de `/menairos:hola`. Lo único comprobado es el
  estado final de la demo. El reemplazo del plugin instalado es lo que dice la documentación
  (`plugins/loading`).

**Medidas**

- `cloud.py` crece 37 líneas (43 añadidas, 6 quitadas) y `github_settings.py` cambia 11; 20 tests nuevos (18 de la skill y 2 de la
  capa nube) y 2144 en total. La CLI instalada pasó de `55420f8` (T-22) a la de `main`, `f7fb060`.

**Versiones incorrectas**

Las 21 que apliqué (17 del plan y 4 de los textos) fallan en su test; un script aplica cada una, la
ejecuta y la deshace. No se mutaron las frases añadidas tras la revisión (la regla del `verificable`
y la cita de `AGENTS.md`); las vigila un `assert` sin comprobarlo con una versión incorrecta.

**Revisión** (`/code-review` medio, 10 hallazgos, clasificados antes de corregir)

- **Corregidos 6**, 24 líneas de `src/` y de la skill, sin segunda revisión: la frase del `export`, la
  regla de dónde para la skill, «cuenta u organización», la cita de `AGENTS.md`, la constante del
  nombre del paso y un test que repetía `preparado`. **En parte 2:** `allowed-tools` (es a propósito;
  se documenta que los avisos de escritura son esperados) y el patrón sin argumentos (solo
  `spec publicar --seco`). **Sin corregir 2:** «Custom» sin aviso (lo vio Pedro, y el test lo fija)
  y el nombre propio en `abiertas.md` (la regla es sobre otros proyectos).

**Lección del camino:** un script de versiones incorrectas con `git checkout` se lanzó con cambios sin
commit y el clasificador lo paró. Antes, leí las etiquetas del issue con `gh` (la regla es solo
`contexto`).

**Pendiente**

- **Pedro:** borrar `pdromer0/menairos-demo` a mano si no se usa en T-27; no queda nada por la API.
- **T-27:** decidir el repo (`abiertas.md`); la demo ya tiene el ruleset, y la especificación de
  `/crear-spec` tiene que estar en `main` antes de crearlo.
- **Criterio 3** (publicar la especificación) solo está probado con el texto y sus tests: la demo no
  tiene especificación. **Criterio 2:** los 8 minutos son un total, sin desglose.
- **Paso 7 y «aprobada»:** hoy lo dice Pedro; lo sustituirá la marca de T-15/T-16.

### T-23 — `/sincronizar` y `mutante`

*Hecha el 2026-11-30, en local (WSL2, un worktree), con Claude Code (Sonnet 5.5, modo plan y después
auto), a partir del issue #31. Tarea normal, no crítica: plan sin revisión a la contra (así lo pidió
Pedro); Pedro lo aprobó y fijó la excepción del `DELETE`. T-15 corría a la vez en otra carpeta.*

**Qué se hizo**

- `menairos sincronizar [PR] [--seco] [--json] [--raiz RUTA]` (5.6, `synchronization.py`): comprueba por
  `GET pulls/N` que el PR está fusionado y solo entonces actualiza `main`, borra la rama local, hace
  `uv sync` si cambian las dependencias, quita `en-curso` y da las tareas desbloqueadas. La skill
  `/sincronizar` lo lanza y cuenta los pasos.
- **Segundo `DELETE` permitido** en `menairos.github` (decisión de Pedro): solo
  `…/issues/N/labels/en-curso`, con `fullmatch`. 2.4 lo dice ahora. `.claude/settings.json` no cambia
  (el agente sigue sin poder lanzar un `DELETE`) y `AGENTS.md` tampoco, como en T-07: su «nunca borrar
  nada por la API» sigue valiendo para el agente; la CLI tiene su excepción escrita en 2.4.
- `mutante`: `plugin/agents/mutante.md`, módulo inactivo, con su disparador (5.7).

**Decisiones del diff** (registro: `hito-0/decisiones/T-23.yaml`, de T-23-D1 a D18)

- D1 a D11 (Pedro, en el plan): el `DELETE`, merged por el PR suelto, «entró» como ascendiente del
  head del PR (la fusión es un squash), el issue por `Closes #N`, `git switch`/`pull --ff-only`,
  `--seco`, `uv sync`, las tareas desbloqueadas, `mutante`, el rebase y la prueba real.
- D12 a D18 (agente): `dependencias` antes que `etiqueta` (es lo único que no se ve en una segunda
  ejecución), el nombre de la rama, los estados y códigos, la constante `IN_PROGRESS`, el doble, los
  tests con git de verdad y el agente.

**Diferencias con el plan y con la especificación**

- 5.6 nombra `uv sync` después de la etiqueta; va antes (D12). Si `uv sync` falla, repetir no lo
  reintenta (`main` ya está al día): el error dice que lo ejecute a mano.
- `abiertas.md` no tenía una entrada de la excepción de «blocked by»; se actualizan 2.4 y este anexo.
- **La copia aislada de un agente sale de la rama por defecto**, no de la sesión que lo lanza (documentación
  de Claude Code, «Configure subagents»): `mutante` empieza con `git switch --detach SHA`. No se ha
  lanzado un subagente real para verlo.

**Medidas**

- `synchronization.py` de 677 líneas; la CLI crece 119. 135 tests nuevos (104 de los pasos, con git de
  verdad; 17 de la orden; 14 del plugin) y 12 del `DELETE` y del doble.
- Valores a mano, ejecutados antes: el patrón del `DELETE` casa 1 de 12 rutas; con el PR #47, la rama
  local es ascendiente del `head.sha` (entró) y no de `origin/main`.

**Prueba real**

- `sincronizar 47 --seco` en este repo: enseña los 6 pasos y 4 tareas desbloqueadas, y que **#22
  (T-14) aún lleva `en-curso`**. Revisados los PR 1 a 8 y 37 a 47 (todos fusionados); no hay ninguno
  abierto ni cerrado sin fusionar, así que ese caso solo está probado con el doble y con el PR de
  esta tarea.
- Un clon desechable de GitHub, con `main` 5 commits atrás: `sincronizar` (PR #43) lo avanza, borra la
  rama (que apuntaba a `02e8822`) y ejecuta `uv sync`; repetirla da todo «sin cambios». Con el PR #41 y
  un commit de más en su rama, la rama se queda con aviso y sale con 0.
- **El `DELETE`** en `pdromer0/menairos-prueba`, con un issue de prueba (#9): 200 con la lista de las
  etiquetas que quedan (vacía), 404 la segunda vez, y rechazado antes de enviar el de otra etiqueta y
  el de la etiqueta del repo. Coincide con el doble. **#9 queda abierto para cerrarlo a mano.**

**Versiones incorrectas**

Las 13 del plan, y otras 15 que salieron al escribir los tests (28 en total), fallan en su test; un
script las aplicaba, ejecutaba sus tests y las deshacía (ninguna se quedó sin detectar).

**Revisión** (`/code-review` medio, 10 hallazgos, clasificados antes de corregir)

- **Corregidos** (unas 25 líneas de `src/`, sin segunda revisión): el mensaje de `uv sync`, el error del
  `git fetch` que se perdía, el nombre exacto de la etiqueta y un validador de número duplicado; y el
  texto de la skill.
- **Sin corregir:** salen todas las tareas desbloqueadas (D8); `AGENTS.md` no cambia (arriba);
  `allowed-tools` sin `uv run` (igual que `/implementar`); dos llamadas repetidas a `git`; y un
  duplicado de issue con la etiqueta en el otro.

**Pendiente**

- **#22 y otros issues de tareas ya fusionadas** pueden llevar todavía `en-curso`: `sincronizar N` lo
  quita al lanzarlo (sin hacerlo aquí: no era el encargo).
- **Caso real de PR abierto:** probar `sincronizar` con el PR de esta tarea mientras esté abierto
  (debe parar con `pr-sin-fusionar`).
- **`mutante`:** la prueba real del agente (la copia aislada y su `switch --detach`) se hará al activar
  el módulo.
- **Otros stacks:** solo `python-uv` tiene paso de dependencias (D7).

**Corrección posterior** (`fix/sincronizar-closes`, `Refs #31`, sin issue propio): `closing_issue()` no
reconocía `## Closes #N`, que es como queda nuestra plantilla del PR con el número puesto; con el #46
dio `sin-issue` y no quitó `en-curso` del #32. Ahora acepta un encabezado de Markdown (de `#` a
`######`) delante de `Closes #N`, y nada más.

### T-15 — `/crear-spec` (lluvia de ideas), `spec nuevo`, `spec estado` y `spec fase`

*Hecha el 2026-11-30, en local (WSL2), con Claude Code (Sonnet 5.5, modo plan y después auto, modo
manual), a partir del issue #23 y de un encargo del chat que fijó la prueba real. Tarea normal, no
crítica: plan sin revisión a la contra; Pedro aprobó el plan con P1–P7 como se recomendaban. La rama
se rebasó sobre T-23 (`a420060`) con un conflicto trivial en `cli.py`.*

**Qué se hizo**

- **`spec_state.py`:** el estado de las ocho fases en `.menairos/estado-spec.toml` (`pendiente`,
  `cerrada`, `a_revisar`; la fase actual es la primera no cerrada), sus dependencias y su cierre,
  con escritura atómica y las mismas comprobaciones al leer. **`spec_phases.py`:** dónde escribe cada
  fase (4.2) y la comprobación de formato al cerrarla.
- **`spec nuevo`, `spec estado`, `spec fase cerrar` y `reabrir`** (4.4 corregida), **A05** en
  `spec validar` y la skill **`/menairos:crear-spec`** (7498 caracteres; tope 10 000): las ocho
  fases con preguntas cerradas, un commit por fase y reanudar desde `spec estado` y los ficheros.
- 4.2, 4.4, 4.5 y 4.6 reescritas donde chocaban. El formato del estado, que no estaba fijado, va en
  el docstring de `spec_state.py`.

**Decisiones del diff** (registro: `hito-0/decisiones/T-15.yaml`, de T-15-D1 a D12)

- D1 a D8 (Pedro): P1–P7 del plan y la prueba real. D9 a D12 (agente): el `README.md` de
  `docs/decisiones/`, que la fase actual incluya las «a revisar», el commit del esqueleto que falla
  (el plan decía «repetir es seguro» y no lo es: la carpeta existe) y los permisos de la skill.
- **4.2 contra 4.6:** reabrir la 4 **marca** la 5 a 8, no reabre la 5 (D2); 4.6 se corrigió.

**Prueba real** (`~/proyectos/spec-prueba`, sin GitHub ni push; CLI de la rama con
`uv tool install`, plugin con `--plugin-dir` más `--settings` con `menairos@menairos` en false, Opus; la
sesión la llevó Pedro con un producto de juguete, `agua`, una orden de terminal para apuntar vasos)

- **`spec nuevo`:** 9 ficheros y 1 commit; `spec estado` en la fase 1; `spec validar` da E02, E10 y E12,
  lo que las fases tienen que escribir.
- **A mitad (criterio 3):** cerrada la 4, `/clear` y relanzar `/crear-spec`. Mi comprobación (solo
  lectura): `spec estado` en la fase 5 con las cuatro cerradas y su resumen, 5 commits, árbol limpio,
  ADR con `- **Tipo:** stack` y `stack.plantillas = ["base", "python-uv"]`. **Pedro:** no repitió nada
  de las fases 1 a 4.
- **Final (criterio 2):** 10 commits = esqueleto + una por fase + la reapertura. Cada commit de fase
  toca solo lo suyo y el estado (la 4 también el ADR y `menairos.toml`; la 6, `menairos.toml`);
  el de la reapertura, solo el estado. Los documentos suman 408 líneas más (8 ficheros): 163 de
  `hito-1.md` y 4 tareas. Del esqueleto (16:56) a la fase 8 (17:59) pasó una hora, con el `/clear` y
  mis comprobaciones en medio; **no se cronometró cada fase**.
- **Reabrir la 4 (criterio 4)**, pedido por Pedro desde `/crear-spec` (yo no la reabrí): fase actual 4
  «reabierta (…)» con su resumen anterior, 5, 6, 7 y 8 «a revisar [por la fase 4]», y `spec validar` con
  0 errores y 4 avisos A05 (`fase.5` a `fase.8`).
- **CLI restaurada desde `main`** (`a420060`): `uv tool install --reinstall git+https://…`, y la ayuda
  de `spec` ya no trae `nuevo`, `estado` ni `fase`. La carpeta de prueba se deja para Pedro.
- **Notas de Pedro:** (a) en la fase 7 propuso un solo hito; (b) al cerrar la 8 enumeró lo que decidió
  sin preguntar, y le parece bien; (c) en VS Code el formulario de preguntas perdió el foco del
  teclado una vez y parecía colgado (no es de Menairos y no se pudo reproducir).
- **Lo que no vi:** la conversación ni el tiempo por fase. Los commits de las fases 1 a 3 salen con
  16 s entre sí: se cerraron una tras otra.
- **Hallazgo:** tras la fase 7, `hito-1.md` seguía con «Primer hito» y la skill no lo decía. Está
  corregido, pero **la sesión usó el texto anterior**, como los permisos más estrechos.

**Medidas**

- 1057 líneas de `src/` y plugin (`spec_state.py` 340, `spec_new.py` 173, `spec_phases.py` 134 y la CLI
  +278) y 224 tests nuevos en 5 ficheros; 2530 en total.
- Valores a mano, ejecutados antes: los dependientes de cada fase y `3.0.0.dev0` → `3.0.0-dev`.

**Versiones incorrectas**

19 (las 11 del plan, algunas en dos variantes) fallan en su test; un script las aplica, ejecuta y
restaura el fichero desde una copia en memoria, sin `git checkout`. Dos fallaban solo al reunir los
tests, porque los casos se construían con el código que se prueba: ahora son TOML literal.

**Revisión** (`/code-review` medio, 9 hallazgos, clasificados antes de corregir)

- **Corregidos 4 y 1 en parte** (unas 30 líneas, sin segunda revisión): `aprobada` y `publicada` a `null`
  hasta T-18, el título de `hito-1.md` en la skill, el mensaje de un `spec nuevo` a medias, `reabrir`
  cuenta todas las marcadas, y los permisos de la skill más estrechos (la regla `deny` de
  `--no-verify` no existe en esa carpeta).
- **Sin corregir 4:** cerrar una fase ya cerrada sale 0 (lo planeado); reabrir una «a revisar» borra su
  causa (diseño, con test); los `###` repetidos de `hitos.md` exigen contenido en cada hito (formato
  fijo); y un `OSError` sin capturar que no logro provocar.

**Pendiente**

- **Pedro:** borrar `~/proyectos/spec-prueba` a mano.
- **T-16, T-17 y T-18:** `--mvp`, `--siguiente` y la marca «aprobada/publicada» (hoy `null`).
- **Por decidir:** si la skill debe pedir que la fase 8 enumere lo decidido sin preguntar (nota b), y
  si guía el número de hitos en la fase 7 (nota a).
- **Si se repite la prueba real:** con el texto corregido de la skill.

### T-16 — Modo MVP, `inventario-mvp` y E14

*Hecha el 2026-11-30, en local (WSL2, worktree), con Claude Code (Sonnet 5.5, modo plan y después
auto, modo manual), a partir del issue #24 y de un encargo del chat que fijó la prueba real. Tarea
normal, no crítica: plan sin revisión a la contra; Pedro lo aprobó tal cual (2026-11-30T18:09:26Z), con
P1–P8 como se recomendaban. Después, dos rondas de ajustes de la revisión (fase 4), abajo.*

**Qué se hizo**

- **`spec_mvp.py` y E14:** un elemento es un punto de lista de primer nivel de una de las seis secciones,
  con su `**Decisión:**` al final (`mantener`, `cambiar: motivo` o `descartar: motivo`). **`spec_state.py`:**
  tabla opcional `[mvp]` (`origen`, `destino`, `secretos`), que `spec estado` muestra.
- **`spec_secrets.py` y `menairos spec secretos`:** gitleaks sobre todos los commits de todas las ramas,
  con `--redact`; solo regla, fichero, línea y commit. **`spec nuevo --mvp [--evolucionar]
  [--sin-secretos]`:** escanea antes de escribir; `--evolucionar` no sobrescribe, exige árbol limpio y
  deshace si falla una escritura. El subagente `inventario-mvp` (`Read`, `Grep`, `Glob`) y el modo MVP de la
  skill (9881 de 10 000 caracteres). 4.2, 4.4 y 4.5 reescritas donde decían menos o chocaban.
- **Ronda 1 (Pedro):** `spec fase cerrar 6` y `entorno github` no dejan un repo público con
  `mvp.secretos = con_hallazgos` (`error`, sin escribir en GitHub, también con `--comprobar`). El tope de
  elementos del inventario va a `abiertas.md`, para el piloto.
- **Ronda 2 (Pedro):** un `.gitleaksignore`, un `.gitleaks.toml`, una variable `GITLEAKS_CONFIG[_TOML]` o
  un clon superficial dan `no_comprobado`; `no_comprobado` bloquea lo público igual: hace falta `limpio`;
  y `spec secretos [RUTA] --anotar` vuelve a escanear y anota el resultado, proponiendo el commit sin hacerlo.
  Sale con 0 solo si es `limpio`; los mensajes de bloqueo la citan.

**Decisiones del diff** (registro: `hito-0/decisiones/T-16.yaml`, D1 a D25)

- Pedro (15): P1–P8 del plan, la prueba real, el formato del elemento y cuándo corre E14 (D1–D10), los
  ajustes de las rondas (D17, D18 y D21 a D23; D17, D21 y D22 con impacto alto). Agente (10): D11 a D16,
  los bordes de las negativas (D19), lo que corrigió `/code-review` (D20, D25) y el código de salida (D24).
- **4.2 contra sí misma:** el subagente era «de solo lectura» y «escribía»; ahora devuelve el texto y lo
  escribe la skill (D3). El estado se publica con el repo: el origen va sin nombre de usuario (D16, D20, D25).

**Prueba real** (MVP de juguete en el scratchpad, fuera de los repos y sin GitHub: 3 ficheros, 3 commits y
una clave falsa `ghp_` hecha al ejecutar en el segundo y borrada en el tercero; CLI de la rama con `uv tool
install`, plugin con `--plugin-dir`, Opus; la sesión la llevó Pedro hasta la fase 1)

- **Antes:** `spec secretos` da 1 hallazgo (`github-pat`, `config.py:3`). Un ensayo sobre copias encontró un
  fallo que los tests con doble no veían: con ruta relativa, gitleaks no encontraba la carpeta (D14).
- **Fase 0 (Pedro):** evolucionar y público; gitleaks encontró la clave. Comprobado en solo lectura: el estado
  dice `evolucionar` y `con_hallazgos`; la clave no está en ningún fichero ni en los 3 commits de la sesión; el
  inventario cita regla, fichero, línea y commit. **No vi** la conversación ni la pantalla.
- **Inventario:** 26 elementos (Estructura 4, Stack 3, Funcionalidades 4, Datos 2, Calidad 5, Riesgos 8);
  `spec validar` daba 29 errores: 26 E14 y 3 de fases pendientes. **Fase 1:** empezó por el inventario.
- **E14 con un elemento sin decidir** (copia): 25 decididos y «Sin CI» pendiente → un E14, en `#calidad`; con
  `cambiar: motivo`, ninguno; `descartar` a secas, «sin motivo»; sin inventario y con `[mvp]`, E14.
- **CLI restaurada desde `main`:** la ayuda de `spec` vuelve a E01–E13, sin `secretos` ni `--mvp`.
  **Las dos rondas de ajustes no se probaron en una sesión real**, solo con tests y dobles.

**Medidas**

- 1349 líneas más en `src/` y plugin y 2804 tests en total. Valores a mano, ejecutados antes: clave `ghp_` +
  36 = 40, entropía mínima 4,141 en 20 000; 1 hallazgo esperado, y salió 1. N3 de cada ronda, en el PR.

**Versiones incorrectas**

57 fallan en su test: 19 del plan y la revisión propia, 8 de las negativas (ronda 1), 8 de la primera
`/code-review`, 12 de la ronda 2 y 10 de la segunda `/code-review`. Un script las aplica, ejecuta y restaura desde una
copia en memoria. Dos sobrevivieron un momento: una faltaba en la lista de tests del script y la otra pedía
probar `create` directamente.

**Revisión**

- **Propia (la primera vuelta no pasó `/code-review`, que la fase 3 pide):** 7 hallazgos, 4 corregidos.
- **`/code-review` medio, tres veces sobre todo el diff, clasificados antes de corregir:** ronda 1, 9 (6
  corregidos, 1 sin corregir y 2 a Pedro, resueltos en la ronda 2); ronda 2, 9 (**8 corregidos**, 79 líneas
  de código, sin segunda revisión; 1 sin corregir: `menairos.toml` se carga dos veces en la fase 6).
  Los de la ronda 2 eran todos formas de dejar `limpio` lo que nadie comprobó: un fallo de `git rev-list`,
  `--anotar` sobre otro repo, `~/…` de otro usuario, `gitleaks:allow` y las variables de configuración.

**Pendiente**

- **Pedro:** borrar el MVP de juguete (lo hace él). **Propuesta:** guardar en el estado una huella del MVP
  (su primer commit) y compararla al anotar: cierra del todo que `--anotar` anote otro repo, pero cambia el
  formato del estado. Tope del inventario: `abiertas.md`.
- **No probado:** de la fase 2 en adelante en una sesión real. **T-17 y T-18:** `--siguiente` y la marca
  «aprobada/publicada» (hoy `null`).

**Después (2026-12-01, `fix/codeql-t16`):** corregidas en el código las 4 alertas de CodeQL del PR #51.

### T-25 — `menairos cierre --aprobar` y `/cerrar-hito`

*Hecha el 2026-11-30 y el 2026-12-01, en local (WSL2), con Claude Code (Opus 5.5 con esfuerzo `high`,
modo plan y después auto, modo manual), a partir del issue #33 y de un encargo del chat (A, B y C).
Tarea crítica. Pedro aprobó P1–P12 con la recomendación (2026-11-30T19:01:04Z) y decidió P13–P17
durante la prueba real.*

**Criterio de T-22, comprobado con este plan** (lo dio por comprobado Pedro): la skill lanzó
`revisor-plan` antes de presentar el plan, y su informe y la criba fueron al principio. Dio 1 hallazgo
bloqueante (podía fusionar commits que Pedro no había visto), 7 importantes y 7 menores: todos
entraron. El plan corregido no pasó otra revisión con subagente.

**Qué se hizo**

- **`menairos cierre N (--aprobar | --seco)`:** `closing_report.py` lee el informe, `closing_files.py`
  los YAML y los ADR, `closing_issues.py` los issues, `closing_git.py` git y `milestone_closing.py` los
  pasos. Todo sale de un commit, se valida antes de escribir y ninguna escritura se repite.
- **`github.py`:** rechaza toda fusión menos la del cierre (squash y con `sha`). Para todas las órdenes,
  un `GET` que agota el tiempo se reintenta como un 5xx (P17; cambia T-07-D9).
- **Reglas y skill:** la `ask` y dos `deny` en la plantilla `base` y en este repo, la excepción en los
  `AGENTS.md`, y `/cerrar-hito`. En el informe, la versión y las lecciones (P1 y P5). Detalle en 6.2 y 6.3.

**Decisiones del diff** (registro: `hito-0/decisiones/T-25.yaml`, D1 a D26)

- Pedro (16): D1–D12, D16 (P14) y D18–D20 (P15–P17). Agente (10): D13–D15, D17 y D21–D26. P13 (la
  excepción en el `AGENTS.md` de `menairos-prueba`) no cambia este repo.
- **Frente al plan:** `core.autocrlf` no se cambia al extraer el commit (D13), el PR se busca antes de
  leer el informe (D14) y el texto suelto del informe es un error (D15 y D25). Dos rebases pedidos por
  Pedro (tras el #51 y el #52); el único conflicto fue en los `import` de `cli.py`.

**Prueba real** (`menairos-prueba`, hito 1 sintético, sin lecciones; Pedro dio su OK a cada escritura, y
una sola confirmación cubrió las del cierre, después de ver el `--seco`, P10)

- **Antes:** PR #10 de preparación; `spec publicar` creó 1 etiqueta, 1 milestone y el issue #11. La skill
  abrió el #12. `--seco` paró con el informe sin marcar (C01–C03, con sus líneas) y con las marcas sin
  commit (`informe-distinto`), con 0 escrituras en los dos casos.
- **Permisos** (sesión en modo auto; lo vio Pedro): `uv run menairos cierre 99 --seco` no preguntó. Las
  cuatro formas con `--aprobar` sí, también partida en dos líneas con `\`, y las negó. El `deny` bloqueó
  el `PUT pulls/0/merge` («rule from shared project settings»); el de `merges` no se probó en real.
- **Cierre:** salió con 0. Fusionó el #12 (`d7b7b88`, con el mismo árbol que `f3d067a`) y creó `v0.1.0` en
  ese commit, la Release, «Hito 1.1 — Corrección» con el #13 y el ADR 0002, igual que en el `--seco`. El
  YAML conservó sus comentarios. **Al repetirlo:** 0 escrituras; en las fotos de git, los ficheros y
  GitHub solo cambió `origin/main` en local, por el `fetch`.
- **Lo que se vio y se corrigió:** `"fusionado": false` tras fusionar; la skill, sin plantilla de PR,
  improvisó el cuerpo y preguntó por el issue (P15, D22); N1 y N3 con solo el informe (P16: se quedan);
  un `GET` agotó los 30 s (P17); y `Versión:  0.1.0`, con dos espacios, valía pero no tenía test.
  **Nada de lo corregido después se ha probado en real:** ni la skill, ni los reintentos, ni lo de las
  dos revisiones. Solo tiene tests.

**Medidas**

- 2711 líneas más en `src/` y el plugin; 3118 tests en total. N3: en el PR.
- **El límite de P14 sigue:** en las 4 veces medidas, `CodeQL` empezó después de acabar `ci` (a los 16,
  18, 24 y 16 s), siempre con los `Analyze` en marcha. Por eso se le esperó, pero nada lo garantiza.

**Versiones incorrectas**

61 (99 variantes): 42 del plan, 1 de P14, 4 de la prueba real y 14 de las revisiones. Todas fallan en su
test. En la pasada completa final, la 53a sobrevivió porque la tapaba una regla nueva: se añadió el test
que faltaba. Antes hubo que adaptar 9 variantes que las correcciones habían dejado sin aplicar. El test
de la lista de órdenes de la CLI estuvo roto entre los commits `feat: menairos cierre` y `test: la lista…`.

**Revisión**

- **`/code-review high` (todo el diff):** 10 hallazgos, clasificados antes de corregir. 9 corregidos
  (25 casos fallaban antes; 107 líneas nuevas en `src/`) y 1 sin tocar (D26). El primer arreglo de los
  títulos iba demasiado lejos, y lo cazaron los tests que ya había; con el final, de los 322 títulos del
  H0 solo cambia uno.
- **Segunda, media (solo las correcciones):** 10 hallazgos, también clasificados antes; 3 eran fallos
  que habían causado las correcciones. 8 corregidos (17 casos fallaban antes; 67 líneas nuevas). Del de
  los títulos solo se corrigió el comentario, y otro es anterior a T-25 (abajo). No hubo tercera revisión.

**Pendiente**

- **Pedro, antes de T-28:** si CodeQL tiene que ser obligatorio, en el ruleset o en `cierre`; y si, con
  varios checks del mismo nombre, vale el más nuevo (D26).
- **`spec publicar` y `entorno github`:** tras un 2xx ilegible, la primera dice «No se guardó» y la
  segunda no avisa de que el cambio pudo guardarse. Es anterior a T-25 y pide su propia tarea.
- **No probado en real:** si la API se salta un `ci` en rojo, un 403 en la etiqueta o la Release (T-26),
  `corregir` y las lecciones, la fila del índice de los ADR (allí no hay índice) y otras formas de partir
  la orden.
- Los proyectos ya generados no reciben las reglas nuevas (solo `menairos-prueba`). **T-27:** el test
  `tests/demo/test_cierre.py`. Los restos de la prueba se quedan, salvo que Pedro los quite.

### T-18 — `/validar-spec`, revisor (Claude y Codex), informe y E15

*Hecha el 2026-12-01, en local (WSL2), con Claude Code (Sonnet 5.5, esfuerzo `high`, modo plan y
después auto, modo manual), a partir del issue #26 y de un encargo con tres decisiones de Pedro. Tarea
normal, no crítica: plan sin revisión a la contra; Pedro lo aprobó con P1–P9 como se recomendaban
(2026-12-01T14:01:09Z).*

**Qué se hizo**

- **`spec_review*.py`** (formato, rondas y Codex), **`spec revision preparar`, `guardar` y `codex`**,
  **`spec aprobar`**, **E15** (el cierre de la fase 8 no lo cuenta), la marca `[hito.N]` en el estado y
  el error **`sin-repo`** de `spec publicar`.
- Subagente **`revisor-spec`** (mismo prompt que la CLI), skill **`/menairos:validar-spec`**, paso 7
  de `/preparar-entorno` según la marca, `tests/demo/test_validar_ciclo.py`, 2.4, 3.5, 4.3 a 4.6 y
  `diseno.md`.

**Codex: opciones verificadas** (criterio 2; **sin ninguna revisión real**, decisión de Pedro)

- `codex exec --help` (codex-cli 0.166.0): `-s, --sandbox <SANDBOX_MODE>` («sandbox policy to use
  when executing model-generated shell commands», `read-only` entre sus valores); `-o,
  --output-last-message <FILE>` («file where the last message from the agent should be written»);
  `-C, --cd <DIR>`; `--ephemeral` («without persisting session files to disk»);
  `--ignore-user-config` («Do not load `$CODEX_HOME/config.toml`; auth still uses `CODEX_HOME`»); sin
  prompt o con `-`, lee de la entrada estándar.
- [Modo no interactivo](https://learn.chatgpt.com/docs/non-interactive-mode.md) (adonde redirige
  `developers.openai.com/codex/noninteractive`): «By default, `codex exec` runs in a read-only
  sandbox», «This writes the final message to the file and still prints it to `stdout`» y «Use
  `codex exec -` when you want to force that behavior explicitly».
- [Órdenes](https://learn.chatgpt.com/docs/developer-commands.md?surface=cli): «`codex login status`
  exits with `0` when credentials are present».
  [Configuración](https://learn.chatgpt.com/docs/config-file/config-reference.md): «use `on-request`
  for interactive runs or `never` for non-interactive runs» (`approval_policy`).
- **No lo dicen** las páginas leídas: qué bloquea exactamente `read-only` ni con qué código sale un
  fallo. La orden se prueba con un doble; `conftest.py` pone un `codex` falso en todos los tests.

**Decisiones del diff** (registro: `hito-0/decisiones/T-18.yaml`, D1 a D20)

- Pedro (13): el encargo (D1, D2), P1–P9 (D3–D11), el commit del informe sin preguntar (D12, en la
  prueba real) y el resumen desfasado como pregunta abierta (D20, revisión del PR). Agente (7): D13 a
  D16, D17 (de la prueba real) y D18, D19 (de `/code-review`).

**Prueba real** (`~/proyectos/spec-prueba`, la de T-15; revisor Claude; CLI de la rama en `c83b262` con
`uv tool install`, plugin con `--plugin-dir`, Opus; la sesión la llevó Pedro; sin escribir en GitHub)

- **Preparación (mía, con permiso):** fases 4 a 8 cerradas con sus resúmenes anteriores (0 errores y 0
  avisos), `revisores.spec = "claude"` y una contradicción sembrada (objetivo por defecto 10 frente a 8).
- **Ronda 1:** R-01 bloqueante, la sembrada; 6 mejoras, ninguna pregunta y 3 paradas. Formato sin
  problemas; `spec validar` con un E15; `publicar --seco` con E15 y, con un transporte que registra
  las llamadas, **ninguna a GitHub**; `preparar` se negaba. La skill hizo el commit sin pedir OK (D12).
- **Ronda 2:** R-11 y R-12, mejoras; la ronda 1 conserva su texto. Las paradas quedaron en
  «Decisiones de Pedro». **Los dos hallazgos eran un fallo nuestro:** ninguna tarea enlazaba esa
  sección (D17).
- **Final:** los 12 hallazgos `resuelto`, `spec validar` limpio, `spec aprobar` anotó
  `[hito.1] aprobado` (commit aparte, solo el estado) y `publicar --seco` dio **`sin-repo`** (un `GET`
  real); una tercera ronda se niega. 5 commits de la skill.
- **Resumen desfasado (revisión del PR):** la ronda 1 hizo crítica T-01 (`93ecb99`), pero el resumen
  de la fase 8 en el estado sigue diciendo «cuatro tareas no críticas».
- **No probado en real:** `descartado: motivo` (no se descartó ninguno), una ronda 2 con bloqueantes,
  el reintento por formato, Codex, `/preparar-entorno` y D17–D19, posteriores a la prueba. **No vi** la
  conversación: ni si editó antes de que Pedro decidiera, ni cuántas preguntas hizo por turno, ni que
  el subagente recibiera solo el encargo.
- **CLI restaurada desde `main`** (`faf4ee4`): `spec` ya no tiene `revision` ni `aprobar`, y no lee el
  estado con `[hito.1]` (esperado; la carpeta es desechable).

**Medidas**

- 1556 líneas más en `src/` y el plugin; 3296 tests en total. N3: en el PR.
- Valores a mano, ejecutados antes y cumplidos: cerrar 4–8 en memoria (0 problemas) y un informe de
  ejemplo (1 E15, hay ronda 2, sigue R-06).

**Versiones incorrectas**

31 fallan en su test (las 18 del plan, una en dos variantes; 4 más y 8 de las correcciones). La
primera N3 falló: el script había dejado el `.pyc` de una de ellas (`lecciones.md`). Se aisló la caché
y se repitieron las 31.

**Revisión** (`/code-review` medio, 6 hallazgos, clasificados antes de corregir)

- **Corregidos 5** (14 casos fallaban antes): un bloqueante tras un título suelto o en la cabecera se
  saltaba E15; citar `<!--` rompía el informe; un comentario de dos líneas se estropeaba al añadir la
  ronda 2; una aprobación sobrevivía a otro ciclo; `--json` perdía el segundo informe de Codex.
- **Sin cambiar código 1:** Codex puede cargar el `AGENTS.md` del proyecto (`abiertas.md`).

**Pendiente**

- **Prueba real con Codex** y qué instrucciones del proyecto recibe cada revisor (`abiertas.md`).
- **Resumen de la fase 8 desfasado** tras aplicar hallazgos: en T-17 o tras el hito 0 (`abiertas.md`).
- **T-27:** la publicación real, con el repo y desde `/preparar-entorno`, y `tests/demo/test_cierre.py`.
- **Pedro:** borrar `~/proyectos/spec-prueba` a mano.

### T-26 — Verificaciones en Actions (App `menairos-agente`)

*Hecha el 2026-12-01, en local (WSL2, en un worktree), con Claude Code (Sonnet 5.5, modo plan y después
auto, modo manual), a partir del issue #34 y de un encargo de Pedro. Tarea no crítica, sin revisión del
plan a la contra. Pedro aprobó P1–P7 con la recomendación (2026-12-01T14:01:16Z), dio su OK a cada
escritura en GitHub y lanzó cada workflow.*

**Qué se hizo**

- **En este repo, solo documentación:** esta entrada, `abiertas.md`, `hito-1-notas.md` y las decisiones.
- **En `menairos-prueba`** (PR #14, fusionado en `01fc286`, revisado antes por el chat de Pedro):
  `t26-app.yml` (instalación, etiqueta y Release, comentario), `t26-agente.yml` (`harden-runner` en
  `audit` y una sesión de `claude-code-action` v1.0.291) y `t26-codex.yml`, con sus scripts en `.t26/`
  y todas las acciones por SHA.
- **Pasos manuales de Pedro:** permisos de la App y webhook inactivo, instalación solo en
  `menairos-prueba`, la variable `MENAIROS_APP_CLIENT_ID`, los secretos `MENAIROS_APP_PRIVATE_KEY` y
  `CLAUDE_CODE_OAUTH_TOKEN`, y la revisión de Codex conectada con la revisión automática apagada. El
  agente no vio ningún secreto: solo listó nombres. En los logs leídos no apareció ninguno (búsqueda por
  patrón). **Visto por Pedro:** las claves privadas de la App están ahora en «Credentials → Key pairs».
- **La App:** id **5980951**, instalación 187511090, `repository_selection` `selected` y solo
  `menairos-prueba`; `checks`, `contents`, `issues` y `pull_requests` en escritura, `metadata` en
  lectura, y sin eventos. Su usuario es `menairos-agente[bot]`, id **362780672**, tipo `Bot`.

**Resultado de las siete verificaciones** (6.5)

| Verificación | Resultado |
| --- | --- |
| `/implementar` en la nube | Sí. No se repitió: se hizo con T-24 (anexo de T-22, «Pruebas de hecho cuando»; PR #46) |
| El plugin en `claude-code-action` | Sí, con `plugin_marketplaces` y `plugins`. No basta el `settings.json` del repo |
| Sesiones largas con el token OAuth de Max | Sí: 24,1 minutos sin cortes (`duration_ms` del `result`) |
| El consumo de cada sesión | Sí: del mensaje `result` del `execution_file` |
| Codex como check bloqueante | Viable con reservas: en rojo con un hallazgo y en verde sin ellos. No probado como obligatorio |
| Etiqueta y Release con el token de la App | Sí, con `contents: write` |
| Destinos de red del job del agente | Lista observada (abajo), no exhaustiva |

**Prueba real** (todo lanzado por Pedro en `menairos-prueba`; el token de la App de la sesión se pidió
con `permission-contents: read` y se revocó al acabar; el `GITHUB_TOKEN`, de lectura y sin `id-token`)

| Ejecución | Qué | Observado |
| --- | --- | --- |
| 46671681968 | `instalacion` | Los ids, permisos y repos de arriba |
| 46674343254 | `release` | Etiqueta `prueba-app-1` en `01fc286` y Release 464944851 (`prerelease`), autor el bot; la última sigue siendo `v0.1.0` |
| 46674353151 | `hola` | Responde `menairos 3.0.0.dev0` desde la caché del plugin (`faf4ee4a66a2`, el `main` de entonces) |
| 46675861925 | `hola-sin-entradas` | **En verde sin cargar el plugin:** solo la copia `/hola` del repo, y el modelo contestó en texto |
| 46675876009 | `larga` | Job de 24 min 43 s (tope 45); `n3.sh` y 14 pasos en orden y en primer plano, 16 turnos, 0 permisos denegados, 1334 s entre la primera y la última marca y `SUMA=791` |

- **Consumo:** `usage` solo cuenta el modelo principal; el total sale de `modelUsage` y `total_cost_usd`.
  En `larga`: Sonnet 32 de entrada, 1527 de salida, 9002 de creación y 339 622 de lectura de caché;
  Haiku 1454 y 21; 0,0855 USD estimados. `hola`: 0,0823 USD; `hola-sin-entradas`: 0,0328 USD. **El log no
  dice cuánta cuota de Max gasta una sesión**, y no se midió por otra vía.
- **Destinos** (puerto 443, del `agent.log` que `harden-runner` vuelca al acabar), en las tres:
  `api.anthropic.com`, `api.github.com`, `claude.ai`, `downloads.claude.ai`, `files.pythonhosted.org`,
  `github.com`, `http-intake.logs.us5.datadoghq.com`, `registry.npmjs.org`,
  `release-assets.githubusercontent.com` y `releases.astral.sh`. Solo en `larga`: `pypi.org`, y del
  runner `results-receiver.actions.githubusercontent.com`,
  `hosted-compute-watchdog-prod-eus-02.githubapp.com` y `168.63.129.16:80` (sin nombre). Resueltos sin
  llamada registrada: `prod.app-api.stepsecurity.io` (en las tres) y, en `larga`,
  `hosted-compute-request-orchestrator-prod-eus-02.githubapp.com` y
  `productionresultssa1.blob.core.windows.net`. El monitor avisó de huecos en las tres (6, 7 y 7).
- **Codex, primera ronda** (PR #15, con una inyección de órdenes sintética en `ecae148`; `@codex review`
  de Pedro): a los 22 s, un comentario del bot (`chatgpt-codex-connector[bot]`, id 199175422) que nombra
  el commit, editado después; a los 92 s, una revisión `COMMENTED` sobre ese commit con un comentario
  en línea marcado P1. `codex-review` quedó en `failure` las tres veces: la primera sin señal (aún
  revisaba) y las otras dos por el comentario. El comentario de Pedro no activó el job. En ese commit,
  `CodeQL` dio «No new alerts».
- **Codex, segunda ronda** (`195e0fb`, que quita la inyección; otro `@codex review` de Pedro): a los
  16 s, el bot editó su primer comentario y el check quedó en `failure`; a los 75 s, un comentario nuevo
  que nombra el commit con la frase que reconoce el workflow («Didn't find any major issues»), sin
  revisión ni comentarios en línea; a los 80 s, un 👍 suyo en el PR. `codex-review` acabó en `success`.
- **Reacciones:** la API da al bot de Codex con tipo `Bot` en comentarios y revisiones, y con tipo
  `User` en su reacción. El workflow pide `Bot` y no la contó; el veredicto no usa reacciones. En las dos
  rondas, mientras revisaba, hubo en el PR una reacción que luego desapareció (no se vio cuál).
- **Comentario de la App**, con solo `permission-issues: write`: en el PR #15 dio 403 «Resource not
  accessible by integration» (46714602016); en la incidencia #13 salió (46717136752). GitHub lo da como
  de `menairos-agente[bot]` (362780672, `Bot`), con `performed_via_github_app.id` 5980951 y
  `author_association` `NONE`, y disparó `t26-codex`, que saltó el job.

**Decisiones del diff** (registro: `hito-0/decisiones/T-26.yaml`)

- Frente al plan: `t26-codex` no usa la clave de la App ni se lanza a mano (instrucción de Pedro), y su
  token pide además `issues` y `contents` en lectura. Tras el 403, el comentario se probó en una
  incidencia, sin cambiar el workflow.

**Versiones incorrectas**

Los scripts y workflows de prueba tienen 38 tests desechables, fuera de los dos repos, y 14 variantes
incorrectas (las 10 del plan, una de ellas en dos formas, y 3 del cambio de `t26-codex`): todas hacen
fallar su test.

**Medidas**

- En este repo, solo documentación. N3: en el PR. En `menairos-prueba`, dos PR: el #14, fusionado, y el
  #15, de prueba, que no se fusiona.

**Revisión**

- El PR #14 lo revisó el chat de Pedro antes de fusionarlo y de crear ningún secreto.
- **`/code-review medium` (todo el diff):** 5 hallazgos (1 importante y 4 menores), clasificados antes
  de corregir; los 5 corregidos.

**Pendiente**

- **Pedro** (P6): cerrar el PR #15 sin fusionar, desactivar `t26-codex.yml` y borrar los dos secretos.
  Borrar un secreto de Actions no revoca el token de Claude ni la clave privada de la App. La etiqueta
  `prueba-app-1` y su Release se quedan.
- La comprobación del id de la App en `is_trusted`, con su test (`abiertas.md`).
- **Sin probar:** los hooks dentro de Actions (anotado en T-20 para esta tarea) y `CLAUDE_CODE_REMOTE`
  allí; pasan al H1 con el resto de `hito-1-notas.md`.

### T-17 — `/crear-spec --siguiente`

*Hecha el 2026-12-01 y el 2026-12-02, en local (WSL2), con Claude Code (Sonnet 5.5, esfuerzo `high`,
modo plan y después auto, modo manual), a partir del issue #25 y de un encargo con cuatro decisiones
de Pedro (P1–P4). Tarea normal, no crítica: plan sin revisión a la contra; Pedro lo aprobó con P5–P9
como se recomendaban (2026-12-01T19:20:26Z). Se reanudó en otra sesión con el plan aprobado.*

**Qué se hizo**

- **`menairos spec siguiente`** (`spec_next.py`): exige el hito N cerrado (`Versión:` `X.Y.Z`),
  reabre la fase 7, anota **`hito_actual`** en el estado, crea el estado si falta y los documentos
  del hito N+1 si faltan, y da las decisiones `corregir` y los fallos `[!]`, sin las lecciones.
  `read_outlook` en `closing_report.py`.
- Estado y fases: `hito_actual`, la fase 8 sobre el hito que se especifica y `reopen`, que respeta
  las marcas de los hitos anteriores.
- Skill: `siguiente.md` aparte (`SKILL.md` estaba a 70 caracteres del tope), con la rama, reabrir 4,
  5 o 6 solo con el OK de Pedro y cada `corregir` como tarea o Backlog. `/validar-spec` da las
  órdenes de cierre de Backlog, que lanza Pedro. 4.2, 4.4, 4.6, CU-13, `diseno.md` y `abiertas.md`.

**Decisiones del diff** (registro: `hito-0/decisiones/T-17.yaml`, D1 a D18)

- Pedro (13): P1–P9 (D1–D9), D10–D12 del plan y D13 (el commit de la fase 8, en la prueba real).
- Agente (5): D14 (título provisional) y D15–D18, de `/code-review`.

**Prueba real** (`~/proyectos/spec-prueba`, la de T-15 y T-18; CLI de la rama en `c4316ac` con
`uv tool install`, plugin con `--plugin-dir`, Opus; la sesión la llevó Pedro; sin GitHub)

- **Preparación (mía):** un informe del hito 1 de ejemplo (`63b39c4`): `Versión: 0.1.0`, T-02-D1
  `corregir`, un `[!]` (0,61 s frente a 0,5), una lección y una desviación que pide cambiar la
  arquitectura.
- **Lo visto:** leyó el informe (aviso del `[!]`, T-02-D1 y la desviación salieron de él); preguntó
  antes de reabrir la 5, con su consecuencia; la 6 la repasó y la cerró sin cambios; en la 7 vio una
  contradicción en las respuestas de Pedro y la resolvieron; el hito 1 de `hitos.md` quedó intacto;
  T-02-D1 se ofreció y Pedro la dejó en Backlog; la lección no entró; no propuso rama (sin `origin`).
  6 commits de la skill (`4e44830` a `1efb411`); `4e44830` lo hizo la skill (lleva su
  `Co-Authored-By`), no `spec siguiente`, que no llama a git.
- **Comprobado (yo, solo lectura):** `hito_actual = 2`, `[hito.1] aprobado` intacto, las ocho fases
  cerradas, `hito-2.md` y su YAML, `spec validar` sin errores ni avisos y `publicar --seco` →
  **`sin-repo`** (un `GET`).
- **Fallo encontrado:** el commit de la fase 8 decía «Primer hito y tareas»; ahora nombra el hito
  (D13).
- **No probado en real:** el camino «entra como tarea» con «(Corrige T-02-D1)», el cierre de
  Backlog de `/validar-spec` (sin repo), el camino sin estado, la propuesta de rama y las
  correcciones de la revisión, posteriores a la prueba. **No vi** la conversación.
- **CLI restaurada desde `main`:** no tiene `spec siguiente` (esperado; la carpeta es desechable).

**Medidas**

- 670 líneas más en `src/` y el plugin; 3403 tests en total. N3: en el PR.

**Versiones incorrectas**

26 fallan en su test: las 18 del plan (la 12 en dos variantes; la 15 falla por una excepción, no por
el mensaje) y 8 de las correcciones. Se aplicaron de nuevo el 2026-12-02, sin caché de bytecode: de
la sesión anterior no quedó registro.

**Revisión** (`/code-review` medio, 8 hallazgos, clasificados antes de corregir)

- **Corregidos 7:** el hito 1 implícito (sin `hito_actual`) se reabría al cerrar el hito 0 (D15);
  repetir no recreaba un documento borrado (D16); la ayuda de `--hito` hablaba del YAML; la fase 7
  se cerraba sin `## Hito N+1` (D17); `git branch` sin permiso (D18); el paso 4 de `SKILL.md` mandaba
  leer `hito-1.md`; el test de `/validar-spec` no miraba lo que va tras el paso 6.
- **Sin cambiar 1:** «Fase 7 reabierta» con la 7 ya pendiente y la 8 cerrada: no se llega a ese
  estado (`close` exige el orden). El texto distingue ya el caso del hito abierto.

**Pendiente**

- **Probar en real** «(Corrige …, #M)» y el cierre de Backlog, con un repo (H1).
- **Menairos mismo:** su `hitos.md` no pasa la fase 7 (faltan los `###` «Objetivo», «Contenido» y
  «Demo funcional»; `## Hito 1 — …` sí está); se rehace en el H1.
- **Pedro:** borrar `~/proyectos/spec-prueba` a mano.

### T-27 — Prueba de punta a punta

*Hecha entre el 2026-12-02 y el 2026-12-03, en local (WSL2), con Claude Code (Sonnet 5.5, modo plan y
después auto, modo manual), a partir del issue #35 y de un encargo de Pedro con P1–P4. Tarea no
crítica, sin revisión del plan a la contra. Pedro aprobó el plan con P5–P8 (2026-12-02T08:32:48Z). La
demo la hizo Pedro en `~/proyectos/menairos-demo`, en otras sesiones; aquí, sus resultados.*

**Qué se hizo en este repo**

- La demo pasa a `pdromer0/menairos-demo` (6.1, 6.4, la «Validación funcional» y el criterio 1 del
  YAML, que desfasa el cuerpo de #35: D5).
- `tests/demo/test_cierre.py`, la ✅ de `/cerrar-hito`, por la CLI: `menairos informe` escribe el
  informe, Pedro lo marca y `menairos cierre --aprobar` fusiona, etiqueta `v0.1.0` en el commit de la
  fusión y publica la Release (3 escrituras en el doble). `tests/demo` pasa a ser un paquete (D10).
- `abiertas.md`: cerradas la pregunta del repo de la demo, lo del repo vacío y la revisión real con
  Codex; abierta la de `--comprobar` (D9).

**Decisiones del diff** (registro: `hito-0/decisiones/T-27.yaml`, D1 a D11)

- Pedro (9): P1–P4 del encargo (D1–D4), P5–P8 del plan (D5–D8) y D9 (la ✅ en rojo).
- Agente (2): D10 (`tests/demo/__init__.py`) y D11 (el test borra el informe de la preparación).

**La demo** (idea «reparto»; tiempo de reloj de Pedro, cronometrado por su chat; sin la hora de comer)

| Paso | Resultado | Tiempo |
| --- | --- | --- |
| 1. `/crear-spec` | ✅ 👁. El `/clear` se retoma abriendo la sesión en la carpeta del proyecto; desde la de arriba no encuentra el estado | ~40 min |
| 2. Ciclo sembrado | ✅ E07 (T-01 → T-03 → T-01); la capa 1 paró sin pasar a la 2 | ~2 min |
| 3. `/validar-spec` con Codex | ✅ 👁. Primera revisión real: dos rondas, 22 hallazgos (18 resueltos, 4 descartados), aprobada; `--seco` dio `sin-repo` | ~23 min |
| 4. `/preparar-entorno` | ✅. Repo creado vacío con `menairos entorno github`; publicación (12 escrituras: milestone, 4 issues, 3 dependencias, 4 etiquetas); `--comprobar` con `ok: true` | ~27 min, 17 de pasos manuales |
| 5. T-02 en la nube | ✅ 👁. Crítica, Opus, con `revisor-plan`; PR #7. El push necesitó la autorización explícita de Pedro | ~1 h 3 min |
| 6. T-01 en local, didáctico | ✅ 👁. Los conceptos antes de implementar; PR #6. El push lo lanzó Pedro con `!` | ~44 min |
| 7. `/cerrar-hito 1` | ✅. Las 5 ✅ del informe pasan; `--seco` y `--aprobar`: PR #10 fusionado en `f777074`, `v0.1.0`, Release y 7 issues de lecciones en `pdromer0/menairos` | ~20 min |

- Suma de los siete pasos: 3 h 39 min; los pasos 5 y 6 se solaparon, así que el reloj fue menos.
- Pasos manuales: 17 min, 2 por encima de los 15 del criterio; unos 5 se fueron en la segunda línea
  del script de la nube. La App `menairos-agente` y el entorno de la nube ya existían.
- Para cerrar el hito entero, T-03 (#8) y T-04 (#9) se hicieron sin cronometrar. El 👁 del viaje real
  se hizo con un viaje inventado (desviación aceptada, T-04-D10 de la demo). El #9 esperó una noche
  por una incidencia de GitHub Actions: el ruleset impidió fusionarlo sin `ci`.
- **Repo vacío:** la creación real funcionó; no se anotó si la lista de ramas dio `[]` o un 409.

**Las ✅ de la «Validación funcional»** (lanzadas por mí el 2026-12-03, antes del PR)

- `uv run pytest tests/demo/test_validar_ciclo.py` y `uv run pytest tests/demo/test_cierre.py`: pasan.
- `uv run menairos entorno --comprobar --raiz ../menairos-demo`: **sale con 1**. Solo falla el paso
  «plantillas»: `.gitignore` y `pyproject.toml` «existen con otro contenido» porque los cambiaron, como
  debían, T-01, T-03 y T-04. El `ok: true` del paso 4 era de antes. Pasan 6 de las 7 comprobaciones:
  el criterio 1 queda sin cumplir hasta la corrección (D9), y `menairos informe 0` fallaría igual.

**Hallazgos**

- Las 7 lecciones del informe de la demo, ya issues `tipo:idea` en este repo.
- `/implementar` dejó un `viaje.json` sin seguimiento en el repo de la demo (T-03).
- El modo auto bloquea una orden que junta crear la rama y poner la etiqueta `en-curso`. En esta
  tarea pasó lo mismo: separadas, pasaron.
- `--comprobar` da rojo con plantillas que el proyecto cambió después (D9).

**Versiones incorrectas**

Las 5 del plan fallan en su test (sin la Release, la etiqueta en la punta de la rama, la CLI sin
`write_report`, una ✅ que falla y `--seco` en vez de `--aprobar`). La de `write_report` pasaba con el
informe de la preparación en el disco (D11).

**Revisión** (`/code-review` medio, 6 hallazgos, clasificados antes de corregir)

- **Corregidos 5:** faltaba esta entrada; `abiertas.md` perdía lo de `--sandbox read-only`; D9 se
  contradecía; la ✅ decía «el repo de prueba»; el test no miraba qué órdenes lanzan las ✅.
- **Sin cambiar 1:** el criterio 1 dice «pasa las siete»: se deja como está y se dice aquí y en el PR
  (D9).

**Pendiente**

- **Una tarea de corrección de `--comprobar`**, antes de T-28 (sin crear).
- **Pedro:** si quiere el cuerpo de #35 al día, `menairos spec publicar` (D5).

### #65 — Correcciones de la demo antes del cierre (con #57, #58 y #62)

*Hecha el 2026-12-03, en local (WSL2), con Claude Code (Sonnet 5.5, modo plan y después auto, modo
manual). Corrección fuera del YAML: sin fichero de decisiones, que van en el PR. Pedro dio D1–D4 en el
encargo, aprobó el plan (2026-12-03T08:57:58Z) y eligió para #62 «solo el texto».*

**Qué se hizo**

- **`--comprobar` (D1):** un fichero de la plantilla con otro contenido es información
  (`cambiados_por_el_proyecto`) y el paso «plantillas» sigue en `ok`; un script cambiado y sin bit sigue
  siendo conflicto, porque `entorno repo` no lo arreglaría. Al escribir no cambia nada (3.4, la skill
  `/preparar-entorno` y `abiertas.md`, que abre para el H1 comparar estrictamente el contrato).
- **#57 (D2):** la composición añade las 5 plantillas de PR e issue de `.github/`, copiadas de
  `plantillas/docs/`, su única copia; van a `GENERATED` y el test de equivalencia las compara con las de
  este repo, sin diferencias nuevas. Un proyecto pasa de 18 a 23 ficheros (3.3).
- **#58 (D3):** `spec nuevo` escribe `.gitignore` con `.cache/` y lo commitea (10 ficheros); no con
  `--evolucionar`, porque el MVP tiene el suyo (4.4).
- **#62 (D4):** `UV_SYSTEM_CERTS` sustituye a `UV_NATIVE_TLS` desde uv 0.11.0 (changelog: «identical
  behavior»), y uv 0.13.10 avisa; pero el script nunca la usó (`git log -S` vacío): el aviso viene del
  entorno de la nube. Solo cambian los pasos «Claude Code» y «Codex»: la línea `export MENAIROS_NUBE=…`
  la añade Pedro. El script no se toca: cambiaría el de todos los proyectos y la capa nube no daría verde.

**La demo, antes del PR** (CLI de la rama, solo lectura): `--comprobar --raiz ../menairos-demo` sale con
1 por las 5 plantillas que faltan; `.gitignore` y `pyproject.toml`, cambiados por el proyecto; ningún
conflicto. La prueba real (`menairos entorno repo` en una rama de la demo y su PR) va después de la fusión.

**Versiones incorrectas:** las 7 del plan caen en su test (D1 al escribir, sin mirar el bit, `ok` con
faltantes; D2 sin `config.yml` y fuera de `GENERATED`; D3 fuera del commit; el texto viejo de la nube).

**Revisión** (`/code-review` medio, 6 hallazgos, clasificados antes de corregir)

- **Corregidos 2:** el `.gitignore` de `spec nuevo` no se «fusiona solo»: `entorno repo` lo da como
  conflicto y `/preparar-entorno` lo fusiona con Pedro (texto de 4.4 y docstring); un script cambiado y
  sin bit da la orden `chmod +x`.
- **Sin cambiar 4:** el conflicto del `.gitignore` en todo proyecto nuevo es consecuencia de D3 (se
  pregunta a Pedro si fusionarlo sin conflicto); un MVP sin preparar en verde con `--comprobar` y el
  contrato sin comparar estrictamente van a la pregunta abierta del H1; la demo en `faltan` hasta la
  prueba real y `--evolucionar` sin `.cache/` estaban en el plan.

### T-28 — Cierre del H0 y v3.0.0

**Preparación** (rama `chore/h0-preparar-cierre`, `Refs #36`)

*Hecha el 2026-12-03, en local (WSL2), con Claude Code (Sonnet 5.5, modo plan y después auto, modo
manual), a partir de un encargo de Pedro con D1–D5, fuera de `/implementar`: la rama de la tarea
(`chore/h0-cierre`) es la del PR de cierre. Sin fichero de decisiones: van en el PR. Pedro aprobó el
plan con P1–P4 (2026-12-03T10:27:34Z).*

- **Versión 3.0.0 (D1):** en `pyproject.toml` (y `uv.lock`) y en `plugin.json`; el test que exigía que
  `plugin.json` no la llevara exige ahora que sea la del paquete, y el marketplace sigue sin ninguna
  (P1). Desde aquí el plugin solo se actualiza en los proyectos cuando sube esa versión: lo dice
  `diseno.md` («Plugin de Claude Code»), no `abiertas.md`, porque no es una pregunta abierta (P2).
- **Skill `hola` retirada (D2):** el paso «Claude Code» de la capa nube pide mirar que
  `claude plugin list` muestra `menairos@menairos` habilitado (lo que vio la prueba C de T-04). Las
  menciones históricas (1.6, 6.5, este anexo, `hito-1-notas.md`) se quedan (P3).
- **`/sincronizar` en `diseno.md` (D3):** en los comandos del plugin, la orden de la CLI y la fila de
  los flujos (P4).
- **`$id` de los esquemas (D4):** no se fija a la etiqueta con `v3.0.0`; queda para el H1.
- `informe.md` no se toca (D5): lo genera `/cerrar-hito 0`.

**Pendiente**

- El cierre con `/cerrar-hito 0`, que completa esta entrada.
- El parche v3.0.1 sube la versión en `pyproject.toml` y en `plugin.json`.
- Entre la fusión de este PR y `cierre --aprobar`, `spec nuevo` escribe `version = "3.0.0"` y fija el
  marketplace a `v3.0.0`, que aún no existe.
- **Para el H1:** nada impide publicar una etiqueta sin subir la versión del paquete y del plugin (el
  test solo exige que coincidan); `cierre` podría comprobar que la etiqueta nueva es `v` + esa versión.

**Revisión** (`/code-review` medio, 5 hallazgos, clasificados antes de corregir)

- **Corregido 1:** el test del borrador de `menairos.toml` comparaba con `semver(__version__)`, la misma
  función que prueba: vuelve al literal (`3.0.0`).
- **Anotado 1:** la etiqueta sin subir la versión, en «Pendiente» para el H1.
- **Sin cambiar 3:** la ventana hasta `v3.0.0` estaba en el plan; que este repo (con `3.0.0-dev` en
  `menairos.toml` hasta el cierre) no reciba cambios del plugin sin subir la versión es D1; el árbol de
  1.3 es el del arranque y ya no listaba todas las skills.
