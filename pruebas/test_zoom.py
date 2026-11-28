"""Descarga de grabaciones contra una página local que imita a Zoom, con Chromium real."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import descargar_zoom
import scrape

PAGINAS = {
    "/buena": '<a href="/video">Download (1 MB)</a>',
    "/lenta": '<a href="/video-lento">Download (1 MB)</a>',
    "/borrada": "<p>This recording does not exist.</p>",
    "/rota": "<p>sin botón</p>",
}


class Manejador(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/privada":
            self.send_response(302)
            self.send_header("Location", "/web/sso/login")
            self.end_headers()
            return
        if self.path.startswith("/video"):
            lento = self.path == "/video-lento"
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="v.mp4"')
            self.send_header("Content-Length", str(200 if lento else 4))
            self.end_headers()
            try:
                for _ in range(200 if lento else 4):
                    self.wfile.write(b"x")
                    self.wfile.flush()
                    time.sleep(0.1 if lento else 0)
            except OSError:
                pass  # el navegador canceló
            return
        cuerpo = PAGINAS.get(self.path, "login").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def zoom():
    http = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    http.daemon_threads = True
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}"
    http.shutdown()


@pytest.fixture(autouse=True)
def tiempos_cortos(monkeypatch):
    monkeypatch.setattr(descargar_zoom, "ESPERA_PAGINA", 1)
    monkeypatch.setattr(descargar_zoom, "ESPERA_INICIO", 3)
    monkeypatch.setattr(descargar_zoom, "ESPERA_REINTENTO", 0)
    monkeypatch.setattr(descargar_zoom, "sesion_api", lambda *a, **k: None)
    monkeypatch.setattr(descargar_zoom, "exportar_sesion", lambda *a, **k: {"cookies": [], "origins": []})


def bajar(zoom, tmp_path, *paginas, cancelar=None):
    curso = {
        "nombre": "Cálculo",
        "periodo": "2026-II",
        "videos": [{"titulo": p, "archivo": f"General/{p}", "url": f"{zoom}/{p}"} for p in paginas],
    }
    mensajes = []
    resumen = descargar_zoom.descargar_zoom(
        "sesion", str(tmp_path), [curso], 2, lambda _n, _c, m: mensajes.append(m), cancelar=cancelar
    )
    return resumen, scrape.carpeta_curso(str(tmp_path), curso) / "General", mensajes


def test_baja_varias_grabaciones(zoom, tmp_path):
    resumen, carpeta, _ = bajar(zoom, tmp_path, "buena")
    assert resumen == {"ok": 1, "fail": 0}
    assert (carpeta / "buena.mp4").read_bytes() == b"xxxx"
    assert [f.name for f in carpeta.iterdir()] == ["buena.mp4"]


def test_marca_skip_si_zoom_ya_la_borro(zoom, tmp_path):
    resumen, carpeta, _ = bajar(zoom, tmp_path, "borrada")
    assert resumen == {"ok": 0, "fail": 0}
    assert [f.name for f in carpeta.iterdir()] == ["borrada.skip"]


def test_detener_corta_una_descarga_ya_iniciada(zoom, tmp_path):
    cancelar = threading.Event()
    threading.Timer(4, cancelar.set).start()
    inicio = time.monotonic()
    resumen, carpeta, _ = bajar(zoom, tmp_path, "lenta", cancelar=cancelar)
    assert time.monotonic() - inicio < 12  # la descarga completa tarda 20 s
    assert resumen == {"ok": 0, "fail": 0, "detenido": True}
    assert list(carpeta.iterdir()) == []


def test_se_detiene_todo_si_zoom_pide_login(zoom, tmp_path):
    resumen, carpeta, _ = bajar(zoom, tmp_path, "privada")
    assert resumen == {"ok": 0, "fail": 0, "zoom_login": True}
    assert list(carpeta.iterdir()) == []


def test_un_fallo_se_reintenta_y_se_anota(zoom, tmp_path):
    resumen, carpeta, _ = bajar(zoom, tmp_path, "rota")
    assert resumen == {"ok": 0, "fail": 1}
    assert descargar_zoom.leer_fallos(carpeta / "rota.fail") == 1
    bajar(zoom, tmp_path, "rota")
    assert descargar_zoom.leer_fallos(carpeta / "rota.fail") == 2


@pytest.mark.parametrize("fallos_previos, intentos", [(0, 2), (2, 2), (3, 1), (10, 1)])
def test_tras_tres_fallos_deja_de_reintentar_en_la_misma_corrida(fallos_previos, intentos):
    assert descargar_zoom.intentos_permitidos(fallos_previos) == intentos


def test_una_marca_antigua_vacia_cuenta_como_un_fallo(tmp_path):
    (tmp_path / "a.fail").touch()
    assert descargar_zoom.leer_fallos(tmp_path / "a.fail") == 1
    assert descargar_zoom.leer_fallos(tmp_path / "no.fail") == 0
