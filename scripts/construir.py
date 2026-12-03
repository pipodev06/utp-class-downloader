"""Arma el instalador de Windows: PyInstaller (carpeta) → Inno Setup (.exe) → huella .sha256.

Uso (desde la raíz, con el venv):  .venv/Scripts/python scripts/construir.py
Deja en dist/: UTP-Class-Downloader-Setup-<versión>.exe y su .sha256 (los dos van al release;
el actualizador de la app rechaza un instalador sin huella o con huella distinta)."""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from version import VERSION  # noqa: E402

NOMBRE = "UTP Class Downloader"


def buscar_iscc() -> str:
    candidatos = [
        shutil.which("iscc"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ]
    for ruta in candidatos:
        if ruta and Path(ruta).exists():
            return ruta
    sys.exit("No se encontró Inno Setup 6 (ISCC.exe). Instálalo: winget install JRSoftware.InnoSetup")


def main():
    os.chdir(RAIZ)
    import PyInstaller.__main__

    icono = str(RAIZ / "recursos" / "icono.ico")  # absoluta: PyInstaller resuelve relativo a --specpath

    PyInstaller.__main__.run(
        [
            "main_ui.py",
            "--name",
            NOMBRE,
            "--windowed",
            "--onedir",
            "--noconfirm",
            "--clean",
            "--icon",
            icono,
            "--add-data",
            f"{icono}{os.pathsep}recursos",
            "--collect-data",
            "qtawesome",
            "--specpath",
            "build",
        ]
    )
    subprocess.run([buscar_iscc(), "/Q", f"/DAppVersion={VERSION}", "instalador/utp-class-downloader.iss"], check=True)

    instalador = RAIZ / "dist" / f"UTP-Class-Downloader-Setup-{VERSION}.exe"
    huella = hashlib.sha256(instalador.read_bytes()).hexdigest()
    instalador.with_name(instalador.name + ".sha256").write_text(f"{huella}  {instalador.name}\n", encoding="utf-8")
    print(f"Listo: {instalador} ({instalador.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
