"""Hilos de segundo plano: preparar Chromium y correr los flujos."""

import logging
import subprocess
import sys
import threading

from PySide6.QtCore import QThread, Signal

import auth
from estilos import ORANGE

logger = logging.getLogger("utp")


class ChromiumWorker(QThread):
    """Verifica/instala el Chromium de Playwright al abrir la app.
    Funciona tanto corriendo como script como empaquetado en .exe (PyInstaller) —
    invoca el driver interno de Playwright directo, sin depender de 'python -m'."""

    log = Signal(str, str, str)
    terminado = Signal(bool)

    def run(self):
        try:
            from playwright._impl._driver import compute_driver_executable, get_driver_env

            driver_executable, driver_cli = compute_driver_executable()
            self.log.emit("INFO", "gray", "Verificando Chromium (primera vez puede tardar unos minutos)...")
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            resultado = subprocess.run(
                [str(driver_executable), str(driver_cli), "install", "chromium"],
                env=get_driver_env(),
                capture_output=True,
                text=True,
                creationflags=flags,
            )
            if resultado.returncode == 0:
                self.log.emit("SUCCESS", "#22c55e", "Chromium listo")
                self.terminado.emit(True)
            else:
                self.log.emit("WARN", ORANGE, f"No se pudo preparar Chromium: {resultado.stderr[:300]}")
                self.terminado.emit(False)
        except Exception as e:
            self.log.emit("WARN", ORANGE, f"Error verificando Chromium: {e}")
            self.terminado.emit(False)


class Trabajo(QThread):
    """Corre en segundo plano cualquier flujo (listar, materiales, Zoom) sin congelar la UI.
    fn(log, progreso, curso_listo, cancelar) -> resultado. 'terminado' emite el resultado, o None
    si falló. 'cancelar' (threading.Event) lo activa el botón Detener; cada flujo lo revisa."""

    log = Signal(str, str, str)  # nivel, color, mensaje
    progreso = Signal(int, int)  # actual, total
    curso = Signal(dict)  # una entrada de curso apenas está lista (solo el listado)
    terminado = Signal(object)

    def __init__(self, fn, utp_user: str = "", utp_pass: str = ""):
        super().__init__()
        self.fn = fn
        self.utp_user = utp_user
        self.utp_pass = utp_pass
        self.cancelar = threading.Event()

    def run(self):
        # auth.py lee credenciales de módulo; solo hacen falta si el token guardado venció
        if self.utp_user and self.utp_pass:
            auth.UTP_USER = self.utp_user
            auth.UTP_PASS = self.utp_pass
        try:
            resultado = self.fn(
                lambda n, c, m: self.log.emit(n, c, m),
                lambda a, t: self.progreso.emit(a, t),
                lambda curso: self.curso.emit(curso),
                self.cancelar,
            )
            self.terminado.emit(resultado)
        except Exception as e:
            logger.exception("Falló un trabajo en segundo plano")
            self.log.emit("WARN", ORANGE, f"Error: {e}")
            self.terminado.emit(None)
