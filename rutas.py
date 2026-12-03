"""Dónde guarda la app sus datos: junto al código en desarrollo; en %LOCALAPPDATA% cuando está
instalada (la carpeta de instalación se reemplaza en cada actualización)."""

import os
import sys
from pathlib import Path

EMPAQUETADA = getattr(sys, "frozen", False)  # True dentro del .exe de PyInstaller

if EMPAQUETADA:
    _LOCAL = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    DATOS = _LOCAL / "UTP Class Downloader"
    # Chromium fuera de la carpeta de instalación: así sobrevive a las actualizaciones
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(_LOCAL / "ms-playwright"))
else:
    DATOS = Path(__file__).parent

DATOS.mkdir(parents=True, exist_ok=True)
SESION_DIR = str(DATOS / "sesion")
CACHE_PATH = DATOS / "cache" / "listado.json"  # último listado (se muestra al abrir)
LOGS_DIR = DATOS / "logs"
CONFIG_PATH = DATOS / "config.json"
ENV_PATH = DATOS / ".env"
