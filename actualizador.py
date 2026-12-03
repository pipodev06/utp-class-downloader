"""Actualizaciones desde GitHub Releases: consulta la última versión publicada, baja su instalador,
comprueba la huella SHA-256 publicada junto a él y lo ejecuta en modo silencioso."""

import hashlib
import re
import subprocess
import tempfile
from pathlib import Path

import requests

from version import REPO, VERSION

API_ULTIMA = f"https://api.github.com/repos/{REPO}/releases/latest"
_PREFIJO_DESCARGA = f"https://github.com/{REPO}/releases/download/"
_RE_INSTALADOR = re.compile(r"^UTP-Class-Downloader-Setup-\d+\.\d+\.\d+\.exe$")


def numero_version(texto: str) -> tuple[int, ...]:
    """'v2.10.1' → (2, 10, 1). Se compara como tupla: '2.10' es mayor que '2.9'."""
    return tuple(int(x) for x in re.findall(r"\d+", texto)[:3])


def buscar_actualizacion(timeout: int = 10) -> dict | None:
    """{'version', 'url', 'sha256_url', 'pagina'} si GitHub tiene una versión más nueva que la
    instalada y trae su instalador con huella; None si no. Lanza requests.RequestException sin red."""
    res = requests.get(API_ULTIMA, timeout=timeout, headers={"Accept": "application/vnd.github+json"})
    res.raise_for_status()
    datos = res.json()
    version = (datos.get("tag_name") or "").lstrip("v")
    if not version or numero_version(version) <= numero_version(VERSION):
        return None
    assets = {a.get("name", ""): a.get("browser_download_url", "") for a in datos.get("assets") or []}
    instalador = next((n for n in assets if _RE_INSTALADOR.match(n)), None)
    if not instalador:
        return None
    url, sha = assets[instalador], assets.get(f"{instalador}.sha256", "")
    # solo se acepta lo publicado en los releases de este repositorio
    if not (url.startswith(_PREFIJO_DESCARGA) and sha.startswith(_PREFIJO_DESCARGA)):
        return None
    return {"version": version, "url": url, "sha256_url": sha, "pagina": datos.get("html_url") or ""}


def descargar_instalador(info: dict, progreso=None, cancelar=None) -> Path:
    """Baja el instalador a la carpeta temporal y comprueba su SHA-256; si no coincide, lo borra."""
    res = requests.get(info["sha256_url"], timeout=30)
    res.raise_for_status()
    esperado = res.text.split()[0].lower()
    destino = Path(tempfile.gettempdir()) / f"UTP-Class-Downloader-Setup-{info['version']}.exe"
    huella = hashlib.sha256()
    try:
        with requests.get(info["url"], stream=True, timeout=60) as res, open(destino, "wb") as f:
            res.raise_for_status()
            total, hecho = int(res.headers.get("content-length") or 0), 0
            for bloque in res.iter_content(1 << 20):
                if cancelar is not None and cancelar.is_set():
                    raise RuntimeError("Actualización cancelada")
                f.write(bloque)
                huella.update(bloque)
                hecho += len(bloque)
                if progreso and total:
                    progreso(hecho, total)
        if huella.hexdigest() != esperado:
            raise RuntimeError("El instalador descargado no coincide con su huella SHA-256")
    except BaseException:
        destino.unlink(missing_ok=True)
        raise
    return destino


def ejecutar_instalador(ruta: Path):
    """Arranca el instalador sin preguntas; cierra la app abierta y la vuelve a abrir al terminar."""
    subprocess.Popen([str(ruta), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"])
