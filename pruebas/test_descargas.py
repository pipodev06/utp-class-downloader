"""Descarga de materiales contra un servidor HTTP local: sesiones por hilo y reintentos."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

import descargar_materiales
import scrape


@pytest.fixture
def servidor():
    """Responde con los códigos de 'respuestas' en orden; agotada la lista, 200."""
    respuestas, pedidos = [], []

    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self):
            pedidos.append(self.path)
            codigo = respuestas.pop(0) if respuestas else 200
            self.send_response(codigo)
            self.send_header("Content-Length", "4")
            self.end_headers()
            self.wfile.write(b"hola")

        def log_message(self, *args):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}/a.pdf", respuestas, pedidos
    http.shutdown()
    http.server_close()


@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch):
    monkeypatch.setattr(descargar_materiales, "ESPERAS_REINTENTO", (0, 0), raising=False)


def bajar(url, destino, cancelar=None):
    return descargar_materiales._descargar_archivo(requests.Session(), url, destino, cancelar or threading.Event())


def test_reintenta_un_error_temporal_hasta_que_sale(servidor, tmp_path):
    url, respuestas, pedidos = servidor
    respuestas += [503, 503]
    assert bajar(url, tmp_path / "a.pdf") is None
    assert (tmp_path / "a.pdf").read_bytes() == b"hola"
    assert len(pedidos) == 3


def test_deja_de_reintentar_al_agotar_el_limite(servidor, tmp_path):
    url, respuestas, pedidos = servidor
    respuestas += [503] * 10
    assert bajar(url, tmp_path / "a.pdf") == "HTTP 503"
    assert len(pedidos) == 3
    assert not list(tmp_path.iterdir())


def test_no_reintenta_un_error_definitivo(servidor, tmp_path):
    url, respuestas, pedidos = servidor
    respuestas += [403]
    assert bajar(url, tmp_path / "a.pdf") == "HTTP 403"
    assert len(pedidos) == 1


def test_detener_corta_la_espera_entre_reintentos(servidor, tmp_path, monkeypatch):
    url, respuestas, pedidos = servidor
    respuestas += [503] * 10
    monkeypatch.setattr(descargar_materiales, "ESPERAS_REINTENTO", (30, 30), raising=False)
    cancelar = threading.Event()
    threading.Timer(0.3, cancelar.set).start()
    assert bajar(url, tmp_path / "a.pdf", cancelar) == scrape.DETENIDA
    assert len(pedidos) == 1


def test_cada_hilo_usa_su_propia_sesion_con_las_mismas_cabeceras():
    sesion = scrape.sesiones_por_hilo({"authorization": "Bearer x"})
    otras = []
    hilo = threading.Thread(target=lambda: otras.append(sesion()))
    hilo.start()
    hilo.join()
    assert sesion() is sesion()
    assert otras[0] is not sesion()
    assert otras[0].headers["authorization"] == "Bearer x"
