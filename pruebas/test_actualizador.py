import hashlib

import pytest

import actualizador

BASE = f"https://github.com/{actualizador.REPO}/releases/download/v9.0.0/"


class _Respuesta:
    def __init__(self, json=None, texto="", contenido=b""):
        self._json, self.text, self._contenido = json, texto, contenido
        self.headers = {"content-length": str(len(contenido))}

    def raise_for_status(self):
        pass

    def json(self):
        return self._json

    def iter_content(self, _tam):
        yield self._contenido

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _release(tag="v9.0.0", base=BASE):
    nombre = f"UTP-Class-Downloader-Setup-{tag.lstrip('v')}.exe"
    return {
        "tag_name": tag,
        "html_url": "https://github.com/x",
        "assets": [
            {"name": nombre, "browser_download_url": base + nombre},
            {"name": nombre + ".sha256", "browser_download_url": base + nombre + ".sha256"},
        ],
    }


def test_numero_version_compara_numericamente():
    assert actualizador.numero_version("v2.10.0") > actualizador.numero_version("2.9.9")


def test_detecta_version_nueva(monkeypatch):
    monkeypatch.setattr(actualizador.requests, "get", lambda *a, **k: _Respuesta(json=_release()))
    info = actualizador.buscar_actualizacion()
    assert info["version"] == "9.0.0" and info["url"].startswith(BASE)


def test_ignora_misma_version_y_urls_ajenas(monkeypatch):
    monkeypatch.setattr(actualizador.requests, "get", lambda *a, **k: _Respuesta(json=_release(tag="v0.0.1")))
    assert actualizador.buscar_actualizacion() is None
    ajena = _release(base="https://evil.example/")
    monkeypatch.setattr(actualizador.requests, "get", lambda *a, **k: _Respuesta(json=ajena))
    assert actualizador.buscar_actualizacion() is None


@pytest.mark.parametrize("valido", [True, False])
def test_instalador_se_valida_con_sha256(monkeypatch, tmp_path, valido):
    contenido = b"instalador"
    huella = hashlib.sha256(contenido if valido else b"otro").hexdigest()

    def get(url, **_k):
        return _Respuesta(texto=f"{huella}  x.exe") if url.endswith(".sha256") else _Respuesta(contenido=contenido)

    monkeypatch.setattr(actualizador.requests, "get", get)
    monkeypatch.setattr(actualizador.tempfile, "gettempdir", lambda: str(tmp_path))
    info = {"version": "9.0.0", "url": BASE + "a.exe", "sha256_url": BASE + "a.exe.sha256"}
    if valido:
        assert actualizador.descargar_instalador(info).read_bytes() == contenido
    else:
        with pytest.raises(RuntimeError):
            actualizador.descargar_instalador(info)
        assert not list(tmp_path.iterdir())
