"""Las capturas del informe de cierre: qué se acepta y cómo se leen (T-16 del H2).

Las imágenes se construyen aquí, byte a byte, como las escribe Playwright: firma,
``IHDR``, ``IDAT`` e ``IEND``. Cada test cambia una sola cosa.
"""

import os
import struct
import zlib
from pathlib import Path

import pytest

from menairos import captures, safe_read
from menairos.captures import MAX_BYTES, MAX_COUNT, Capture, check_png, read_folder


def _bloque(tipo: bytes, cuerpo: bytes, crc: int | None = None) -> bytes:
    suma = zlib.crc32(tipo + cuerpo) if crc is None else crc
    return struct.pack(">I", len(cuerpo)) + tipo + cuerpo + struct.pack(">I", suma)


def _cabecera(
    ancho: int = 4,
    alto: int = 3,
    profundidad: int = 8,
    color: int = 2,
    compresion: int = 0,
    filtro: int = 0,
    entrelazado: int = 0,
) -> bytes:
    return struct.pack(
        ">IIBBBBB", ancho, alto, profundidad, color, compresion, filtro, entrelazado
    )


def _filas(ancho: int = 4, alto: int = 3, color: int = 2, filtro: int = 0) -> bytes:
    bpp = 3 if color == 2 else 4
    return b"".join(
        bytes([filtro]) + bytes(i % 256 for i in range(ancho * bpp))
        for _ in range(alto)
    )


def png(
    *,
    cabecera: bytes | None = None,
    datos: bytes | None = None,
    antes: tuple[bytes, ...] = (),
    trozos: int = 1,
    cola: bytes = b"",
) -> bytes:
    """Un PNG como los de Playwright, con lo que cambie cada test."""
    cabecera = _cabecera() if cabecera is None else cabecera
    datos = zlib.compress(_filas()) if datos is None else datos
    paso = -(-len(datos) // trozos)
    idat = [_bloque(b"IDAT", datos[i : i + paso]) for i in range(0, len(datos), paso)]
    return (
        captures.SIGNATURE
        + _bloque(b"IHDR", cabecera)
        + b"".join(antes)
        + b"".join(idat)
        + _bloque(b"IEND", b"")
        + cola
    )


# ── El formato ──────────────────────────────────────────────────────────────


def test_un_png_como_los_de_playwright_pasa() -> None:
    assert check_png(png()) is None
    assert check_png(png(trozos=3)) is None
    rgba = _cabecera(color=6)
    assert check_png(png(cabecera=rgba, datos=zlib.compress(_filas(color=6)))) is None


@pytest.mark.parametrize("tipo", [b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"tIME", b"sRGB"])
def test_cualquier_otro_bloque_se_rechaza_no_se_limpia(tipo: bytes) -> None:
    con = png(antes=(_bloque(tipo, b"Comment\x00dato sintetico"),))
    assert check_png(con) == "bloque"


def test_se_reconoce_por_el_contenido_no_por_el_nombre() -> None:
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 100
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
    assert check_png(jpeg) == "no-png"
    assert check_png(svg) == "no-png"
    assert check_png(b"") == "no-png"


def test_un_crc_roto_no_pasa() -> None:
    roto = captures.SIGNATURE + _bloque(b"IHDR", _cabecera(), crc=1)
    assert check_png(roto + png()[len(captures.SIGNATURE) + 25 :]) == "crc"


@pytest.mark.parametrize(
    ("caso", "datos"),
    [
        ("bytes tras IEND", png(cola=b"x")),
        ("sin IEND", png()[:-12]),
        ("cortado a media cabecera", png()[:20]),
        ("IEND con cuerpo", png()[:-12] + _bloque(b"IEND", b"x")),
        ("IHDR repetido", png(antes=(_bloque(b"IHDR", _cabecera()),))),
        (
            "sin IDAT",
            captures.SIGNATURE + _bloque(b"IHDR", _cabecera()) + _bloque(b"IEND", b""),
        ),
    ],
)
def test_la_estructura_tiene_que_ser_la_justa(caso: str, datos: bytes) -> None:
    assert check_png(datos) == "bloque", caso


def test_los_idat_van_seguidos() -> None:
    datos = zlib.compress(_filas())
    medio = len(datos) // 2
    partido = (
        captures.SIGNATURE
        + _bloque(b"IHDR", _cabecera())
        + _bloque(b"IDAT", datos[:medio])
        + _bloque(b"tEXt", b"a\x00b")
        + _bloque(b"IDAT", datos[medio:])
        + _bloque(b"IEND", b"")
    )
    assert check_png(partido) == "bloque"


@pytest.mark.parametrize(
    "cabecera",
    [
        _cabecera(profundidad=16),
        _cabecera(color=3),
        _cabecera(color=0),
        _cabecera(compresion=1),
        _cabecera(filtro=1),
        _cabecera(entrelazado=1),
        _cabecera()[:12],
    ],
)
def test_solo_rgb_o_rgba_de_8_bits_sin_entrelazar(cabecera: bytes) -> None:
    assert check_png(png(cabecera=cabecera)) == "cabecera"


@pytest.mark.parametrize(
    ("ancho", "alto", "pasa"),
    [
        (1920, 1, True),
        (1921, 1, False),
        (1, 4320, True),
        (1, 4321, False),
        (0, 3, False),
    ],
)
def test_las_dimensiones_tienen_tope(ancho: int, alto: int, pasa: bool) -> None:
    filas = _filas(ancho, alto) if ancho else b""
    hecho = check_png(
        png(cabecera=_cabecera(ancho, alto), datos=zlib.compress(filas, 9))
    )
    assert hecho == (None if pasa else "dimensiones")


@pytest.mark.parametrize(
    ("caso", "datos"),
    [
        ("una fila de menos", zlib.compress(_filas(alto=2))),
        ("una fila de más", zlib.compress(_filas(alto=4))),
        ("cola tras el flujo", zlib.compress(_filas()) + b"oculto"),
        ("flujo cortado", zlib.compress(_filas())[:-4]),
        ("no es zlib", b"no es zlib"),
        ("filtro 5", zlib.compress(_filas(filtro=5))),
    ],
)
def test_los_datos_cuadran_con_la_cabecera(caso: str, datos: bytes) -> None:
    assert check_png(png(datos=datos)) == "datos", caso


def test_la_descompresion_va_acotada() -> None:
    """Una bomba: 1920×4320 declarados y 100 MiB de ceros en muy pocos bytes."""
    bomba = zlib.compress(b"\x00" * (100 * 1024 * 1024), 9)
    assert len(bomba) < MAX_BYTES
    assert check_png(png(cabecera=_cabecera(1920, 4320), datos=bomba)) == "datos"


def test_el_tamano_tiene_tope_exacto(tmp_path: Path) -> None:
    """1 MiB justo no es «grande» (aquí, basura: «no-png»); un byte más, sí."""
    assert check_png(b"x" * MAX_BYTES) == "no-png"
    assert check_png(b"x" * (MAX_BYTES + 1)) == "grande"
    _escribe(
        tmp_path,
        **{"justa.png": b"x" * MAX_BYTES, "grande.png": b"x" * (MAX_BYTES + 1)},
    )
    assert {r.name: r.reason for r in read_folder(tmp_path).rejected} == {
        "grande.png": "grande",
        "justa.png": "no-png",
    }


# ── La carpeta ──────────────────────────────────────────────────────────────


def _escribe(carpeta: Path, **ficheros: bytes) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, datos in ficheros.items():
        (carpeta / nombre).write_bytes(datos)


def test_una_carpeta_que_no_existe_no_tiene_capturas(tmp_path: Path) -> None:
    hecho = read_folder(tmp_path / "no-esta")
    assert hecho.accepted == () and hecho.rejected == ()


def test_una_rechazada_no_tumba_las_demas(tmp_path: Path) -> None:
    _escribe(
        tmp_path,
        **{
            "b-inicio.png": png(),
            "a-texto.png": png(antes=(_bloque(b"tEXt", b"a\x00b"),)),
        },
    )
    hecho = read_folder(tmp_path)
    assert [c.name for c in hecho.accepted] == ["b-inicio.png"]
    assert hecho.rejected == (captures.Rejected("a-texto.png", "bloque"),)


@pytest.mark.parametrize(
    "nombre",
    [
        "Inicio.png",
        ".png",
        "a.PNG",
        "-a.png",
        "a-.png",
        "a b.png",
        "a.png.txt",
        "x" * 41 + ".png",
    ],
)
def test_un_nombre_no_valido_se_rechaza_sin_decirlo(
    tmp_path: Path, nombre: str
) -> None:
    _escribe(tmp_path, **{nombre: png()})
    hecho = read_folder(tmp_path)
    assert hecho.accepted == ()
    assert hecho.rejected == (captures.Rejected(None, "nombre"),)
    assert hecho.rejected[0].text().startswith("un fichero: ")


def test_los_nombres_validos_van_de_uno_a_cuarenta(tmp_path: Path) -> None:
    _escribe(
        tmp_path, **{"a.png": png(), "x" * 40 + ".png": png(), "flujo-1.png": png()}
    )
    assert len(read_folder(tmp_path).accepted) == 3


def test_como_mucho_diez_por_orden_de_nombre(tmp_path: Path) -> None:
    _escribe(tmp_path, **{f"c{i:02}.png": png() for i in range(MAX_COUNT + 1)})
    hecho = read_folder(tmp_path)
    assert [c.name for c in hecho.accepted] == [
        f"c{i:02}.png" for i in range(MAX_COUNT)
    ]
    assert hecho.rejected == (captures.Rejected("c10.png", "sobran"),)


def test_diez_justas_pasan(tmp_path: Path) -> None:
    _escribe(tmp_path, **{f"c{i}.png": png() for i in range(MAX_COUNT)})
    assert len(read_folder(tmp_path).accepted) == MAX_COUNT


def test_una_grande_no_se_lee(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    grande = tmp_path / "grande.png"
    with grande.open("wb") as fichero:
        fichero.truncate(MAX_BYTES + 1)
    leidos: list[int] = []
    original = os.fdopen

    def espia(*argumentos: object, **opciones: object) -> object:
        leidos.append(1)
        return original(*argumentos, **opciones)  # type: ignore[call-overload]

    monkeypatch.setattr(captures.os, "fdopen", espia)
    assert read_folder(tmp_path).rejected == (
        captures.Rejected("grande.png", "grande"),
    )
    assert leidos == []


def test_un_enlace_no_se_sigue(tmp_path: Path) -> None:
    fuera = tmp_path / "fuera"
    _escribe(fuera, **{"secreto.png": png()})
    carpeta = tmp_path / "capturas"
    _escribe(carpeta, **{"buena.png": png()})
    (carpeta / "enlace.png").symlink_to(fuera / "secreto.png")
    (carpeta / "carpeta.png").mkdir()
    os.mkfifo(carpeta / "tuberia.png")
    hecho = read_folder(carpeta)
    assert [c.name for c in hecho.accepted] == ["buena.png"]
    assert {r.name: r.reason for r in hecho.rejected} == {
        "carpeta.png": "no-regular",
        "enlace.png": "no-regular",
        "tuberia.png": "no-regular",
    }


@pytest.mark.parametrize("enlazada", ["capturas", "docs"])
def test_una_carpeta_enlazada_no_se_recorre(tmp_path: Path, enlazada: str) -> None:
    runner = tmp_path / "runner"
    _escribe(runner / "capturas", **{"robada.png": png()})
    proyecto = tmp_path / "proyecto"
    if enlazada == "docs":
        proyecto.mkdir()
        (proyecto / "docs").symlink_to(runner)
        ruta = proyecto / "docs" / "capturas"
    else:
        (proyecto / "docs").mkdir(parents=True)
        (proyecto / "docs" / "capturas").symlink_to(runner / "capturas")
        ruta = proyecto / "docs" / "capturas"
    with pytest.raises(safe_read.NotReadable):
        read_folder(ruta)


def test_mas_de_cien_entradas_y_no_se_toma_ninguna(tmp_path: Path) -> None:
    _escribe(
        tmp_path, **{f"c{i:03}.png": png() for i in range(captures.MAX_ENTRIES + 1)}
    )
    hecho = read_folder(tmp_path)
    assert hecho.accepted == ()
    assert hecho.rejected == (captures.Rejected(None, "demasiadas"),)


def test_escribir_deja_justo_las_capturas_y_respeta_lo_demas(tmp_path: Path) -> None:
    _escribe(tmp_path, **{"vieja.png": b"x", "notas.txt": b"y", "Otra.PNG": b"z"})
    captures.write_folder(tmp_path, (Capture("nueva.png", png()),))
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "Otra.PNG",
        "notas.txt",
        "nueva.png",
    ]
    assert (tmp_path / "nueva.png").read_bytes() == png()


def test_cada_motivo_tiene_su_texto() -> None:
    usados = {"nombre", "no-regular", "grande", "sobran", "no-png", "bloque", "crc"}
    usados |= {"cabecera", "dimensiones", "datos", "demasiadas", "sin-enlace", "commit"}
    assert set(captures.REASONS) == usados


def test_nunca_se_descomprime_mas_de_lo_que_dice_la_cabecera(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pedidos: list[tuple[int, ...]] = []
    original = zlib.decompressobj

    class Espia:
        def __init__(self) -> None:
            self.real = original()

        def decompress(self, datos: bytes, *tope: int) -> bytes:
            pedidos.append(tope)
            return self.real.decompress(datos, *tope)

        def __getattr__(self, nombre: str) -> object:
            return getattr(self.real, nombre)

    monkeypatch.setattr(captures.zlib, "decompressobj", Espia)
    assert check_png(png()) is None
    assert pedidos == [(3 * (1 + 4 * 3) + 1,)]
