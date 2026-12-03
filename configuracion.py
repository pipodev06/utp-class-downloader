"""Configuración local (config.json) y resumen de la carpeta de descargas."""

import json
import re
from pathlib import Path

import auth
from rutas import CONFIG_PATH

# config local (carpeta, nº de descargas en paralelo y tema). La contraseña NUNCA se guarda aquí:
# usuario/clave vienen del .env (UTP_USER/UTP_PASS, que carga auth.py) o se escriben en ⚙.
CONFIG_GUARDABLE = ("base_dir", "zoom_workers", "tema")


def cargar_config() -> dict:
    config = {
        "utp_user": auth.UTP_USER or "",
        "utp_pass": auth.UTP_PASS or "",
        "base_dir": str(Path.home() / "Documents" / "utp-class-downloader"),
        "zoom_workers": 4,
        "tema": "sistema",  # sistema | claro | oscuro
    }
    try:
        guardado = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        config.update({k: guardado[k] for k in CONFIG_GUARDABLE if k in guardado})
    except (OSError, ValueError):
        pass
    return config


def guardar_config(config: dict):
    datos = {k: config[k] for k in CONFIG_GUARDABLE}
    CONFIG_PATH.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def resumir_carpeta(ruta: str) -> dict | None:
    """Conteo rápido de una carpeta de descargas. None si no existe."""
    base = Path(ruta).expanduser()
    if not base.is_dir():
        return None
    periodos = sorted(
        (p.name for p in base.iterdir() if p.is_dir() and re.match(r"^\d{4}-I{1,2}$", p.name)), reverse=True
    )
    archivos = videos = 0
    for p in periodos:
        for f in (base / p).rglob("*"):
            if f.is_file() and f.suffix not in (".skip", ".fail", ".part"):
                archivos += 1
                videos += f.suffix == ".mp4"
    return {"periodos": periodos, "archivos": archivos, "videos": videos}
