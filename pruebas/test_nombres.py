"""Nombres en disco: lo que aquí cambie provoca re-descargas o rutas inválidas."""

import sys
from pathlib import Path

import pytest

import scrape

S3 = "https://bucket.s3.amazonaws.com/upload-file-storage"


def archivo(titulo, url, semana=5, tipo="FILE"):
    return {"type": tipo, "title": titulo, "_week": semana, "metadata": {"url": url}}


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("Práctica: 1/2?", "Práctica_ 1_2_"),
        ("plan\nde despliegue", "plan de despliegue"),
        ("CON", "_CON"),
        ("nul.txt", "_nul.txt"),
        ("..", "_.."),
        ("a" * 200, "a" * 120),
    ],
)
def test_sanitizar_deja_un_nombre_valido_en_windows(entrada, esperado):
    assert scrape.sanitizar(entrada) == esperado


def test_nombre_unico_agrega_sufijo_sin_distinguir_mayusculas():
    usados = {}
    assert scrape._nombre_unico("Práctica", usados) == "Práctica"
    assert scrape._nombre_unico("práctica", usados) == "práctica (2)"
    assert scrape._nombre_unico("PRÁCTICA", usados) == "PRÁCTICA (3)"


def test_materiales_van_en_carpeta_por_semana():
    items = [archivo("Guía", f"{S3}/a.pdf"), archivo("Sílabo", f"{S3}/b.pdf", semana=0)]
    assert [m["archivo"] for m in scrape.materiales_descargables(items)] == ["Semana 05/Guía.pdf", "General/Sílabo.pdf"]


def test_materiales_descarta_extensiones_hosts_y_urls_repetidas():
    items = [
        archivo("virus", f"{S3}/a.exe"),
        archivo("fuera", "https://malo.example.com/a.pdf"),
        archivo("sin tls", "http://bucket.s3.amazonaws.com/a.pdf"),
        archivo("bien", f"{S3}/b.pdf?firma=1"),
        archivo("repetido", f"{S3}/b.pdf?firma=1"),
    ]
    assert [m["archivo"] for m in scrape.materiales_descargables(items)] == ["Semana 05/bien.pdf"]


def test_materiales_incluye_los_enlazados_en_lecturas():
    lectura = {
        "type": "HTML",
        "title": "📺 Lectura",
        "_week": 2,
        "metadata": {"contentHtml": f"<a href={S3}/Tema%2B1_ABCDEF.pdf>x</a> <a href='{S3}/audio.mp3'>a</a>"},
    }
    assert [m["archivo"] for m in scrape.materiales_descargables([lectura])] == ["Semana 02/Lectura - Tema 1.pdf"]


def test_ruta_material_quita_el_prefijo_historico():
    assert scrape._ruta_material(5, "S05_Práctica (2)", ".pdf") == "Semana 05/Práctica (2).pdf"


def test_grabaciones_desambigua_titulos_repetidos_y_filtra_hosts():
    zoom = [
        {"title": "CURSO", "weekNumber": "Semana 3", "playUrl": "https://u.zoom.us/rec/play/a"},
        {"title": "CURSO", "weekNumber": "Semana 3", "playUrl": "https://u.zoom.us/rec/play/b"},
        {"title": "otra", "playUrl": "https://malo.example.com/x"},
    ]
    assert [g["archivo"] for g in scrape.grabaciones(zoom)] == ["Semana 03/CURSO", "Semana 03/CURSO (2)"]


@pytest.mark.parametrize("texto, semana", [("Semana 1", 1), ("X ( semana 12 ) -Lunes", 12), ("sin dato", 0), (None, 0)])
def test_semana_de_texto(texto, semana):
    assert scrape.semana_de_texto(texto) == semana


@pytest.mark.parametrize(
    "url, permitida",
    [
        ("https://b.s3.amazonaws.com/a", True),
        ("http://b.s3.amazonaws.com/a", False),
        ("https://amazonaws.com.malo.com/a", False),
        ("https://malo.com/?x=.amazonaws.com", False),
        ("", False),
    ],
)
def test_url_permitida_solo_https_y_host_exacto(url, permitida):
    assert scrape.url_permitida(url, (".amazonaws.com",)) is permitida


def test_carpeta_curso_no_escapa_de_la_base(tmp_path):
    curso = {"periodo": "2026-II", "nombre": "../.."}
    assert scrape.carpeta_curso(str(tmp_path), curso).resolve().is_relative_to(tmp_path.resolve())


def test_ruta_larga_permite_escribir_rutas_de_mas_de_260_caracteres(tmp_path):
    carpeta = tmp_path / ("a" * 120) / ("b" * 120)
    destino = scrape.ruta_archivo(carpeta, "Semana 01/archivo.pdf")

    destino.parent.mkdir(parents=True)
    destino.write_bytes(b"x")

    assert scrape.descargado(destino)
    if sys.platform == "win32":
        assert str(destino).startswith("\\\\?\\")


def test_ruta_corta_no_cambia(tmp_path):
    assert scrape.ruta_archivo(tmp_path, "General/a.pdf") == tmp_path / "General" / "a.pdf"


@pytest.mark.skipif(sys.platform != "win32", reason="prefijo propio de Windows")
def test_ruta_larga_en_carpeta_de_red_usa_prefijo_unc():
    destino = scrape.ruta_archivo(Path("//servidor/recurso") / ("a" * 250), "b.pdf")
    assert str(destino).startswith("\\\\?\\UNC\\servidor\\recurso\\")
