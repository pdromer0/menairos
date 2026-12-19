# Menairos — preparación del hito 2 (especificación dinámica y web)

> Entrada de `/crear-spec --siguiente` para el H2, junto con el informe del H1 (`v3.1.0`) y el del
> hito 1 del piloto (`pdromer0/recreativa`, `docs/specs/hito-1/informe.md`, `v0.1.0`). Recoge los
> temas grandes discutidos con Pedro antes de especificar. No es la especificación: las tareas, los
> criterios de aceptación y la demo los fija `/crear-spec`.
>
> Base: el hito 1 del piloto, sus lecciones (#131 a #133), su evaluación y las debilidades que dejó
> al especificarse y al construirse (anexos A y B). Menairos en la **v3.1.1** (`ccd5e4d`, etiqueta
> comprobada en un clon del repo el 2026-12-19).
>
> Cada tema: lo decidido, lo descartado y lo que queda por verificar. Preparación cerrada el
> 2026-12-19; lo que sigue abierto está en «Para `/crear-spec --siguiente`» y en «Por verificar».
>
> Última actualización: 2026-12-19

## Índice

| # | Tema | Estado |
| --- | --- | --- |
| 1 | Alcance | ✅ cerrado (2026-12-19) |
| 2 | Especificación dinámica (E) | ✅ cerrado (2026-12-19) |
| 3 | Capacidad web (W) | ✅ cerrado (2026-12-19); Docker, según TW-0 |
| 4 | Arreglos heredados del hito 1 del piloto | ✅ cerrado (2026-12-19), con los valores de la evaluación |
| 5 | Orden y tramos | ✅ cerrado (2026-12-19) |
| 6 | Cómo se construye | ✅ cerrado (2026-12-19) |
| 7 | Demo y criterios de salida | ✅ cerrado (2026-12-19) |
| 8 | El piloto web | 🔄 el producto se decide al llegar al piloto |
| 9 | `recreativa` | ✅ cerrado (2026-12-19) |
| 10 | Versión | ✅ cerrado (2026-12-19) |
| A | Anexo: debilidades del piloto que se citan | — |
| B | Anexo: lo que dejó el hito 1 del piloto | — |

**Nombres usados aquí:** las tareas son TH-n (heredados), TE-n (especificación) y TW-n (web). Las
clases del solucionador llevan nombre y no número, para no chocar con las debilidades P-01…P-16 del
piloto (anexo A) ni con los avisos D05 o E15 de la CLI. Los ids de hallazgos (V1 R-08, V2 R-03…)
son los de las tres validaciones de `recreativa` («Decisiones de Pedro» de su
`docs/specs/hito-1.md`).

## 1. Alcance

**Decisión de Pedro (2026-12-19): el H2 es especificación dinámica (E) + capacidad web (W) +
arreglos heredados del hito 1 del piloto, y después un piloto web que lo pruebe.**

**Fuera del H2:**

| Pieza | Cuándo |
| --- | --- |
| Adoptar proyectos ya existentes (entender, auditar, mejorar, también repos ajenos con fork) | Otra fase de Menairos, después del H2 |
| Puesta en producción y CD | Fase 2 de la web |
| Extra `servicios` con Docker | Entra en el H2 solo si TW-0 sale bien; si no, fase 2 |
| Paralelismo 2, ver el progreso de una sesión, estimación de tiempo y coste, Codex como check | «Más adelante», con sus disparadores |
| `/actualizar-menairos` (CU-12) | Para migrar `recreativa` basta un procedimiento en el manual |
| Ideas del primer borrador (estructura de `write-spec`, EARS, `speckit.clarify` como pieza aparte) | Descartadas por ahora: no mejoran lo que ya tiene Menairos (tema 2.7) |

**Regla de trabajo nueva (Pedro, 2026-12-19):** para cada funcionalidad nueva de Menairos se
investiga si existen skills o plugins aprovechables, se evalúa su seguridad y su encaje, y se
presentan opciones: usar uno tal cual, adaptarlo (copia fijada a un commit) o desarrollarlo.

## 2. Especificación dinámica (E)

**Objetivo:** que especificar un hito le cueste a Pedro **menos de una hora** (en `recreativa`,
más de 3 h, casi todo de mensajero) y que lo menor lo decidan los agentes, con un único informe.

### 2.1 Qué decide solo el solucionador y qué llega siempre a Pedro

**Decisión de Pedro (2026-12-19): lista cerrada y escrita.**

| Clase | Lo decide | Qué hace | Ejemplo del piloto |
| --- | --- | --- | --- |
| `ya-cubierto` | Solucionador | Descarta citando dónde está cubierto | V1 R-08, V1 R-32 |
| `detalle` | Solucionador | Lo pasa a criterio de la tarea o lo descarta con «lo resuelve la tarea» | V1 R-11, V2 R-03 |
| `refuerza` | Solucionador | Hueco que **refuerza** una regla de Pedro: añade una frase a la spec | V1 R-06, V1 R-07 |
| `contradiccion-interna` | Solucionador | Sin efecto visible: elige la versión coherente con las decisiones de Pedro | V1 R-33 |
| `jurisprudencia` | Solucionador | Ya respondido por una decisión anterior de Pedro: la aplica citándola | Marca 0, ↓ contra el suelo |
| `mejora` | Solucionador | Solo si cabe en el presupuesto (2.3); si no, la descarta con su motivo | V2 R-27 a R-32 |
| `contradice-pedro` | **Pedro** | Contradice una decisión de Pedro o la preparación del hito | — |
| `alcance-coste-autonomia` | **Pedro** | Cambia el alcance, el coste (cuota o euros) o la autonomía (qué pasa por Pedro, qué tarea es crítica) | V2 R-05 |
| `riesgo` | **Pedro** | **Cambia** una regla de Pedro sobre datos o seguridad, o es difícil de revertir | V1 R-37, V1 R-24 |
| `opciones` | **Pedro** | Dos opciones razonables con efecto distinto para quien usa el producto | V1 R-13 |
| `no-converge` | **Pedro** si la simplificación toca alguna de las cuatro anteriores; si no, el solucionador | La misma pieza con hallazgos en dos vueltas seguidas: para y propone simplificar | V1 R-37 |
| `duda` | **Pedro** | El solucionador no sabe clasificarlo | — |

Con esta lista, de unos 75 hallazgos de `recreativa` habrían llegado a Pedro 4 o 5, los mismos que
se contaron al evaluar las validaciones el 2026-12-18 (anexo B.1).

### 2.2 El bucle

**Decisión de Pedro (2026-12-19):**

| Vuelta | Qué revisa Codex | Qué hace el solucionador |
| --- | --- | --- |
| 1 · Completa | Toda la especificación | Clasifica (2.1), aplica lo delegable, relee su propio arreglo y pasa la capa 1 (`spec validar`) antes de seguir |
| 2 y 3 · De cambios | Solo el diff de la vuelta anterior y las secciones que toca | Igual |
| Final · Completa | Toda la especificación otra vez | Los bloqueantes delegables que salgan se arreglan y Codex revisa solo ese diff, una vez (la vía corta de la v3.1.1). Lo que siga abierto va al informe como «sin resolver» |

- **Paradas:** una vuelta de cambios sin bloqueantes salta a la final; como mucho 4 vueltas más la
  revisión corta; si los bloqueantes no bajan entre dos vueltas seguidas, para y escala; `no-converge`
  por pieza.
- **Piezas congeladas:** un hallazgo de Pedro no para el bucle, pero si toca el diseño de una pieza,
  esa pieza no se parchea y lo que diga el revisor sobre ella se aparca hasta la respuesta de Pedro.
- **Tras la respuesta de Pedro:** se aplican sus decisiones y Codex revisa solo lo que cambian. No se
  valida desde cero (P-10) ni se repite el bucle.
- **Dónde:** una sesión de `/validar-spec` en local que llama a Codex en cada vuelta. Estimación, sin
  medir: 1–1,5 h de reloj sin Pedro y unos 15–20 min suyos con el informe. Unas 4 revisiones de la cuota
  de Codex Pro por especificación; se mide en la demo.

### 2.3 Qué contiene la especificación

**Decisión de Pedro (2026-12-19): cinco reglas, que conocen el redactor, Codex y el solucionador.**

1. **Nivel de detalle:** la spec dice **qué** debe pasar; el **cómo** lo decide quien implementa.

   | Va en | Qué |
   | --- | --- |
   | `producto.md` / `diseno.md` | Lo que ve el usuario, las decisiones de fondo, los contratos entre piezas y las invariantes |
   | `hito-N.md` | Lo que comparten las tareas: interfaces, tablas de estados y reglas visibles |
   | Criterios de cada tarea | Comportamiento comprobable con un test o una orden |
   | Nada (lo decide quien implementa) | Nombres internos, métodos auxiliares, cómo se controla el tiempo o se espía en un test |

2. **Bloqueante, solo en cuatro casos:** B1, el agente no puede hacerlo bien con lo escrito (falta un
   contrato o una regla visible); B2, haría otro producto (contradice `producto.md` o el alcance); B3,
   se pierden datos o se abre un riesgo de seguridad; B4, un criterio es imposible o contradictorio. Lo
   demás es mejora o «lo resuelve la tarea». Va en el encargo de Codex.
3. **Presupuesto de mejoras:** solo las que cuestan una frase o un criterio y evitan un fallo probable,
   y **como mucho 5 aceptadas por vuelta**.
4. **Tablas de estados** obligatorias desde la fase 5 para todo lo que tenga dos estados o más
   (pantallas, flujos, almacenes; en web, también las páginas con formularios): estado × evento → qué
   pasa y a qué estado va. La capa 1 comprueba que no haya celdas vacías.
5. **Tamaño de las tareas:** Codex marca una tarea como «grande» si tiene más de 8 criterios o más de
   una pieza con estados nueva; si la marca dos vueltas seguidas, el solucionador la parte (es
   delegable salvo que cambie qué tareas son críticas). Los umbrales se ajustan con los turnos reales
   del informe de cada hito (en el hito 1 del piloto, hasta 229 turnos).

### 2.4 Quién hace de solucionador

**Decisión de Pedro (2026-12-19): un subagente aparte, `solucionador-spec`, con Opus `high` y
contexto limpio.** Recibe solo los hallazgos, la especificación, las «Decisiones de Pedro»
anteriores y la preparación del hito. Lo que se le escape lo caza Codex en la vuelta final completa.

**Descartado:** la propia sesión de `/validar-spec` (arrastra lo hablado y defiende lo que escribió)
y Codex como solucionador (revisaría sus propios arreglos y se perdería la mirada independiente).

### 2.5 El informe final

**Decisión de Pedro (2026-12-19): un solo documento.**

0. **Resumen:** vueltas, hallazgos, cuántos de Pedro, tiempo y paradas que saltaron.
1. **De Pedro:** contexto en dos líneas, opciones con su consecuencia y una recomendación.
2. **Resuelto:** una línea por hallazgo (qué era, qué se hizo, en qué se apoya), agrupado por clase.
3. **Sin resolver:** con el motivo.

- **Respuestas en bloque y en texto** (`V4-R-13: b`, `revoco V4-R-12: …`). Revocar reabre lo que
  dependía de ello, y la pasada corta lo revisa.
- **Ids con prefijo por validación** (V1-, V2-…): cierra P-13.
- **«Decidido por: solucionador» o «decidido por: Pedro»** en cada decisión; todas sirven de
  jurisprudencia.
- **El porcentaje revocado mide el acierto del solucionador** y va al informe del hito.

### 2.6 `/crear-spec` más rápido y los cambios como diff

**Decisión de Pedro (2026-12-19):**

- **Fases del producto** (qué es, para quién, qué entra y qué no): conversación con Pedro, pero el
  agente propone las respuestas en bloque y Pedro corrige. Las preguntas de Pedro se juntan al final de
  estas fases, antes de las técnicas.
- **Fases técnicas** (stack, diseño, tareas): las redacta el agente con la lista de 2.1; lo de Pedro
  llega en una sola lista.
- **Cambios como diff** (idea de OpenSpec): con `--siguiente` o al reabrir, el cambio se escribe aparte
  como «añadido / modificado / quitado» sobre `producto.md` y `diseno.md`; el bucle revisa el diff y lo
  que toca, y al aprobarse se fusiona. Es la base de la futura adopción de proyectos.
- **Las skills se pasan el trabajo** sin Pedro: el bucle va dentro de `/validar-spec`, y reabrir una
  fase no obliga a reconfirmar las que no cambian.

Estimación para un hito como el de `recreativa`: unos 30–40 min en `/crear-spec` y 15–20 con el
informe.

### 2.7 Lo que ya existe (regla del tema 1)

| Candidato | Qué es | Decisión |
| --- | --- | --- |
| OpenSpec (Fission-AI, CLI de npm, MIT) | Cada cambio en su carpeta (propuesta, specs, diseño, tareas), con los cambios como diff | No como herramienta (choca con los contratos de Menairos y añade Node); **se toma la idea de los diffs** |
| spec-kit (GitHub, CLI de Python) | Desarrollo guiado por especificación; `/speckit.clarify` hace como mucho 5 preguntas con una opción recomendada | No como herramienta (necesita su estructura `.specify/`); las preguntas de Pedro se juntan al final de las fases de producto (2.6) |
| superpowers (`brainstorming`, `writing-plans`) | Skills de conversación guiada y planes | No: `brainstorming` pretende intervenir antes de casi cualquier cambio y competiría con `/crear-spec` |
| Product Management de Anthropic (`write-spec`, Apache-2.0) | PRD con historias de usuario, prioridades y métricas | No: la plantilla `producto.md` ya tiene casi la misma estructura |
| BMAD | Método entero con agentes analista, PM, arquitecto… | No: compite con Menairos y alarga la conversación |
| Skills de requisitos EARS (comunidad) | Requisitos con molde «CUANDO… DEBE…» | No: los criterios de `recreativa` ya eran comprobables; añade formalidad y texto |

Ninguno trae un decisor que resuelva solo lo menor y escale lo crítico: lo propio de Menairos.

### 2.8 Lo que cubre

- **Del piloto:** P-07, P-10, P-11 y P-13 (anexo A).
- **De lo visto al especificar `recreativa`** (anexo B.1): la especificación que baja demasiado al
  detalle y engorda; los componentes con estados descritos con frases; parchear en vez de simplificar;
  las tareas sin una medida de tamaño; los arreglos de una vuelta que crean los bloqueantes de la
  siguiente; «bloqueante» demasiado amplio; validar desde cero y un ciclo sin final garantizado; la
  jurisprudencia sin usar; Pedro de mensajero; las skills que no se pasan el trabajo y las fronteras
  porosas entre fases; los ids que chocan; la revisión de cierre de la misma familia que el redactor; y
  la medida del decisor, contaminada si la recomendación llega antes que la decisión de Pedro.
- **Fuera de E:** el conocimiento técnico de los agentes (comprobar las API, documentación sin red,
  dependencias instaladas antes de la sesión) va en el tema 4 (P-08) y en TW-1 (P-03).

### 2.9 Tareas aproximadas

| # | Tarea | Coste |
| --- | --- | --- |
| TE-1 | Reglas de contenido (2.3) en las plantillas de documentos, en `/crear-spec` y en el encargo de Codex | S–M |
| TE-2 | Capa 1: tablas de estados sin celdas vacías, ids con prefijo, esquema del informe nuevo, y la CLI lee **los dos formatos** del informe (tema 10) | M |
| TE-3 | Subagente `solucionador-spec` con la lista de 2.1 y la búsqueda en las decisiones anteriores | M |
| TE-4 | El bucle en `/validar-spec`: vueltas, paradas, piezas congeladas, revisión corta y pasada tras la respuesta | L |
| TE-5 | Informe final, respuestas en bloque, revocación y «decidido por» | M |
| TE-6 | `/crear-spec` con propuestas en bloque | M |
| TE-7 | Cambios como diff con `--siguiente` y al reabrir, y su fusión al aprobar | L |
| TE-8 | Métricas de la especificación en el informe del hito: tiempo de Pedro, vueltas, hallazgos, escalados y revocados | S |
| TE-9 | En la demo (tema 7): especificar un hito real con el bucle | — |

**Qué se rompe:** solo el formato del informe de revisión, que la CLI lee para el aviso E15; se
evita con TE-2. `recreativa` no se ve afectada hasta su próxima especificación. Ningún cambio en
GitHub; Codex sigue haciendo falta en local.

**Abierto, se mide en la demo:** el tope de 5 mejoras, la regla de tarea grande y el coste de Codex.

## 3. Capacidad web (W)

**Objetivo:** que Menairos construya aplicaciones web con front y back como hoy construye proyectos
Python: especificadas, implementadas en automático y comprobadas.

| Fase 1 (H2) | Fase 2 (después) |
| --- | --- |
| Front en TypeScript, back en el lenguaje que elija la spec, datos en SQLite o, si TW-0 sale bien, en un servicio con Docker. Funciona en local, en el CI y en la sesión automática | Docker (si no entra en la fase 1), puesta en producción y CD |

### 3.1 Decisiones de Pedro (2026-12-19)

1. **Sin puesta en producción** en el H2.
2. **Docker, condicionado:** la primera tarea web (TW-0) verifica si un paso del workflow, sin modelo,
   puede arrancar los servicios antes de la sesión y si la sesión llega a ellos por `localhost` dentro
   del *sandbox*. Si sí, Docker entra (TW-8); si no, SQLite con el acceso a datos detrás de una capa, y
   Docker a la fase 2. **El agente nunca lanza Docker ni ve su socket.**
3. **Lenguaje fijo por plantilla, framework abierto:** la plantilla fija el lenguaje y sus herramientas;
   el framework lo elige la especificación en la fase 4, con un ADR. La plantilla trae una
   recomendación por defecto, probada en el primer proyecto web, de la que la fase 4 puede apartarse
   justificándolo.
4. **El contrato de `typescript-node` son scripts del `package.json`** (`lint`, `typecheck`, `test`,
   `test:e2e`, `build`), no herramientas concretas. El gestor de paquetes y las herramientas se eligen
   con fuentes al construir la plantilla, no de memoria.
5. **Plugins de terceros fijados a un commit**, con una regla de admisión: el conocimiento entra; los
   guardarraíles entran tras revisar su código (sus hooks corren fuera del *sandbox*); los procesos no
   entran como flujo, se reaprovechan sus piezas o ideas.

**Decisión del chat, anunciada:** el lenguaje del back lo elige cada proyecto entre las plantillas que
haya (`python-uv` o `typescript-node`); por eso entra el soporte de repos con dos lenguajes (TW-3).

**Descartado:** un stack cerrado (React + TypeScript + Vite + FastAPI + PostgreSQL + Docker) como
única opción; dar al agente acceso a Docker dentro del *sandbox*.

### 3.2 Lo que hay hoy (comprobado en el clon de `ccd5e4d`, 2026-12-19)

- `menairos.toml` admite varias plantillas (`stack.plantillas` en `menairos.schema.json`), y
  `python-uv` se declara como `tipo = "lenguaje"` sobre `base`.
- `sesion.yml` solo instala dependencias de Python antes de la sesión (`uv sync --frozen`).
- La red de la sesión solo deja leer `pypi.org` (`ALWAYS_DOMAINS`, `session_settings.py`) y los
  dominios de documentación de cada plantilla.
- La sesión carga solo el plugin de Menairos (`plugin_marketplaces: /usr/local/lib/menairos/repo`,
  `plugins: menairos@menairos`, `sesion.yml`).
- El extra `servicios` no está construido.

**Sobre Docker (consultado el 2026-12-19):**

- La imagen Ubuntu 24.04 de los runners de GitHub (versión 20261122.23.1) trae Docker 28.0.4 y
  Compose 2.38.2. Fuente: su ficha en `actions/runner-images`.
- La documentación del *sandbox* de Claude Code bloquea los sockets Unix y advierte de que permitir
  `/var/run/docker.sock` da acceso al sistema anfitrión.
- Docker en las sesiones en la nube (Claude Code y Codex) está sin verificar.

### 3.3 Lo que ya existe (regla del tema 1)

| Necesidad | Opciones | Decisión |
| --- | --- | --- |
| Comprobar la interfaz con un navegador | a) Plugin `playwright` (MCP de Microsoft); b) skill `webapp-testing` (`anthropics/skills`: scripts de Playwright en Python con `with_server.py`); c) `test:e2e` propio en la plantilla | **c** como comprobación ✅ en la N3 y el CI; **b** como conocimiento para depurar y sacar capturas; **a** solo en manual (los MCP locales corren fuera del *sandbox*) |
| Inteligencia de código TypeScript | Plugin `typescript-lsp` (Anthropic; necesita el servidor de lenguaje de TypeScript) | Recomendado por la plantilla solo en manual y didáctico; en automático lo cubre `typecheck` |
| Diseño visual | Skill `frontend-design` (Anthropic) | Entra en la plantilla web |
| Avisos de seguridad al editar | Plugin `security-guidance` (Anthropic; hooks) | Se evalúa en TW-7: qué aporta frente a `revisor-pr` y CodeQL, y qué ejecuta su hook |
| Explorar y diseñar sobre código existente | Agentes de `feature-dev` (Anthropic) | Para la fase de adopción |
| La plantilla | — | Propia: ningún plugin sustituye el contrato (N1, N3, permisos, comprobaciones deliberadas) |

### 3.4 Tareas aproximadas

| # | Tarea | Coste |
| --- | --- | --- |
| TW-0 | Verificación: servicios arrancados por el workflow, `localhost` desde el *sandbox*, navegadores sin red, registro de npm | M |
| TW-1 | La sesión para cualquier stack: cada plantilla declara cómo instala, su registro y sus navegadores (`uv sync` sigue igual) | M |
| TW-2 | Plantilla `typescript-node`: scripts del contrato, N1/N3, permisos, comprobaciones deliberadas y CI | L |
| TW-3 | Repos con dos lenguajes: N3 combinada y `--comprobar` por propiedad de los ficheros | M |
| TW-4 | Comprobación con navegador: `test:e2e` en la N3 y capturas en el informe de cierre | M |
| TW-5 | `/crear-spec` para web: pantallas, flujos, contrato de la API, aspecto y tablas de estados (sobre TE-6) | M |
| TW-6 | Seguridad web: rutas protegidas en `politica`, secretos del back y lista para `revisor-pr` | S–M |
| TW-7 | Plugins de terceros fijados: el mecanismo en `menairos.toml` y en la sesión, `frontend-design` y `webapp-testing`; evaluación de `security-guidance` y `typescript-lsp` | M |
| TW-8 | Extra `servicios`, solo si TW-0 sale bien | L |
| TW-9 | `/preparar-entorno` en local: Node, navegadores y, si entra, Docker | S |
| TW-10 | En la demo (tema 7) y en el piloto web (tema 8) | — |

**Qué se rompe:** nada en `recreativa` si TW-1 conserva el `uv sync` (un test lo comprueba). Los
proyectos solo reciben los cambios al regenerar sus workflows finos.

## 4. Arreglos heredados del hito 1 del piloto

**Decisión de Pedro (2026-12-19): entran al principio, en una o dos tareas a mano (TH-1, TH-2), como
la T-02 del H1.** Los valores de las tres lecciones se fijan con la evaluación del hito 1 (tema 9).

| Arreglo | Origen | Por qué para el piloto web |
| --- | --- | --- |
| Tope de turnos por defecto, y que el run no quede en rojo si la tarea se entregó (ver antes por qué el contador llega a 229 con `--max-turns 125`) | Lección #131 | Las tareas web serán al menos igual de grandes |
| Ajustes del cierre: muestra mínima y límite de cuánto puede bajar un tope | Lección #132; `abiertas.md` | Volverían a proponer topes demasiado bajos |
| Guardar qué órdenes se deniegan (`permission_denials` trae la orden; hoy solo se cuenta por herramienta, `session_facts.py`) | Lección #133 | Con npm y los navegadores habrá denegaciones nuevas |
| Las líneas de métricas del PR las escribe el publicador | `abiertas.md` (disparador cumplido: «Plan aprobado» de T-04, sin dato) | Se pierden datos del informe |
| La pausa queda puesta al publicar; el arranque es explícito | P-16 | Si no, el hito arranca sin Pedro |
| `modulos.orquestador` y `modulos.auto_merge` sin efecto | P-09 | Trivial |
| La App antes del ruleset | P-14 | El repo del piloto es nuevo |
| Los secretos y la variable del automático en `/preparar-entorno` y en `--comprobar` | P-15 | Igual |
| Dominios de documentación en `menairos.toml` | P-08 | La sesión necesitará la documentación del framework web |
| El hook de formato no hace nada si falta `plantillas.txt` | P-12 | Trivial |

Instalar las dependencias antes de la sesión (P-03) va dentro de TW-1.

**Valores, tras la evaluación del hito 1 (decisión de Pedro, 2026-12-19):**

1. **Topes por defecto** (en `menairos.schema.json`, para todos los proyectos):

   | Clave | Hoy | Máximo visto en el hito 1 | Nuevo valor |
   | --- | --- | --- | --- |
   | `max_turnos.implementacion` | 100 (+25 de plan) | 229 | **250** (antes, averiguar por qué el contador llega a 229 con `--max-turns 125`) |
   | `max_turnos.revision` | 20 | 17 | **25** |
   | `timeout_min.implementacion` | 90 | 34 min | 90, sin cambio |
   | `timeout_min.revision` | 20 | 6 min | 20, sin cambio |
   | `sesiones_por_tarea` | 8 | 4 | 8, sin cambio |

2. **Ajustes del cierre:** subir, siempre; bajar, solo con **10 sesiones o más** del papel (hoy, 5),
   **como mucho un 25 % por cierre** y **nunca por debajo del valor por defecto**. Con esta regla, A3
   a A5 del hito 1 no se habrían propuesto.
3. **Denegaciones:** `metricas.json` guarda la orden de cada una, recortada y sin secretos, además del
   recuento. En el hito 1 se perdieron las 104: solo quedaba el recuento por herramienta.

## 5. Orden y tramos

**Decisión de Pedro (2026-12-19), con el criterio del chat:**

| Tramo | Tareas | Qué sale |
| --- | --- | --- |
| **H2.1 Base** | TH-1 y TH-2 · TW-0 · TE-1 | El piloto ya no tropieza con lo de `recreativa`, y se sabe si Docker entra |
| **H2.2 Especificación** | TE-2 · TE-3 · TE-4 · TE-5 · TE-6 · TE-7 · TE-8 | El bucle completo, probado en `menairos-prueba` |
| **H2.3 Web** | TW-1 · TW-7 · TW-2 · TW-3 · TW-4 · TW-6 · TW-5 · TW-9 · TW-8 (si TW-0 sale bien) | Un proyecto web que se prepara, se implementa y se comprueba |
| **H2.4 Demo y cierre** | La demo del tema 7 y el cierre | Las dos piezas juntas antes del piloto real |

- **Dependencias:** TW-0 primero (si Docker no entra, TW-8 desaparece); TE-2 y TE-3 → TE-4 → TE-5 y
  TE-7 → TE-8; TW-1 → TW-2 → TW-3 y TW-4; TW-5 necesita TE-6.
- **E antes que W:** E es lo que más tiempo de Pedro ahorra; W tiene más incógnitas, que TW-0 despeja
  al principio.
- **Tamaño:** unas 20 tareas, como el H1; unas 2 semanas de reloj.

## 6. Cómo se construye

**Decisión de Pedro (2026-12-19): construcción mixta.** La App no tiene permiso para tocar
`.github/workflows/`, donde vive la maquinaria del modo automático (`sesion.yml`, `publicar.yml`…),
así que esas tareas no pueden ir en automático.

| Modo | Tareas | Por qué |
| --- | --- | --- |
| **Automático** (unas 11) | TE-1 a TE-8, TW-2, TW-3, TW-5 y TW-9 | Skills, plantillas y CLI |
| **A mano** (`donde: local`, el orquestador se las asigna a Pedro; unas 9) | TH-1, TH-2, TW-0, TW-1, TW-4, TW-6, TW-7, TW-8 y la demo | Tocan `sesion.yml`, el *sandbox* o `politica` |

- Las sesiones automáticas usan Menairos **fijado a la v3.1.1**: no ejecutan el código que cambian.
- El tope de turnos se sube en el `menairos.toml` del repo, como en `recreativa` (A1), hasta que TH-1
  cambie el valor por defecto.
- Es un **segundo hito automático real**, en un proyecto más complejo que `recreativa`: sus datos van
  al informe del cierre.
- **Aprendizaje que iba al hito 2 de `recreativa`** (tema 9): las tareas a mano se reparten entre
  local y la nube, una se hace en didáctico (por ejemplo, TW-0) y una con Codex (cierra la pregunta de
  `abiertas.md` sobre si la N3 cabe en su tiempo máximo).

**Lo que hace Pedro en GitHub antes de la primera tarea automática** (45–60 min, como en
`recreativa`):

1. Instalar la App `menairos-agente` en `pdromer0/menairos`.
2. Poner los secretos `MENAIROS_APP_PRIVATE_KEY` y `CLAUDE_CODE_OAUTH_TOKEN` y la variable
   `MENAIROS_APP_CLIENT_ID`.
3. Generar los workflows finos, fijados a la v3.1.1.
4. Crear la política de Actions que permite `pull_request_target` a `revisar` y `politica`.
5. El ruleset de `main` pasa a exigir también `revision` y `politica`.

**Qué se rompe:** los PRs a mano también pasan por `revision` y `politica`; los que toquen rutas
protegidas quedan retenidos hasta `aprobado-pedro`.

> **Nota (2026-12-19, al especificar):** dos frases de este tema no cuadran con el código: los PRs a
> mano en `revision` y `politica`, y TW-2 en automático. Lo que vale está en «Decisiones de Pedro» de
> `hito-2.md` (P3 y P4).

**Descartado:** todo a mano (el doble de tiempo de Pedro) y todo en automático (imposible por el
permiso de workflows).

## 7. Demo y criterios de salida

**Decisión de Pedro (2026-12-19).** En un repo nuevo, `menairos-demo-h2`, una mini-web sintética de 3
o 4 tareas, con front en TypeScript y back en Python:

| # | Qué se comprueba | Tipo |
| --- | --- | --- |
| 1 | `/preparar-entorno` en automático con `base` + `python-uv` + `typescript-node`: la App antes del ruleset, los secretos pedidos, la pausa puesta y `--comprobar` en verde | ✅ |
| 2 | `/crear-spec` con propuestas en bloque; se mide el tiempo de Pedro | 👁 |
| 3 | `/validar-spec` con el bucle: termina solo, informe único, ids con prefijo; un hallazgo de Pedro sembrado a propósito le llega y no lo resuelve el solucionador | ✅ |
| 4 | Pedro responde en bloque y revoca una decisión; la pasada corta revisa solo lo cambiado | 👁 |
| 5 | El hito en automático: la N3 combinada y los tests con navegador pasan en la sesión | ✅ |
| 6 | Si TW-0 salió bien: el back usa una base de datos con Docker en el CI y en la sesión | ✅ |
| 7 | Arreglos del hito 1: ningún run en rojo por turnos, las denegaciones con su orden y las métricas completas | ✅ |
| 8 | `frontend-design` llega a la sesión, fijado a su commit | ✅ |
| 9 | El informe de cierre trae las métricas de la especificación y capturas de la web | ✅ |
| 10 | Pedro abre la web en su máquina y funciona como dicen las capturas | 👁 |

**Criterios de salida:**

1. La demo pasa entera en un repo nuevo, y Pedro solo interviene en los pasos 👁.
2. El tiempo de Pedro en especificar la demo, como mucho **45 minutos** (`/crear-spec` e informe).
3. `recreativa` no cambia: un test comprueba que la sesión de un proyecto solo Python hace lo mismo que
   antes.
4. Seguridad: nada de terceros corre fuera del *sandbox* en automático sin revisar y fijar, y la sesión
   nunca tiene el socket de Docker.
5. El informe del cierre recoge los datos de las tareas automáticas del propio H2.
6. La versión se publica con `/cerrar-hito 2 --aprobar`.

## 8. El piloto web

Después de publicar la v3.2.0, un producto web real se especifica con el bucle y se construye en
automático. En él nace de verdad la plantilla web (CU-11).

**Requisitos del producto:** útil para Pedro; pequeño (hito 1 de 5 a 8 tareas); front y back, y base
de datos si Docker entra; sin datos personales (repo público); con algo de criterio de producto.

**Candidatos** (decisión de Pedro, 2026-12-19: **se elige al llegar al piloto**):

| Producto | A favor | En contra |
| --- | --- | --- |
| a) Panel web del estado de Menairos (hitos, tareas, escalados y métricas leídos de GitHub) | Útil cada día; completa la «página visual del estado» aplazada; datos públicos. Recomendación del chat | Depende de la API de GitHub: tests con datos falsos y conexión en local |
| b) Planificador sencillo (menús o entrenamientos) con datos de ejemplo | CRUD clásico, el más fácil | En el repo, solo datos inventados |
| c) `recreativa` en el navegador | Compara con el piloto Python | Juegos difíciles de probar en el navegador |

**Umbrales en borrador** (se confirman al llegar al piloto):

| Criterio | Umbral |
| --- | --- |
| Tiempo de Pedro en especificar el hito 1 | ≤ 1 hora |
| Validaciones completas | 1, sin volver a `/crear-spec` |
| Lo que llega a Pedro | Solo lo de la lista de 2.1; se cuenta cuántos eran suyos de verdad |
| Revocaciones | ≤ 10 % de lo decidido por el solucionador |
| Hito 1 en automático, escalados, validación funcional, cuota y guardarraíles | Los mismos que en `recreativa` |

## 9. `recreativa`

**Decisión de Pedro (2026-12-19): se cierra y se evalúa su hito 1 antes de tocar Menairos, y su hito
2 se hace con la v3.2.0.**

1. **Cerrar el hito 1:** hecho el 2026-12-19 con la CLI 3.1.1. PR #21 fusionado por *squash*, `main` y
   la etiqueta `v0.1.0` en `19a64b5`, Release publicada. Marcas de Pedro: versión 0.1.0, las 2
   decisiones marcadas aceptadas, las 7 👁, A1 y A2 aceptados, A3 a A5 rechazados y tres lecciones,
   abiertas como issues `tipo:idea` en Menairos (#131 a #133). Sin N.1.
2. **Evaluar el hito 1:** hecho el 2026-12-19 (anexo B): los criterios de éxito del piloto
   (`hitos.md`, «Después: el piloto»), las 104 denegaciones (no recuperables) y los puntos de
   `abiertas.md` que se decidían «con el primer hito del piloto». De aquí salen los valores del tema 4
   y la línea base para el piloto web.
3. **Su hito 2, repartido:** lo que iba a probar `/implementar` (manual, local y nube, didáctico,
   Codex) se hace en las tareas a mano del H2 (tema 6); los escalados, reintentos y N.1 reales, en las
   automáticas del H2 o en el piloto web. `/crear-spec --siguiente` y las mejoras de los juegos se hacen
   después de la v3.2.0: segunda prueba del bucle (con cambios como diff, TE-7) y del procedimiento
   para migrar un proyecto a la versión nueva.

**Por qué antes:** cerrar con la misma CLI con la que se construyó (tras cada fusión del H2 se
reinstala la de desarrollo); las lecciones entran como issues; los arreglos heredados se hacen con
datos; y queda la línea base para comparar.

## 10. Versión

**Decisión de Pedro (2026-12-19): v3.2.0.** Es compatible si la CLI lee los dos formatos del informe
de revisión (requisito de TE-2); lo demás lo es (plantilla nueva, claves nuevas con valor por defecto,
proyectos Python sin cambios). Quitar `xhigh` y `max` del esquema sigue esperando a la v4.0.0
(`abiertas.md`).

## Para `/crear-spec --siguiente`

- **`docs/hitos.md`:** el contenido del H2 (temas 1 a 7) y, en «Más adelante», la adopción de
  proyectos (otra fase), la producción y CD (fase 2 de la web) y Docker si TW-0 no sale bien.
- **Contratos nuevos o que cambian:**
  - el informe de revisión (clases, ids con prefijo, «decidido por», los dos formatos);
  - el subagente `solucionador-spec`;
  - `menairos.toml` (dominios de documentación, plugins de terceros fijados, valores por defecto de
    los guardarraíles);
  - la plantilla `typescript-node` (scripts del contrato);
  - las métricas de la especificación en el informe del hito.
- **`docs/abiertas.md`:** poner al día las preguntas que se decidían con el primer hito del piloto,
  con la evaluación (anexo B.3).
- **Issues de las lecciones** (#131 a #133): los cierran las tareas de los arreglos heredados (TH-1 y
  TH-2).
- **Procedimiento para migrar un proyecto a la v3.2.0** (manual, tema 1): incluye quitar de su
  `menairos.toml` los topes que queden por debajo de los valores por defecto nuevos (en `recreativa`,
  `max_turnos.revision = 21`, de su A2).
- **Por decidir al especificar:** si la especificación del propio H2 aplica ya a mano las reglas de
  2.3 y mide la lista de 2.1 de forma limpia (Pedro decide primero y el chat enseña su clasificación
  después).

## Por verificar

- TW-0: `localhost` desde el *sandbox*, navegadores sin red, el registro de npm y Docker arrancado por
  el workflow.
- Docker en las sesiones en la nube (Claude Code y Codex).
- El código de `webapp-testing` y de `security-guidance` antes de admitirlos, y las licencias de cada
  plugin de terceros.
- `typescript-lsp` en automático.
- El coste en cuota de Codex por especificación.

## Anexo A. Debilidades del piloto que se citan

Anotadas durante el piloto (`recreativa`, 2026-12-15 a 19). Las que arregló la v3.1.1 (P-01, P-02,
P-05, P-06) y la que queda como idea (P-04) no se citan aquí.

| Id | Qué pasa | Dónde entra |
| --- | --- | --- |
| P-03 | Una sesión automática no tiene red: no puede añadir una dependencia que no esté ya en el `uv.lock` de `main` | TW-1 |
| P-07 | La revisión de cierre de `/validar-spec` podría ofrecerse otra vez al reanudar | Tema 2 (bucle con paradas) |
| P-08 | La sesión automática solo lee `pypi.org` y los dominios de la plantilla: la documentación de las librerías del proyecto queda fuera, y `menairos.toml` no deja añadir dominios | Tema 4 |
| P-09 | `modulos.orquestador` y `modulos.auto_merge` no tienen efecto, nadie avisa y el informe dice «inactivo» de algo que funciona | Tema 4 |
| P-10 | Volver a `/crear-spec` obliga a validar desde cero, aunque solo cambie una pieza | Tema 2 |
| P-11 | La especificación engorda en las piezas con más casos, y cada arreglo crea el siguiente hueco | Tema 2 |
| P-12 | El hook de formato falla en cada edición mientras no existe `scripts/stack/plantillas.txt` | Tema 4 |
| P-13 | Cada validación numera desde R-01, y los ids chocan con los de «Decisiones de Pedro» | Tema 2 |
| P-14 | `menairos entorno github` crea el ruleset ligado a la App antes de que esté instalada: 422 y `main` sin protección | Tema 4 |
| P-15 | `/preparar-entorno` y `--comprobar` no piden los secretos ni la variable del modo automático | Tema 4 |
| P-16 | Al publicar las tareas, el repaso puede arrancar el hito sin esperar a Pedro | Tema 4 |

## Anexo B. Lo que dejó el hito 1 del piloto

### B.1 La especificación

- **Tres ciclos** `/crear-spec` → `/validar-spec`; los dos primeros se rompieron en la revisión de
  cierre (V1 R-37 en el almacén; V2 R-34 y R-35 en la pantalla de juego). La V3 cerró limpia: 6 → 3
  bloqueantes y revisión corta sin hallazgos.
- **Unos 75 hallazgos; 4 o 5 eran de Pedro de verdad:** cómo se ven los récords (V1 R-13) y aceptar una
  sola ventana a cambio de un almacén más simple (V1 R-24 y R-37). El resto: qué se prueba y cómo,
  contradicciones internas sin efecto visible o preguntas que ya respondía una decisión anterior suya.
  Un hallazgo sobre datos es delegable si refuerza una regla de Pedro (V1 R-06, R-07) y suyo si la
  cambia (V1 R-37).
- **Tiempo de Pedro:** unos 80 min en `/crear-spec` y unas 2 h en `/validar-spec` (previsto: 45–60
  min), casi todo copiando hallazgos entre la sesión y el chat.
- **Lo que hizo converger la V3:** simplificar el diseño (una sola ventana, tabla de estados), el
  presupuesto en las mejoras y pasar los detalles de prueba a criterios de las tareas. Parchear no
  funcionó: el arreglo de cada ronda abría el hueco de al lado, y en la V3 los tres bloqueantes de la
  ronda 2 nacieron de frases del arreglo de la ronda 1.
- **Codex encontró fallos reales** que no vieron ni el redactor ni la revisión del chat (congelar
  `time.monotonic` bloquea asyncio; un temporizador duplicado al reiniciar; criterios imposibles).
- **Medida del decisor:** en la V1, el chat coincidió en 13 de 13 con Pedro, pero dio su recomendación
  antes: mide si convence, no si decide como él. Para medir limpio, Pedro decide primero.

### B.2 Criterios de éxito del piloto (evaluados el 2026-12-19, tras el cierre)

| Criterio | Resultado | ¿Cumple? |
| --- | --- | --- |
| Hito 1 completado en automático | 8 de 8 tareas fusionadas por la App, ninguna a mano | ✅ |
| Escalados (≤ 3, justificados) | 0. El camino del escalado queda sin probar | ✅ |
| Validación funcional | 18/18 ✅ y 7/7 👁, sin N.1. Pedro probó los juegos de forma global, no punto por punto | ✅ con matiz |
| Decisiones marcadas aceptadas (≥ 80 %) | 2 de 2. Solo 2 marcadas de 64 decisiones del agente | ✅ con matiz |
| Tiempo de Pedro | Hito 0, unas 4 h 10 min (casi 3 h en especificar); hito 1, unos 15 min más el cierre (unas 2,5 h de reloj, con mucha espera). Sin dato del método v2 para comparar | 🟡 |
| Cuota | Unos 7 puntos de la cuota semanal de Max en todo el hito 1, sin bloqueos. `sesiones_dia = 20` en este proyecto (15 por defecto) | ✅ |
| Guardarraíles | El tope de turnos saltó en 8 de 18 sesiones sin un problema real y dejó runs en rojo; los ajustes propusieron bajadas sin margen (A3 a A5) | ❌ |

**Datos del hito 1:** unas 5 h de reloj (2026-12-18 19:50 → 19-12 01:03), 18 sesiones, 3 h 37 min y
1313 turnos; una corrección (T-04) y ningún escalado. Las 104 denegaciones no se pueden recuperar: el
artefacto de cada sesión solo guarda el recuento por herramienta (`metricas.json`), y las órdenes
estaban en el fichero de ejecución de la acción, que no se sube ni va al log (`sesion.yml` y `menairos
salida completar`, v3.1.1).

**Conclusión:** el método construye un hito solo, rápido y con poca cuota. Fallan los guardarraíles,
mal calibrados, y el coste de especificar: casi 3 h de Pedro frente a 15 min en la implementación. Es
lo que atacan el tema 2 y el tema 4.

### B.3 Puntos de `abiertas.md` que se decidían con el primer hito del piloto

| Punto | Lo visto | Resultado |
| --- | --- | --- |
| El repaso y su cron irregular | Nada se quedó colgado; las tareas se encadenaron solas | Cerrado: funcionó. Un atasco real queda sin probar |
| Tope diario frente a sesiones locales | 18 de 20 sesiones el 18-12, sin sesiones locales a la vez | Abierto: sin probar |
| Versión instalada frente a la del informe | El cierre comprobó `0.1.0` | Cerrado: sin incidencias |
| Permiso Actions de la App en `--comprobar` | Ningún fallo de permisos | Cerrado: sin incidencias |
| *Sandbox* de Codex | Las tres validaciones del hito 0 corrieron sin bloqueos | Cerrado: sin incidencias |
| Ajustes a la baja agresivos | Sí: A3 a A5 | Cerrado: confirmado (#132, tema 4) |
| Métricas «ilegible» o «sin dato» | Una: «Plan aprobado» de T-04 | Cerrado: confirmado (tema 4) |
| Especificación o decisiones rotas a mitad de hito | Sobre el `main` final (`19a64b5`): `spec validar --hito 1`, sin errores ni avisos; `decisiones validar --hito 1`, 8 ficheros y 64 decisiones sin errores | Cerrado: no se rompen. La comprobación no entra en el CI |
