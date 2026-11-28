"""Lectura de la API, tareas, caché y estado en disco."""

from datetime import datetime, timedelta

import pytest

import migrar_carpetas
import panel_tareas
import scrape

CURSO = {"nombre": "Cálculo", "courseId": "c1", "sectionId": "s1", "periodo": "2026-II"}


def test_enlaces_youtube_unifica_formatos_y_no_repite():
    html = (
        '<iframe src="https://www.youtube.com/embed/abcdefghijk"></iframe>'
        "<a href=https://youtu.be/abcdefghijk>otra vez</a>"
    )
    items = [{"title": "Video", "_week": 1, "metadata": {"contentHtml": html}}]
    assert scrape.enlaces_youtube(items) == [
        {"semana": 1, "titulo": "Video", "url": "https://www.youtube.com/watch?v=abcdefghijk"}
    ]


def test_extraer_tareas_solo_foros_calificados_y_arma_el_enlace():
    tarea = {
        "type": "HOMEWORK",
        "contentId": "t1",
        "themeId": "th",
        "_week": 3,
        "title": "T",
        "metadata": {"status": "NOT_DELIVERED"},
    }
    foro = {"type": "FORUM", "contentId": "f1", "metadata": {"isQualified": False}}
    tareas = scrape.extraer_tareas([tarea, foro], CURSO)
    assert [t["id"] for t in tareas] == ["t1"]
    assert tareas[0]["estado"] == "NOT_DELIVERED"
    assert tareas[0]["url"].endswith("/courses/c1/section/s1/learnv2/week/3/unit/s1/theme/th/content/t1/homework/t1")


def test_fusionar_vistos_marca_como_nuevas_solo_las_que_no_estaban():
    previos = [{"tareas": [{"id": "a", "visto": ""}]}]
    cursos = [{"tareas": [{"id": "a"}, {"id": "b"}]}]
    scrape.fusionar_vistos(cursos, previos)
    a, b = cursos[0]["tareas"]
    assert not scrape.es_nueva(a)
    assert scrape.es_nueva(b)


def test_es_nueva_vence_a_los_tres_dias_y_tolera_basura():
    viejo = (datetime.now() - timedelta(days=4)).isoformat()
    assert not scrape.es_nueva({"visto": viejo})
    assert not scrape.es_nueva({"visto": "xx"})


def test_fecha_portal():
    assert scrape.fecha_portal("2026-11-15 23:59:59.000") == datetime(2026, 11, 15, 23, 59, 59)
    assert scrape.fecha_portal("") == datetime.max


def test_cache_ida_y_vuelta_sin_estado_de_disco(tmp_path):
    ruta = tmp_path / "cache" / "listado.json"
    scrape.guardar_cache(ruta, [{"nombre": "x", "disco": {}}])
    assert scrape.cargar_cache(ruta)[1] == [{"nombre": "x"}]
    ruta.write_text('{"version": -1}', encoding="utf-8")
    assert scrape.cargar_cache(ruta) is None


def test_estado_en_disco_ignora_vacios_y_cuenta_no_disponibles(tmp_path):
    curso = {
        **CURSO,
        "materiales": [{"archivo": "General/a.pdf"}, {"archivo": "General/vacio.pdf"}],
        "videos": [{"archivo": "General/v1"}, {"archivo": "General/v2"}],
    }
    carpeta = scrape.carpeta_curso(str(tmp_path), curso) / "General"
    carpeta.mkdir(parents=True)
    (carpeta / "a.pdf").write_bytes(b"x")
    (carpeta / "vacio.pdf").touch()
    (carpeta / "v1.mp4").write_bytes(b"x")
    (carpeta / "v2.skip").touch()
    assert scrape.estado_en_disco(str(tmp_path), curso) == {"materiales_ok": 1, "videos_ok": 1, "videos_no_disp": 1}


def test_migrar_carpetas_mueve_sin_perder_versiones_distintas(tmp_path):
    curso = {**CURSO, "videos": [{"archivo": "Semana 03/clase"}]}
    carpeta = scrape.carpeta_curso(str(tmp_path), curso)
    for nombre in ("archivos", "videos", "Semana 05"):
        (carpeta / nombre).mkdir(parents=True)
    (carpeta / "Semana 05" / "a.pdf").write_bytes(b"nuevo")
    (carpeta / "archivos" / "S05_a.pdf").write_bytes(b"viejo distinto")
    (carpeta / "videos" / "clase.mp4").write_bytes(b"v")

    migrar_carpetas.migrar(str(tmp_path), [curso], log=lambda *a: None)

    assert (carpeta / "Semana 05" / "a.pdf").read_bytes() == b"nuevo"
    assert (carpeta / "Semana 05" / "a (otra versión).pdf").read_bytes() == b"viejo distinto"
    assert (carpeta / "Semana 03" / "clase.mp4").exists()
    assert not (carpeta / "archivos").exists()


def test_contar_pendientes_separa_las_de_fecha_pasada_de_las_urgentes():
    ahora = datetime(2026, 11, 27, 12, 0)

    def tarea(vence, estado="NOT_DELIVERED"):
        return {"estado": estado, "vence": vence}

    tareas = [
        tarea("2026-11-09 23:59:00"),  # fecha pasada
        tarea("2026-11-28 23:59:00"),  # urgente
        tarea("2026-12-08 23:59:00"),
        tarea(""),
        tarea("2026-11-28 23:59:00", "DELIVERED"),
    ]
    assert scrape.contar_pendientes(tareas, ahora) == {"pendientes": 4, "urgentes": 1, "pasadas": 1}


def test_faltan_no_cuenta_las_grabaciones_que_zoom_borro():
    curso = {"materiales": [1, 2, 3], "videos": [1, 2, 3]}
    assert scrape.faltan(curso) == (None, None)
    curso["disco"] = {"materiales_ok": 1, "videos_ok": 1, "videos_no_disp": 1}
    assert scrape.faltan(curso) == (2, 1)


@pytest.mark.parametrize(
    "vence, texto",
    [
        (datetime.max, "sin fecha"),
        (datetime(2026, 11, 27, 11, 0), "vencida"),
        (datetime(2026, 11, 27, 23, 59), "hoy"),
        (datetime(2026, 11, 28, 1, 0), "mañana"),
        (datetime(2026, 12, 8, 23, 59), "en 11 días"),
    ],
)
def test_tiempo_restante(vence, texto):
    assert panel_tareas.tiempo_restante(vence, datetime(2026, 11, 27, 12, 0)) == texto


@pytest.mark.parametrize(
    "metadata, esperado",
    [
        ({"activityId": "act"}, "/content/cont/homework/act"),
        ({}, "/content/cont/homework/cont"),
        ({"activityId": None}, "/content/cont/homework/cont"),
    ],
)
def test_el_enlace_de_una_tarea_termina_en_el_id_de_la_actividad(metadata, esperado):
    tarea = {"type": "HOMEWORK", "contentId": "cont", "themeId": "th", "metadata": metadata}
    [resultado] = scrape.extraer_tareas([tarea], CURSO)
    assert resultado["url"].endswith(esperado)
    assert resultado["id"] == "cont"  # la identidad (tareas nuevas) no cambia
