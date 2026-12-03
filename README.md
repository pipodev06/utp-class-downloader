<div align="center">

# UTP Class Downloader

Aplicación de escritorio para estudiantes de la UTP: descarga en lote los materiales y las grabaciones Zoom de tus cursos en [class.utp.edu.pe](https://class.utp.edu.pe), sin entrar curso por curso.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab)
![PySide6](https://img.shields.io/badge/PySide6-Qt-41cd52)
![Playwright](https://img.shields.io/badge/Playwright-Chromium-2ead33)
![Windows](https://img.shields.io/badge/Windows-10%2F11-0078d4)
![Licencia](https://img.shields.io/badge/licencia-MIT-2da44e)

[Descargar](https://github.com/pipodev06/utp-class-downloader/releases) · [Funciones](#funciones) · [Instalación](#instalación) · [Configuración](#configuración) · [Releases](#releases)

</div>

## Funciones

| Cursos | Descargas |
|---|---|
| Activos y de ciclos pasados · cuánto te falta bajar de cada uno | Materiales (PDF, Office, videos de la UTP enlazados en las lecturas) y grabaciones Zoom · por curso, todo junto o por selección · de 1 a 8 grabaciones en paralelo |
| **Orden** | **Tareas** |
| Una carpeta por semana · videos de YouTube listados en `youtube.html` · reanudable: nunca vuelve a bajar un archivo que ya tienes | Estado y fecha límite de tus tareas y evaluaciones · botón para abrirlas en el portal |

## Tecnologías

| Pieza | Tecnología |
|---|---|
| Lenguaje | Python |
| Interfaz | PySide6 |
| Navegador automatizado | Playwright (Chromium, en segundo plano) |
| Instalador | PyInstaller + Inno Setup, publicado con GitHub Actions |

## Instalación

Descarga `UTP-Class-Downloader-Setup-X.Y.Z.exe` desde [Releases](https://github.com/pipodev06/utp-class-downloader/releases) y ejecútalo (Windows 10/11, 64 bits). Se instala en tu usuario, sin permisos de administrador. La primera vez la app descarga su navegador interno (~190 MB).

> [!NOTE]
> El instalador no está firmado: Windows SmartScreen puede avisar la primera vez. Pulsa **Más información → Ejecutar de todos modos**.

1. En **⚙ Configuración**, escribe tu usuario y contraseña UTP y elige la carpeta de descargas, cuántas descargas en paralelo (1 a 8) y el tema (claro, oscuro o igual que Windows).
2. Pulsa **Iniciar**. El inicio de sesión corre en segundo plano, sin abrir el navegador; solo si el portal pide algo extra se abre una ventana para completarlo.

### Actualizaciones

La app revisa GitHub al abrirse: si hay una versión nueva aparece el botón **Actualizar a vX.Y.Z** (también puedes buscarla con ⟳). Descarga el instalador, comprueba su huella SHA-256, se instala en silencio y vuelve a abrirse.

### Desde el código

Necesitas Python 3.10+ (probado solo en Windows).

```bash
git clone https://github.com/pipodev06/utp-class-downloader.git && cd utp-class-downloader
py -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python main_ui.py
```

## Configuración

| Variable | Para qué |
|---|---|
| `UTP_USER` | Tu usuario del portal UTP (código de alumno) |
| `UTP_PASS` | Tu contraseña del portal UTP |

Son opcionales: puedes escribirlas en **⚙ Configuración** (ahí solo quedan en memoria) o ponerlas en un `.env` (copia `.env.example`). `config.json` guarda la carpeta, el paralelismo y el tema, nunca la contraseña. La app solo se conecta al portal de la UTP, a Zoom y a GitHub (para buscar actualizaciones).

En la app instalada, la configuración, la sesión, los logs y el `.env` van en `%LOCALAPPDATA%\UTP Class Downloader`. Desde el código quedan en la carpeta del proyecto.

> [!WARNING]
> - Zoom borra las grabaciones a los pocos meses: descarga las del ciclo en curso antes de que termine.
> - Al cambiar de cuenta, la sesión anterior sigue en `sesion/`: bórrala antes de entrar con otra cuenta.

## Releases

Las versiones siguen `vMAYOR.MENOR.PARCHE` y se publican solas: al subir un tag `vX.Y.Z` (igual a `version.py`), GitHub Actions verifica el código, arma el instalador con PyInstaller + Inno Setup y lo publica junto a su `.sha256`. Para armarlo en local: `.venv\Scripts\python scripts\construir.py` (requiere [Inno Setup 6](https://jrsoftware.org/isinfo.php)).

## Licencia

[MIT](LICENSE).
