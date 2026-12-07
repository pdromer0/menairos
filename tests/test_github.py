"""Tests del envoltorio de gh api (T-07): argv, salida de --include, rutas, DELETE,
GraphQL, errores, reintentos y paginación.

Aquí el transporte es enlatado (una lista de respuestas); los tests contra el doble
de GitHub están en test_doble_github.py. Ningún test lanza gh.
"""

import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from doble_github import RealGitHubCall

from menairos import github
from menairos.github import (
    TRANSIENT_ERRORS,
    ForbiddenRequest,
    GhCli,
    GitHub,
    GitHubError,
    NetworkFailure,
    RateLimited,
    Request,
    Response,
    TimedOut,
    check_path,
    next_link,
    parse_include,
)

REPO = "repos/ejemplo/ejemplo"
QUITAR = f"{REPO}/issues/3/dependencies/blocked_by/4002"
QUITAR_ETIQUETA = f"{REPO}/issues/3/labels/en-curso"


class Enlatado:
    """Transporte que devuelve (o lanza) las respuestas dadas, en orden."""

    def __init__(self, *respuestas: Response | Exception) -> None:
        self.respuestas = list(respuestas)
        self.peticiones: list[Request] = []
        self.timeouts: list[float] = []

    def send(self, request: Request, timeout: float) -> Response:
        self.peticiones.append(request)
        self.timeouts.append(timeout)
        respuesta = self.respuestas.pop(0)
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


def ok(data: Any = None, status: int = 200, **cabeceras: str) -> Response:
    return Response(
        status, {k.replace("_", "-"): v for k, v in cabeceras.items()}, data
    )


def fallo(status: int, data: Any = None, **cabeceras: str) -> Response:
    return ok(data, status, **cabeceras)


def cliente(*respuestas: Response | Exception) -> tuple[GitHub, Enlatado, list[float]]:
    transporte = Enlatado(*respuestas)
    esperas: list[float] = []
    return GitHub(transporte, sleep=esperas.append), transporte, esperas


# ── GhCli: la orden y su salida ─────────────────────────────────────────────


class Ejecutor:
    """Sustituye a subprocess.run: anota la llamada y devuelve lo que se le dé."""

    def __init__(
        self,
        stdout: bytes = b"HTTP/2.0 200 OK\r\n\r\n{}",
        stderr: bytes = b"",
        returncode: int = 0,
        lanza: BaseException | None = None,
    ) -> None:
        self.salida = subprocess.CompletedProcess[bytes]([], returncode, stdout, stderr)
        self.lanza = lanza
        self.llamadas: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(
        self, argv: list[str], **kwargs: Any
    ) -> subprocess.CompletedProcess[bytes]:
        self.llamadas.append((argv, kwargs))
        if self.lanza is not None:
            raise self.lanza
        return self.salida


CABECERAS = [
    "--header",
    "Accept: application/vnd.github+json",
    "--header",
    "X-GitHub-Api-Version: 2022-11-28",
]


def test_argv_de_un_get_lleva_siempre_el_metodo() -> None:
    ejecutor = Ejecutor()
    GhCli(ejecutor).send(Request("GET", f"{REPO}/labels?per_page=100"), 30)
    argv, kwargs = ejecutor.llamadas[0]
    assert argv == [
        "gh", "api", "--method", "GET", "--include", *CABECERAS,
        "--", f"{REPO}/labels?per_page=100",
    ]  # fmt: skip
    assert kwargs["input"] is None


def test_argv_de_un_post_manda_el_cuerpo_por_stdin_en_json() -> None:
    ejecutor = Ejecutor(b"HTTP/2.0 201 Created\r\n\r\n{}")
    cuerpo = {"title": "T-01 · Ñandú", "labels": ["tipo:tarea"], "milestone": 1}
    GhCli(ejecutor).send(Request("POST", f"{REPO}/issues", cuerpo), 30)
    argv, kwargs = ejecutor.llamadas[0]
    assert argv == [
        "gh", "api", "--method", "POST", "--include", *CABECERAS,
        "--input", "-", "--", f"{REPO}/issues",
    ]  # fmt: skip
    assert (
        kwargs["input"]
        == (
            '{"title": "T-01 · Ñandú", "labels": ["tipo:tarea"], "milestone": 1}'
        ).encode()
    )


def test_ghcli_pasa_el_tiempo_maximo_y_no_pide_nada_por_terminal() -> None:
    ejecutor = Ejecutor()
    GhCli(ejecutor).send(Request("GET", "user"), 12.5)
    _, kwargs = ejecutor.llamadas[0]
    assert kwargs["timeout"] == 12.5
    assert kwargs["capture_output"] is True
    assert kwargs["check"] is False
    assert kwargs["env"]["GH_PROMPT_DISABLED"] == "1"


def test_tiempo_agotado_es_un_error_sin_codigo_http() -> None:
    ejecutor = Ejecutor(lanza=subprocess.TimeoutExpired(["gh"], 30))
    with pytest.raises(GitHubError, match="no respondió en 30 s") as error:
        GhCli(ejecutor).send(Request("GET", "user"), 30)
    assert error.value.status is None


def test_sin_gh_instalado_es_un_error_claro() -> None:
    ejecutor = Ejecutor(lanza=FileNotFoundError("gh"))
    with pytest.raises(GitHubError, match="No se encuentra gh") as error:
        GhCli(ejecutor).send(Request("GET", "user"), 30)
    assert error.value.status is None


def test_fallo_sin_linea_http_lleva_el_stderr_de_gh() -> None:
    ejecutor = Ejecutor(b"", b"error connecting to api.github.com\n", 1)
    with pytest.raises(GitHubError, match="error connecting") as error:
        GhCli(ejecutor).send(Request("GET", "user"), 30)
    assert error.value.status is None


def test_fallo_sin_linea_http_ni_stderr_lleva_el_codigo_de_salida() -> None:
    with pytest.raises(GitHubError, match="código de salida 4"):
        GhCli(Ejecutor(b"", b"", 4)).send(Request("GET", "user"), 30)


def test_un_error_http_sale_como_respuesta_aunque_gh_acabe_con_1() -> None:
    salida = (
        b"HTTP/2.0 404 Not Found\r\nX-Github-Request-Id: A\r\n\r\n"
        b'{"message":"Not Found"}'
    )
    respuesta = GhCli(Ejecutor(salida, b"gh: Not Found (HTTP 404)\n", 1)).send(
        Request("GET", f"{REPO}/labels/x"), 30
    )
    assert respuesta.status == 404
    assert respuesta.data == {"message": "Not Found"}


def test_ghcli_real_no_se_puede_lanzar_en_los_tests() -> None:
    """La fixture autouse lo impide: si no, este test llamaría a GitHub."""
    with pytest.raises(RealGitHubCall):
        GhCli().send(Request("GET", "user"), 30)


@pytest.mark.parametrize("fin", ["\r\n", "\n"], ids=["crlf", "lf"])
def test_parse_include_con_crlf_y_con_lf(fin: str) -> None:
    salida = fin.join(
        [
            "HTTP/2.0 200 OK",
            'Link: <https://api.github.com/x?page=2>; rel="next"',
            "X-Ratelimit-Remaining: 4999",
            "",
            '[{"name": "a"}]',
        ]
    )
    respuesta = parse_include(salida.encode())
    assert respuesta is not None
    assert respuesta.status == 200
    assert respuesta.header("link") == '<https://api.github.com/x?page=2>; rel="next"'
    assert respuesta.header("X-RateLimit-Remaining") == "4999"
    assert respuesta.data == [{"name": "a"}]


def test_parse_include_con_el_formato_real_de_gh() -> None:
    """Visto en la comprobación real de T-07 (gh 2.103.3): la línea de estado acaba
    en LF y las cabeceras en CRLF; un 404 sale igual por stdout aunque gh acabe con 1.
    """
    salida = (
        b"HTTP/2.0 404 Not Found\n"
        b"Access-Control-Allow-Origin: *\r\n"
        b"Content-Type: application/json; charset=utf-8\r\n"
        b"X-Ratelimit-Remaining: 4987\r\n"
        b"\r\n"
        b'{"message":"Not Found","documentation_url":'
        b'"https://docs.github.com/rest/issues/labels#get-a-label","status":"404"}'
    )
    respuesta = parse_include(salida)
    assert respuesta is not None
    assert respuesta.status == 404
    assert respuesta.header("X-RateLimit-Remaining") == "4987"
    assert respuesta.header("content-type") == "application/json; charset=utf-8"
    assert respuesta.data["status"] == "404"


def test_parse_include_junta_las_cabeceras_repetidas() -> None:
    respuesta = parse_include(b"HTTP/1.1 200 OK\nVary: Accept\nvary: Origin\n\n{}")
    assert respuesta is not None
    assert respuesta.header("Vary") == "Accept, Origin"


def test_parse_include_sin_cuerpo() -> None:
    respuesta = parse_include(b"HTTP/2.0 204 No Content\r\nServer: GitHub.com\r\n\r\n")
    assert respuesta is not None
    assert (respuesta.status, respuesta.data, respuesta.text) == (204, None, "")


def test_parse_include_con_un_cuerpo_que_no_es_json() -> None:
    respuesta = parse_include(b"HTTP/2.0 502 Bad Gateway\r\n\r\n<html>502</html>")
    assert respuesta is not None
    assert (respuesta.status, respuesta.data, respuesta.text) == (
        502,
        None,
        "<html>502</html>",
    )


@pytest.mark.parametrize("salida", [b"", b"{}", b"gh: algo\n\nHTTP/2.0 200 OK"])
def test_parse_include_sin_linea_de_estado(salida: bytes) -> None:
    assert parse_include(salida) is None


def test_response_pone_las_cabeceras_en_minusculas() -> None:
    respuesta = Response(200, {"Link": "x", "X-RateLimit-Reset": "1"})
    assert dict(respuesta.headers) == {"link": "x", "x-ratelimit-reset": "1"}
    assert respuesta.header("LINK") == "x"


# ── Rutas, GraphQL y DELETE ────────────────────────────────────────────────


@pytest.mark.parametrize(
    "ruta",
    [
        f"{REPO}/labels",
        f"{REPO}/labels/area%3Acontratos",
        f"{REPO}/issues?state=all&per_page=100",
        "user",
        "repositories/123/labels?page=2",
        f"{REPO}/labels/estado%3Arepo",
        f"{REPO}/labels/a:repository",
    ],
)
def test_rutas_validas(ruta: str) -> None:
    assert check_path(ruta) == ruta


@pytest.mark.parametrize(
    "ruta",
    [
        "",
        f"/{REPO}/labels",
        f"https://api.github.com/{REPO}/labels",
        "-X DELETE",
        "--method=DELETE",
        "repos/{owner}/{repo}/labels",
        f"{REPO}/labels/a b",
        f"{REPO}/labels\nx",
        f"{REPO}/labels\tx",
        f"{REPO}/labels/área",
        f"{REPO}/labels#x",
        f"{REPO}//labels",
        f"{REPO}/labels/",
        f"{REPO}/../../user",
        f"{REPO}/./labels",
        f"{REPO}/labels/estado:repo",
        f"{REPO}/labels/x:owner",
        "repos/:owner/:repo/branches/:branch",
    ],
    ids=[
        "vacia", "barra", "url", "guion", "opcion", "llaves", "espacio", "salto",
        "tabulador", "no-ascii", "almohadilla", "doble-barra", "barra-final", "puntos",
        "punto", "dos-puntos-repo", "dos-puntos-owner", "dos-puntos-branch",
    ],
)  # fmt: skip
def test_rutas_rechazadas(ruta: str) -> None:
    cli, transporte, _ = cliente()
    with pytest.raises(ForbiddenRequest, match="no válida"):
        cli.get(ruta)
    assert transporte.peticiones == []


@pytest.mark.parametrize(
    "ruta", ["graphql", "GraphQL", "graphql?query=x", "/graphql", "graphql/x"]
)
def test_graphql_se_rechaza(ruta: str) -> None:
    cli, transporte, _ = cliente()
    with pytest.raises(ForbiddenRequest, match="solo usa la API REST"):
        cli.post(ruta, {"query": "{ viewer { login } }"})
    assert transporte.peticiones == []


def test_un_repo_que_se_llama_graphql_no_es_graphql() -> None:
    cli, transporte, _ = cliente(ok([]))
    cli.get("repos/ejemplo/graphql/labels")
    assert transporte.peticiones[0].path == "repos/ejemplo/graphql/labels"


@pytest.mark.parametrize("metodo", ["DELETE", "delete", "Delete"])
def test_delete_permitido_quitar_un_blocked_by(metodo: str) -> None:
    cli, transporte, _ = cliente(ok(status=204))
    cli.request(metodo, QUITAR)
    assert transporte.peticiones == [Request("DELETE", QUITAR)]


@pytest.mark.parametrize("metodo", ["DELETE", "delete", "Delete"])
def test_delete_permitido_quitar_la_etiqueta_en_curso_de_un_issue(metodo: str) -> None:
    cli, transporte, _ = cliente(ok([]))
    cli.request(metodo, QUITAR_ETIQUETA)
    assert transporte.peticiones == [Request("DELETE", QUITAR_ETIQUETA)]


@pytest.mark.parametrize(
    "ruta",
    [
        f"{REPO}/issues/3/labels/necesita-pedro",
        f"{REPO}/issues/3/labels/aprobado-pedro",
        f"{REPO}/issues/3/labels/tipo%3Atarea",
        f"{REPO}/issues/3/labels/En-Curso",
        f"{REPO}/issues/3/labels/en%2Dcurso",
        f"{REPO}/issues/3/labels/en-curso2",
        f"{REPO}/issues/3/labels/en-curso-x",
        f"{REPO}/issues/3/labels/x-en-curso",
        f"{REPO}/issues/3/labels/en-curso/x",
        f"{REPO}/issues/3/labels/en-curso?x=1",
        f"{REPO}/issues/3/labels",
        f"{REPO}/issues/03/labels/en-curso",
        f"{REPO}/issues/0/labels/en-curso",
        f"{REPO}/labels/en-curso",
        f"{REPO}/issues/3/labels/x/../en-curso",
        f"x/{QUITAR_ETIQUETA}",
        f"{QUITAR_ETIQUETA}\n",
    ],
    ids=[
        "necesita-pedro", "aprobado-pedro", "tipo", "mayusculas", "codificada",
        "sufijo-numero", "sufijo-texto", "prefijo-texto", "tramo-de-mas", "consulta",
        "sin-nombre", "cero-numero", "numero-cero", "la-etiqueta-del-repo", "puntos",
        "prefijo", "salto",
    ],
)  # fmt: skip
def test_ningun_otro_delete_de_etiquetas_se_envia(ruta: str) -> None:
    """Solo la etiqueta «en-curso» de un issue: ni otra, ni la del repo."""
    cli, transporte, _ = cliente()
    with pytest.raises((ForbiddenRequest,), match="no borra nada|no válida"):
        cli.request("DELETE", ruta)
    assert transporte.peticiones == []


def test_el_aviso_del_delete_rechazado_cita_las_dos_excepciones() -> None:
    cli, _, _ = cliente()
    with pytest.raises(ForbiddenRequest) as error:
        cli.request("DELETE", f"{REPO}/issues/3")
    assert "«blocked by»" in str(error.value)
    assert "«en-curso»" in str(error.value)


@pytest.mark.parametrize(
    "ruta",
    [
        f"{REPO}/labels/tipo%3Atarea",
        f"{REPO}/milestones/1",
        f"{REPO}/issues/3",
        f"{REPO}/issues/3/dependencies/blocked_by",
        f"{QUITAR}/x",
        f"{QUITAR}?x=1",
        f"{REPO}/issues/3/dependencies/blocked_by/04002",
        f"{REPO}/issues/03/dependencies/blocked_by/4002",
        f"{REPO}/issues/3/dependencies/blocking/4002",
        f"x/{QUITAR}",
        "repos/ejemplo",
    ],
    ids=[
        "etiqueta", "milestone", "issue", "lista", "tramo-de-mas", "consulta",
        "cero-id", "cero-numero", "blocking", "prefijo", "repo",
    ],
)  # fmt: skip
@pytest.mark.parametrize("metodo", ["DELETE", "delete"])
def test_cualquier_otro_delete_se_rechaza_antes_de_llamar_a_gh(
    metodo: str, ruta: str
) -> None:
    cli, transporte, _ = cliente()
    with pytest.raises(ForbiddenRequest, match="no borra nada"):
        cli.request(metodo, ruta)
    assert transporte.peticiones == []


def test_delete_con_parametros_se_rechaza() -> None:
    cli, transporte, _ = cliente()
    with pytest.raises(ForbiddenRequest, match="no borra nada"):
        cli.request("DELETE", QUITAR, params={"x": 1})
    assert transporte.peticiones == []


@pytest.mark.parametrize("metodo", ["POST", "PATCH", "PUT", "DELETE", "patch"])
def test_un_cliente_de_solo_lectura_rechaza_toda_escritura(metodo: str) -> None:
    transporte = Enlatado()
    solo_lectura = GitHub(transporte, read_only=True)
    with pytest.raises(ForbiddenRequest, match="Solo se comprueba"):
        solo_lectura.request(metodo, QUITAR)
    assert transporte.peticiones == []


def test_un_cliente_de_solo_lectura_lee_y_pagina() -> None:
    transporte = Enlatado(ok({"id": 1}), ok([{"id": 2}]))
    solo_lectura = GitHub(transporte, read_only=True)
    assert solo_lectura.get(REPO) == {"id": 1}
    assert solo_lectura.get_all(f"{REPO}/labels") == [{"id": 2}]


FUSION = f"{REPO}/pulls/7/merge"
SHA = "0123456789abcdef0123456789abcdef01234567"
SQUASH = {"merge_method": "squash", "sha": SHA, "commit_title": "título"}


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("PUT", FUSION),
        ("put", FUSION),
        ("PUT", f"{REPO}/pulls/7/merge-async"),
        ("PUT", f"{REPO}/pulls/7/MERGE"),
        ("PUT", f"{REPO}/pulls/7/m%65rge"),
        ("PUT", "repositories/1234/pulls/7/merge"),
        ("POST", f"{REPO}/merges"),
    ],
)
def test_el_cliente_no_fusiona_por_defecto(metodo: str, ruta: str) -> None:
    transporte = Enlatado()
    with pytest.raises(ForbiddenRequest, match="La CLI no fusiona"):
        GitHub(transporte).request(metodo, ruta, body=SQUASH)
    assert transporte.peticiones == []


@pytest.mark.parametrize(
    ("metodo", "ruta", "cuerpo"),
    [
        ("PUT", FUSION, None),
        ("PUT", FUSION, {"merge_method": "squash"}),
        ("PUT", FUSION, SQUASH | {"sha": "abc"}),
        ("PUT", FUSION, SQUASH | {"merge_method": "merge"}),
        ("PUT", FUSION, {"sha": SHA}),
        ("POST", FUSION, SQUASH),
        ("PUT", f"{REPO}/pulls/7/merge-async", SQUASH),
        ("PUT", f"{FUSION}?x=1", SQUASH),
        ("POST", f"{REPO}/merges", {"base": "main", "head": "rama"}),
    ],
)
def test_con_permiso_solo_se_fusiona_por_squash_y_con_su_commit(
    metodo: str, ruta: str, cuerpo: Any
) -> None:
    transporte = Enlatado()
    with pytest.raises(ForbiddenRequest, match="La CLI no fusiona"):
        GitHub(transporte, allow_merge=True).request(metodo, ruta, body=cuerpo)
    assert transporte.peticiones == []


def test_con_permiso_se_envia_el_squash_y_leer_nunca_se_rechaza() -> None:
    transporte = Enlatado(ok({"merged": True}), ok({}))
    assert GitHub(transporte, allow_merge=True).put(FUSION, SQUASH) == {"merged": True}
    GitHub(transporte).get(FUSION)
    assert [p.method for p in transporte.peticiones] == ["PUT", "GET"]


ACTUALIZAR = f"{REPO}/pulls/7/update-branch"


@pytest.mark.parametrize(
    "ruta",
    [
        ACTUALIZAR,
        f"{REPO}/pulls/7/UPDATE-BRANCH",
        f"{ACTUALIZAR}?x=1",
        f"{REPO}/pulls/7/update%2Dbranch",
    ],
)
def test_sin_permiso_no_se_actualiza_una_rama(ruta: str) -> None:
    transporte = Enlatado()
    with pytest.raises(ForbiddenRequest, match="La CLI no actualiza ramas"):
        GitHub(transporte, allow_merge=True).put(ruta, {"expected_head_sha": SHA})
    assert transporte.peticiones == []


@pytest.mark.parametrize(
    ("metodo", "cuerpo"),
    [
        ("PUT", {}),
        ("PUT", None),
        ("PUT", {"expected_head_sha": "abc"}),
        ("POST", {"expected_head_sha": SHA}),
    ],
)
def test_con_permiso_solo_se_actualiza_con_la_cabeza_esperada(
    metodo: str, cuerpo: Any
) -> None:
    transporte = Enlatado()
    with pytest.raises(ForbiddenRequest, match="La CLI no actualiza ramas"):
        GitHub(transporte, allow_update_branch=True).request(
            metodo, ACTUALIZAR, body=cuerpo
        )
    assert transporte.peticiones == []


def test_con_permiso_se_envia_la_actualizacion() -> None:
    transporte = Enlatado(ok({"message": "Updating pull request branch."}))
    cliente = GitHub(transporte, allow_update_branch=True)
    cliente.put(ACTUALIZAR, {"expected_head_sha": SHA})
    assert [p.method for p in transporte.peticiones] == ["PUT"]


def test_con_solo_lectura_el_permiso_de_fusion_no_vale() -> None:
    transporte = Enlatado()
    with pytest.raises(ForbiddenRequest, match="Solo se comprueba"):
        GitHub(transporte, read_only=True, allow_merge=True).put(FUSION, SQUASH)
    assert transporte.peticiones == []


def test_la_credencial_de_git_vacia_antes_las_de_la_maquina() -> None:
    assert github.GIT_CREDENTIAL == (
        "-c",
        "credential.helper=",
        "-c",
        "credential.helper=!gh auth git-credential",
    )


def test_la_lista_de_delete_permitidos_tiene_dos_patrones() -> None:
    """Quitar un «blocked by» y quitar «en-curso»: uno más es una decisión de Pedro."""
    assert len(github._ALLOWED_DELETES) == 2  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("metodo", ["HEAD", "OPTIONS", "TRACE", "GETX"])
def test_metodos_no_admitidos(metodo: str) -> None:
    cli, transporte, _ = cliente()
    with pytest.raises(ForbiddenRequest, match="no admitido"):
        cli.request(metodo, "user")
    assert transporte.peticiones == []


def test_un_get_no_lleva_cuerpo() -> None:
    cli, transporte, _ = cliente()
    with pytest.raises(ForbiddenRequest, match="no lleva cuerpo"):
        cli.request("GET", "user", body={"x": 1})
    assert transporte.peticiones == []


def test_parametros_codificados() -> None:
    cli, transporte, _ = cliente(ok([]), ok([]))
    cli.get(
        f"{REPO}/issues", {"state": "all", "labels": "tipo:tarea,área x", "x": True}
    )
    cli.get(f"{REPO}/issues?state=all", {"page": 2})
    assert [p.path for p in transporte.peticiones] == [
        f"{REPO}/issues?state=all&labels=tipo%3Atarea%2C%C3%A1rea+x&x=true",
        f"{REPO}/issues?state=all&page=2",
    ]


@pytest.mark.parametrize("valor", [["tipo:tarea", "hito:0"], None, 1.5, {"a": 1}])
def test_un_parametro_que_no_es_texto_entero_ni_booleano_se_rechaza(
    valor: object,
) -> None:
    cli, transporte, _ = cliente()
    with pytest.raises(ForbiddenRequest, match="texto, entero o booleano"):
        cli.get(f"{REPO}/issues", {"labels": valor})
    assert transporte.peticiones == []


def test_el_tiempo_maximo_llega_al_transporte() -> None:
    transporte = Enlatado(ok({}))
    GitHub(transporte, timeout=7).get("user")
    assert transporte.timeouts == [7]


# ── Errores ────────────────────────────────────────────────────────────────


def _error(*respuestas: Response, metodo: str = "GET") -> GitHubError:
    cli, _, _ = cliente(*respuestas)
    with pytest.raises(GitHubError) as error:
        cli.request(
            metodo, f"{REPO}/labels", body={"name": "x"} if metodo != "GET" else None
        )
    return error.value


def test_404() -> None:
    error = _error(fallo(404, {"message": "Not Found"}))
    assert error.status == 404
    assert str(error) == (
        f"GitHub no encuentra {REPO}/labels (HTTP 404) en GET: "
        "no existe o el token no tiene acceso."
    )
    assert error.detail == {"message": "Not Found"}
    assert (error.method, error.path) == ("GET", f"{REPO}/labels")


def test_401() -> None:
    error = _error(fallo(401, {"message": "Bad credentials"}))
    assert error.status == 401
    assert "gh auth login" in str(error)


def test_403_sin_limite_de_uso_es_permiso_denegado() -> None:
    error = _error(fallo(403, {"message": "Resource not accessible by integration"}))
    assert not isinstance(error, RateLimited)
    assert str(error) == (
        f"Permiso denegado (HTTP 403) en GET {REPO}/labels: "
        "«Resource not accessible by integration»."
    )


def test_403_con_el_limite_agotado_da_la_hora_de_renovacion() -> None:
    error = _error(
        fallo(
            403,
            {"message": "API rate limit exceeded for user ID 1."},
            X_RateLimit_Remaining="0",
            X_RateLimit_Reset="1795780800",
        )
    )
    assert isinstance(error, RateLimited)
    assert error.status == 403
    assert error.reset_at == datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    assert error.retry_after is None
    assert str(error) == (
        f"Límite de uso de la API de GitHub alcanzado (HTTP 403) en GET {REPO}/labels; "
        "se renueva a las 12:00:00 UTC."
    )


def test_403_con_retry_after_es_el_limite_secundario() -> None:
    error = _error(fallo(403, {"message": "You have exceeded a secondary rate limit"},
                         Retry_After="60"))  # fmt: skip
    assert isinstance(error, RateLimited)
    assert error.retry_after == 60
    assert str(error).endswith("vuelve a intentarlo dentro de 60 s.")


def test_403_que_solo_lo_dice_en_el_mensaje() -> None:
    error = _error(fallo(403, {"message": "secondary rate limit"}))
    assert isinstance(error, RateLimited)
    assert str(error) == (
        f"Límite de uso de la API de GitHub alcanzado (HTTP 403) en GET {REPO}/labels."
    )


@pytest.mark.parametrize(
    "valor",
    ["²", "-5", "1e9", "", " ", "１２", "9" * 19],
)
def test_cabeceras_de_limite_raras_no_rompen_el_error(valor: str) -> None:
    error = _error(
        fallo(429, {"message": "x"}, X_RateLimit_Reset=valor, Retry_After=valor)
    )
    assert isinstance(error, RateLimited)
    assert (error.reset_at, error.retry_after) == (None, None)
    assert str(error) == (
        f"Límite de uso de la API de GitHub alcanzado (HTTP 429) en GET {REPO}/labels."
    )


def test_una_hora_de_renovacion_fuera_de_rango_se_ignora() -> None:
    error = _error(fallo(403, {"message": "x"}, X_RateLimit_Remaining="0",
                         X_RateLimit_Reset="99999999999999"))  # fmt: skip
    assert isinstance(error, RateLimited)
    assert error.reset_at is None
    assert str(error).endswith(f"en GET {REPO}/labels.")


def test_429() -> None:
    error = _error(fallo(429, {"message": "Too Many Requests"}, Retry_After="5"))
    assert isinstance(error, RateLimited)
    assert error.status == 429
    assert error.retry_after == 5


def test_422_con_el_detalle_de_github() -> None:
    error = _error(
        fallo(
            422,
            {
                "message": "Validation Failed",
                "errors": [
                    {"resource": "Label", "code": "already_exists", "field": "name"},
                    {"resource": "Issue", "field": "title", "code": "custom",
                     "message": "title is too long"},
                    "texto suelto",
                ],
            },
        ),
        metodo="POST",
    )  # fmt: skip
    assert error.status == 422
    assert str(error) == (
        f"GitHub rechaza los datos de POST {REPO}/labels (HTTP 422): "
        "«Validation Failed»; Label.name: already_exists; "
        "Issue.title: custom title is too long; texto suelto."
    )


def test_422_sin_errores() -> None:
    error = _error(fallo(422, {"message": "Validation Failed"}), metodo="POST")
    assert str(error) == (
        f"GitHub rechaza los datos de POST {REPO}/labels (HTTP 422): "
        "«Validation Failed»."
    )


@pytest.mark.parametrize("status", [500, 502, 503])
def test_5xx_en_una_escritura(status: int) -> None:
    error = _error(fallo(status), metodo="POST")
    assert error.status == status
    assert str(error) == (
        f"Error de GitHub (HTTP {status}) en POST {REPO}/labels. "
        "Mira https://www.githubstatus.com antes de buscar el fallo."
    )


def test_otro_4xx_con_el_mensaje_de_github() -> None:
    error = _error(fallo(409, {"message": "Conflict"}), metodo="POST")
    assert str(error) == f"GitHub respondió HTTP 409 en POST {REPO}/labels: «Conflict»."


def test_un_error_con_un_cuerpo_que_no_es_json_lleva_su_texto() -> None:
    error = _error(Response(400, {}, None, "Bad request"), metodo="POST")
    assert (
        str(error) == f"GitHub respondió HTTP 400 en POST {REPO}/labels: «Bad request»."
    )
    assert error.detail == "Bad request"


def test_un_get_con_un_2xx_que_no_es_json_es_un_error() -> None:
    cli, _, _ = cliente(Response(200, {}, None, "<html>"))
    with pytest.raises(GitHubError, match="no es JSON") as error:
        cli.get("user")
    assert error.value.status == 200


@pytest.mark.parametrize("metodo", ["POST", "PATCH", "PUT"])
def test_una_escritura_con_un_2xx_que_no_es_json_se_devuelve(metodo: str) -> None:
    """#70: GitHub la aceptó; quien necesite el dato lo vuelve a leer."""
    cli, transporte, esperas = cliente(Response(201, {}, None, "<html>"))
    respuesta = cli.request(metodo, f"{REPO}/labels", body={"name": "x"})
    assert respuesta.unreadable and respuesta.status == 201
    assert (len(transporte.peticiones), esperas) == (1, [])


def test_el_delete_con_un_2xx_que_no_es_json_tambien_se_devuelve() -> None:
    cli, _, _ = cliente(Response(200, {}, None, "ok"))
    assert cli.request("DELETE", QUITAR).unreadable


@pytest.mark.parametrize(
    ("respuesta", "ilegible"),
    [
        (Response(204, {}, None, ""), False),
        (Response(200, {}, None, "  \n"), False),
        (Response(200, {}, {"a": 1}, '{"a": 1}'), False),
        (Response(200, {}, None, "{cortado"), True),
    ],
    ids=["vacia", "solo-espacios", "json", "cortada"],
)
def test_que_respuesta_es_ilegible(respuesta: Response, ilegible: bool) -> None:
    assert respuesta.unreadable is ilegible


def test_un_204_sin_cuerpo_devuelve_none() -> None:
    cli, _, _ = cliente(ok(status=204))
    assert cli.delete(QUITAR) is None


# ── Reintentos ─────────────────────────────────────────────────────────────


def test_get_con_502_se_reintenta_hasta_3_veces_con_espera_creciente() -> None:
    cli, transporte, esperas = cliente(fallo(502), fallo(503), fallo(500), ok(["a"]))
    assert cli.get(f"{REPO}/labels") == ["a"]
    assert len(transporte.peticiones) == 4
    assert esperas == [1.0, 2.0, 4.0]


def test_get_con_4_fallos_5xx_seguidos_falla_tras_4_llamadas() -> None:
    cli, transporte, esperas = cliente(*[fallo(502)] * 4)
    with pytest.raises(GitHubError) as error:
        cli.get(f"{REPO}/labels")
    assert len(transporte.peticiones) == 4
    assert esperas == [1.0, 2.0, 4.0]
    assert error.value.status == 502
    assert "tras 3 reintentos" in str(error.value)


@pytest.mark.parametrize("metodo", ["POST", "PATCH", "PUT"])
def test_las_escrituras_no_se_reintentan(metodo: str) -> None:
    cli, transporte, esperas = cliente(fallo(502), ok({}))
    with pytest.raises(GitHubError):
        cli.request(metodo, f"{REPO}/issues", body={"title": "x"})
    assert len(transporte.peticiones) == 1
    assert esperas == []


def test_el_delete_permitido_no_se_reintenta() -> None:
    cli, transporte, _ = cliente(fallo(502), ok(status=204))
    with pytest.raises(GitHubError):
        cli.delete(QUITAR)
    assert len(transporte.peticiones) == 1


def test_el_delete_de_la_etiqueta_tampoco_se_reintenta() -> None:
    cli, transporte, _ = cliente(fallo(502), ok([]))
    with pytest.raises(GitHubError):
        cli.delete(QUITAR_ETIQUETA)
    assert len(transporte.peticiones) == 1


def test_un_cliente_de_solo_lectura_no_quita_la_etiqueta() -> None:
    transporte = Enlatado()
    with pytest.raises(ForbiddenRequest, match="Solo se comprueba"):
        GitHub(transporte, read_only=True).delete(QUITAR_ETIQUETA)
    assert transporte.peticiones == []


@pytest.mark.parametrize("status", [404, 422, 429, 403, 401])
def test_un_get_con_4xx_no_se_reintenta(status: int) -> None:
    cli, transporte, esperas = cliente(fallo(status), ok({}))
    with pytest.raises(GitHubError):
        cli.get(f"{REPO}/labels")
    assert len(transporte.peticiones) == 1
    assert esperas == []


def agotado(metodo: str = "GET") -> TimedOut:
    return TimedOut("gh api no respondió.", status=None, method=metodo, path="user")


def test_un_get_que_agota_el_tiempo_se_reintenta_como_un_5xx() -> None:
    """P17 de T-25: cambia lo que decía T-07-D9."""
    cli, transporte, esperas = cliente(agotado(), agotado(), agotado(), ok(["a"]))
    assert cli.get(f"{REPO}/labels") == ["a"]
    assert len(transporte.peticiones) == 4
    assert esperas == [1.0, 2.0, 4.0]


def test_un_get_que_agota_siempre_el_tiempo_falla_tras_4_llamadas() -> None:
    cli, transporte, esperas = cliente(*[agotado() for _ in range(5)])
    with pytest.raises(TimedOut, match="no respondió.*reintentado 3 veces") as error:
        cli.get("user")
    assert len(transporte.peticiones) == 4
    assert esperas == [1.0, 2.0, 4.0]
    assert (error.value.status, error.value.path) == (None, "user")


def test_los_5xx_y_los_tiempos_agotados_comparten_los_3_reintentos() -> None:
    cli, transporte, esperas = cliente(
        fallo(502), agotado(), fallo(503), agotado(), ok([])
    )
    with pytest.raises(TimedOut, match="reintentado 3 veces"):
        cli.get(f"{REPO}/labels")
    assert len(transporte.peticiones) == 4
    assert esperas == [1.0, 2.0, 4.0]


@pytest.mark.parametrize("metodo", ["POST", "PATCH", "PUT"])
def test_una_escritura_que_agota_el_tiempo_no_se_reintenta(metodo: str) -> None:
    cli, transporte, esperas = cliente(agotado(metodo), ok({}))
    with pytest.raises(TimedOut, match="no respondió") as error:
        cli.request(metodo, f"{REPO}/issues", body={"title": "x"})
    assert len(transporte.peticiones) == 1
    assert esperas == []
    assert error.value.status is None and "reintentado" not in error.value.message


@pytest.mark.parametrize("ruta", [QUITAR, QUITAR_ETIQUETA])
def test_un_delete_que_agota_el_tiempo_no_se_reintenta(ruta: str) -> None:
    cli, transporte, esperas = cliente(agotado("DELETE"), ok(status=204))
    with pytest.raises(TimedOut):
        cli.delete(ruta)
    assert len(transporte.peticiones) == 1
    assert esperas == []


def test_la_fusion_que_agota_el_tiempo_no_se_reintenta() -> None:
    transporte = Enlatado(agotado("PUT"), ok({"merged": True}))
    esperas: list[float] = []
    cli = GitHub(transporte, sleep=esperas.append, allow_merge=True)
    cuerpo = {"merge_method": "squash", "sha": "a" * 40}
    with pytest.raises(TimedOut):
        cli.put(f"{REPO}/pulls/7/merge", cuerpo)
    assert len(transporte.peticiones) == 1
    assert esperas == []


@pytest.mark.parametrize(
    ("ejecutor", "mensaje"),
    [
        (lambda: Ejecutor(lanza=FileNotFoundError("gh")), "No se encuentra gh"),
        (lambda: Ejecutor(b"", b"error connecting\n", 1), "error connecting"),
    ],
    ids=["sin-gh", "sin-respuesta-http"],
)
def test_los_demas_fallos_sin_respuesta_no_se_reintentan(
    ejecutor: Callable[[], Ejecutor], mensaje: str
) -> None:
    run, esperas = ejecutor(), list[float]()
    with pytest.raises(GitHubError, match=mensaje) as error:
        GitHub(GhCli(run), sleep=esperas.append).get("user")
    assert not isinstance(error.value, TimedOut)
    assert (len(run.llamadas), esperas) == (1, [])


# Lo que gh 2.103.3 escribió de verdad, a través de un proxy local (#70).
RED = {
    "tls": b'Get "https://api.github.com/user": net/http: TLS handshake timeout\n',
    "reset": b'Get "https://api.github.com/user": read tcp 127.0.0.1:39068->'
    b"127.0.0.1:18432: read: connection reset by peer\n",
    "dial": b'Get "https://api.github.com/user": proxyconnect tcp: dial tcp '
    b"10.255.255.1:80: i/o timeout\n",
}


def test_la_lista_de_errores_de_red_es_la_que_se_vio() -> None:
    assert TRANSIENT_ERRORS == (
        "net/http: TLS handshake timeout",
        "i/o timeout",
        "connection reset by peer",
    )
    for texto in TRANSIENT_ERRORS:
        assert sum(texto.encode() in salida for salida in RED.values()) == 1, texto


class Secuencia(Ejecutor):
    """Un Ejecutor que da cada salida una vez, en orden (la última se repite)."""

    def __init__(self, *salidas: tuple[bytes, bytes, int]) -> None:
        super().__init__()
        self.salidas = [
            subprocess.CompletedProcess[bytes]([], codigo, out, err)
            for out, err, codigo in salidas
        ]

    def __call__(
        self, argv: list[str], **kwargs: Any
    ) -> subprocess.CompletedProcess[bytes]:
        self.llamadas.append((argv, kwargs))
        return self.salidas[min(len(self.llamadas), len(self.salidas)) - 1]


BIEN = (b'HTTP/2.0 200 OK\r\n\r\n{"login": "x"}', b"", 0)


@pytest.mark.parametrize("error", RED.values(), ids=RED.keys())
def test_un_get_con_un_error_de_red_pasajero_se_reintenta(error: bytes) -> None:
    run, esperas = Secuencia((b"", error, 1), (b"", error, 1), BIEN), list[float]()
    assert GitHub(GhCli(run), sleep=esperas.append).get("user") == {"login": "x"}
    assert (len(run.llamadas), esperas) == (3, [1.0, 2.0])


def test_un_error_de_red_que_no_cesa_falla_tras_3_reintentos() -> None:
    run, esperas = Secuencia((b"", RED["tls"], 1)), list[float]()
    with pytest.raises(NetworkFailure, match="TLS handshake timeout.*reintentado 3"):
        GitHub(GhCli(run), sleep=esperas.append).get("user")
    assert (len(run.llamadas), esperas) == (4, [1.0, 2.0, 4.0])


def test_los_errores_de_red_comparten_los_reintentos_con_los_5xx() -> None:
    red = NetworkFailure(
        "gh api falló: i/o timeout", status=None, method="GET", path="u"
    )
    cli, transporte, esperas = cliente(red, fallo(502), agotado(), red, ok({}))
    with pytest.raises(NetworkFailure, match="reintentado 3 veces"):
        cli.get("user")
    assert (len(transporte.peticiones), esperas) == (4, [1.0, 2.0, 4.0])


@pytest.mark.parametrize("metodo", ["POST", "PATCH", "PUT"])
def test_una_escritura_con_un_error_de_red_no_se_reintenta(metodo: str) -> None:
    run, esperas = Secuencia((b"", RED["tls"], 1), BIEN), list[float]()
    with pytest.raises(NetworkFailure):
        GitHub(GhCli(run), sleep=esperas.append).request(
            metodo, f"{REPO}/labels", body={"name": "x"}
        )
    assert (len(run.llamadas), esperas) == (1, [])


def test_el_tiempo_agotado_de_gh_llega_al_cliente_como_tal() -> None:
    """Con el transporte real: el subproceso agota el tiempo las 4 veces."""
    run = Ejecutor(lanza=subprocess.TimeoutExpired(["gh"], 30))
    esperas: list[float] = []
    with pytest.raises(
        TimedOut, match=r"en 30 s \(GET user\)\. Se ha reintentado 3 veces"
    ):
        GitHub(GhCli(run), sleep=esperas.append).get("user")
    assert [kwargs["timeout"] for _, kwargs in run.llamadas] == [30] * 4
    assert esperas == [1.0, 2.0, 4.0]


# ── Pausa entre escrituras (T-08) ──────────────────────────────────────────


def test_sin_write_interval_las_escrituras_no_esperan() -> None:
    cli, _, esperas = cliente(ok({}, 201), ok({}, 201))
    cli.post(f"{REPO}/labels", {"name": "a"})
    cli.post(f"{REPO}/labels", {"name": "b"})
    assert esperas == []


def test_write_interval_espera_entre_dos_escrituras_y_nunca_en_un_get() -> None:
    transporte = Enlatado(
        ok([]), ok({}, 201), ok([]), ok({}), fallo(422), ok(status=200), ok([])
    )
    esperas: list[float] = []
    cli = GitHub(transporte, sleep=esperas.append, write_interval=1.0)
    cli.get(f"{REPO}/labels")
    assert esperas == []  # un GET no espera
    cli.post(f"{REPO}/labels", {"name": "a"})
    assert esperas == []  # la primera escritura no espera
    cli.get(f"{REPO}/labels")
    cli.patch(f"{REPO}/issues/1", {"body": "x"})
    assert esperas == [1.0]
    with pytest.raises(GitHubError):
        cli.post(f"{REPO}/issues", {"title": "x"})
    assert esperas == [1.0, 1.0]  # también antes de una escritura que falla
    cli.delete(QUITAR)
    cli.get(f"{REPO}/labels")
    assert esperas == [1.0, 1.0, 1.0]


def test_una_peticion_rechazada_antes_de_enviarla_no_cuenta_como_escritura() -> None:
    esperas: list[float] = []
    cli = GitHub(Enlatado(ok({}, 201)), sleep=esperas.append, write_interval=1.0)
    with pytest.raises(ForbiddenRequest):
        cli.delete(f"{REPO}/labels/a")
    cli.post(f"{REPO}/labels", {"name": "a"})
    assert esperas == []


def test_la_pausa_no_se_suma_a_las_esperas_de_los_reintentos() -> None:
    transporte = Enlatado(ok({}, 201), fallo(502), ok(["a"]), ok({}))
    esperas: list[float] = []
    cli = GitHub(transporte, sleep=esperas.append, write_interval=1.0)
    cli.post(f"{REPO}/labels", {"name": "a"})
    assert cli.get(f"{REPO}/labels") == ["a"]
    cli.patch(f"{REPO}/issues/1", {"body": "x"})
    assert esperas == [1.0, 1.0]  # el reintento del GET y la pausa del PATCH


def test_sin_sleep_se_usa_default_sleep_del_modulo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    esperas: list[float] = []
    monkeypatch.setattr(github, "default_sleep", esperas.append)
    GitHub(Enlatado(fallo(502), ok({}))).get("user")
    assert esperas == [1.0]


def test_sin_transporte_se_usa_default_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transporte = Enlatado(ok({"login": "ejemplo"}))
    monkeypatch.setattr(github, "default_transport", lambda: transporte)
    assert GitHub().get("user") == {"login": "ejemplo"}


def test_default_transport_es_gh() -> None:
    assert isinstance(github.default_transport(), GhCli)


# ── Paginación ─────────────────────────────────────────────────────────────


def _link(**rels: str) -> str:
    return ", ".join(
        f'<https://api.github.com/{url}>; rel="{rel}"' for rel, url in rels.items()
    )


def test_next_link() -> None:
    cabecera = _link(prev="x?page=1", next="repositories/9/labels?per_page=2&page=3",
                     last="x?page=5")  # fmt: skip
    assert next_link(cabecera) == "repositories/9/labels?per_page=2&page=3"
    assert next_link(_link(prev="x?page=1", last="x?page=1")) is None
    assert next_link(None) is None
    assert next_link("") is None


@pytest.mark.parametrize(
    "url",
    [
        "https://github.example.com/api/v3/repositories/1/issues?page=2",
        "http://api.github.com/repositories/1/issues?page=2",
        "https://api.github.com.example.com/repositories/1/issues?page=2",
    ],
    ids=["enterprise", "http", "otro-dominio"],
)
def test_un_next_fuera_de_api_github_com_no_se_sigue(url: str) -> None:
    cli, transporte, _ = cliente(ok([1], link=f'<{url}>; rel="next"'))
    with pytest.raises(ForbiddenRequest, match="fuera de https://api.github.com/"):
        cli.get_all(f"{REPO}/issues")
    assert len(transporte.peticiones) == 1


def test_get_all_sigue_el_next_tal_cual_aunque_salte_paginas_o_use_cursor() -> None:
    cli, transporte, _ = cliente(
        ok([1, 2], link=_link(next="repositories/9/labels?per_page=2&page=5")),
        ok([3], link=_link(next=f"{REPO}/labels?per_page=2&after=Y3Vyc29y")),
        ok([4]),
    )
    assert cli.get_all(f"{REPO}/labels") == [1, 2, 3, 4]
    assert [p.path for p in transporte.peticiones] == [
        f"{REPO}/labels?per_page=100",
        "repositories/9/labels?per_page=2&page=5",
        f"{REPO}/labels?per_page=2&after=Y3Vyc29y",
    ]


def test_get_all_respeta_el_per_page_de_quien_llama() -> None:
    cli, transporte, _ = cliente(ok([]), ok([]))
    cli.get_all(f"{REPO}/labels", {"per_page": 2})
    cli.get_all(f"{REPO}/issues?per_page=7&state=all")
    assert [p.path for p in transporte.peticiones] == [
        f"{REPO}/labels?per_page=2",
        f"{REPO}/issues?per_page=7&state=all",
    ]


def test_get_all_con_un_next_repetido_para() -> None:
    cli, transporte, _ = cliente(
        ok([1], link=_link(next=f"{REPO}/labels?per_page=100&page=2")),
        ok([2], link=_link(next=f"{REPO}/labels?per_page=100")),
    )
    with pytest.raises(GitHubError, match="ya leída"):
        cli.get_all(f"{REPO}/labels")
    assert len(transporte.peticiones) == 2


def test_get_all_con_una_pagina_que_no_es_lista() -> None:
    cli, _, _ = cliente(ok({"total_count": 0, "items": []}))
    with pytest.raises(GitHubError, match="no devolvió una lista"):
        cli.get_all("search/issues?q=x")


def test_get_all_reintenta_cada_pagina_por_su_cuenta() -> None:
    cli, transporte, esperas = cliente(
        fallo(502),
        ok([1], link=_link(next=f"{REPO}/labels?per_page=100&page=2")),
        fallo(502),
        fallo(502),
        ok([2]),
    )
    assert cli.get_all(f"{REPO}/labels") == [1, 2]
    assert len(transporte.peticiones) == 5
    assert esperas == [1.0, 1.0, 2.0]


def test_get_all_rechaza_graphql_y_rutas_malas() -> None:
    cli, transporte, _ = cliente()
    with pytest.raises(ForbiddenRequest):
        cli.get_all("graphql")
    with pytest.raises(ForbiddenRequest):
        cli.get_all("/user/repos")
    assert transporte.peticiones == []
