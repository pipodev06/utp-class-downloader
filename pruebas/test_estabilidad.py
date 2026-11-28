"""Un archivo conserva su nombre aunque la API cambie el orden de los repetidos."""

import scrape

S3 = "https://bucket.s3.amazonaws.com/upload-file-storage"


def archivo(url, titulo="Guía"):
    return {"type": "FILE", "title": titulo, "_week": 1, "metadata": {"url": url}}


def clase(url, titulo="CURSO"):
    return {"title": titulo, "weekNumber": "Semana 1", "playUrl": url}


def por_url(entradas):
    return {e["url"].split("?")[0]: e["archivo"] for e in entradas}


A, B, C = f"{S3}/a.pdf", f"{S3}/b.pdf", f"{S3}/c.pdf"


def test_materiales_conservan_el_nombre_si_cambia_el_orden():
    antes = scrape.materiales_descargables([archivo(A), archivo(B)])
    despues = scrape.materiales_descargables([archivo(B + "?firma=2"), archivo(A)], antes)
    assert por_url(despues) == por_url(antes)


def test_uno_nuevo_al_inicio_no_desplaza_a_los_ya_asignados():
    antes = scrape.materiales_descargables([archivo(A), archivo(B)])
    despues = scrape.materiales_descargables([archivo(C), archivo(A), archivo(B)], antes)
    assert por_url(despues) == {**por_url(antes), C: "Semana 01/Guía (3).pdf"}


def test_si_cambia_el_titulo_se_usa_el_nombre_nuevo():
    antes = scrape.materiales_descargables([archivo(A)])
    despues = scrape.materiales_descargables([archivo(A, "Guía corregida")], antes)
    assert por_url(despues) == {A: "Semana 01/Guía corregida.pdf"}


def test_un_titulo_que_ya_termina_en_numero_no_choca_con_un_sufijo():
    items = [archivo(A), archivo(B), archivo(C, "Guía (2)")]
    nombres = [m["archivo"] for m in scrape.materiales_descargables(items)]
    assert len(set(nombres)) == 3


def test_grabaciones_conservan_el_nombre_si_cambia_el_orden():
    uno, dos = "https://u.zoom.us/rec/play/1", "https://u.zoom.us/rec/play/2"
    antes = scrape.grabaciones([clase(uno), clase(dos)])
    despues = scrape.grabaciones([clase(dos), clase(uno)], antes)
    assert por_url(despues) == por_url(antes)


def test_el_listado_usa_los_nombres_del_listado_anterior(monkeypatch, tmp_path):
    curso = {"nombre": "Cálculo", "courseId": "c", "sectionId": "s", "periodo": "2263"}
    respuesta = [archivo(A), archivo(B)]
    monkeypatch.setattr(scrape, "sesion_api", lambda *a, **k: ("id", scrape.requests.Session()))
    monkeypatch.setattr(scrape, "obtener_cursos", lambda *a: [curso])
    monkeypatch.setattr(scrape, "obtener_contenido", lambda *a: list(respuesta))
    monkeypatch.setattr(scrape, "obtener_zoom", lambda *a: [])
    silencio = dict(log=lambda *a: None)

    antes = scrape.listar_todo(str(tmp_path), **silencio)
    respuesta.reverse()
    despues = scrape.listar_todo(str(tmp_path), previos=antes, **silencio)

    assert por_url(despues[0]["materiales"]) == por_url(antes[0]["materiales"])
