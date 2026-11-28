"""
Descarga real de grabaciones Zoom a partir de lo que ya listó scrape.listar_todo.
Exporta la sesión de Playwright y descarga las grabaciones en paralelo (un solo navegador headless) a:
  BASE_DIR/<ciclo>/<curso>/Semana NN/<grabación>.mp4
Portado de zoom_download.py del proyecto original.
"""

import asyncio
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import async_playwright
from playwright.sync_api import TimeoutError as PwTimeout, sync_playwright

import auth
from scrape import DETENIDA, carpeta_curso, descargado, marcar_de_internet, ruta_archivo, sesion_api

ERRORES_ZOOM = [
    "esta grabación no existe",
    "this recording does not exist",
    "recording does not exist",
    "3.301",
    "3301",
    "no longer available",
    "ya no está disponible",
    "has been deleted",
]


_RE_BOTON_DESCARGA = re.compile(r"^(download|descargar)\s*\(", re.I)
ZOOM_SSO = "https://utpvirtual.zoom.us/web/sso/login?en=signin"
_HOST_MICROSOFT = "login.microsoftonline.com"


def _host(url: str) -> str:
    u = urlparse(url)
    return (u.hostname or "") if u.scheme == "https" else ""


class ZoomPideLogin(Exception):
    """La grabación redirigió a 'Sign In | Zoom': la sesión no tiene cookies de Zoom (SSO UTP vía Microsoft)."""


def _pide_login(page) -> bool:
    return "zoom.us/signin" in page.url or "/web/sso/" in page.url


def _login_zoom(page, log=print):
    """SSO de Zoom de la UTP: Microsoft con <UTP_USER>@utp.edu.pe + UTP_PASS (sin MFA, probado 2026-11-09).
    Acepta "¿Mantener la sesión iniciada?" para que las cookies de Zoom duren entre corridas."""
    if not auth.UTP_USER or not auth.UTP_PASS:
        raise ZoomPideLogin("Faltan UTP_USER/UTP_PASS para iniciar sesión en Zoom")
    correo = auth.UTP_USER if "@" in auth.UTP_USER else f"{auth.UTP_USER}@utp.edu.pe"
    log("INFO", "gray", "Iniciando sesión en Zoom (SSO UTP / Microsoft)...")
    page.goto(ZOOM_SSO, wait_until="domcontentloaded", timeout=40000)
    page.get_by_role("button", name="Continue").click()
    page.wait_for_url(lambda u: _host(u) == _HOST_MICROSOFT, timeout=30000)
    page.locator("input[name=loginfmt]").fill(correo)
    page.locator("#idSIButton9").click()
    try:
        page.locator("input[name=passwd]").wait_for(state="visible", timeout=20000)
    except PwTimeout:
        raise ZoomPideLogin("Microsoft no aceptó el correo UTP para Zoom") from None
    if _host(page.url) != _HOST_MICROSOFT:  # nunca escribir la clave fuera del login real de Microsoft
        raise ZoomPideLogin(f"El login de Zoom llevó a un sitio inesperado ({_host(page.url)})")
    page.locator("input[name=passwd]").fill(auth.UTP_PASS)
    page.locator("#idSIButton9").click()
    for _ in range(30):
        page.wait_for_timeout(1000)
        if "zoom.us" in page.url and not _pide_login(page):
            log("SUCCESS", "#22c55e", "Sesión de Zoom iniciada")
            return
        error = page.locator("#passwordError")
        if error.count() and error.is_visible():
            raise ZoomPideLogin("Microsoft rechazó la contraseña para Zoom")
        mantener = page.locator("#KmsiCheckboxField, #idBtn_Back")
        if mantener.count() and mantener.first.is_visible():
            page.locator("#idSIButton9").click()  # ¿Mantener la sesión iniciada? → Sí
    raise ZoomPideLogin("El login de Zoom no terminó (¿pide un código de verificación?)")


def exportar_sesion(sesion_dir: str, url_prueba: str, log=print) -> dict:
    """Cookies de la sesión para los navegadores de descarga. Antes comprueba con una grabación
    que Zoom la acepte; si redirige a Sign In, inicia sesión por SSO y vuelve a comprobar."""
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(user_data_dir=sesion_dir, headless=True)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(url_prueba, wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(3000)
            if _pide_login(page):
                _login_zoom(page, log)
                page.goto(url_prueba, wait_until="domcontentloaded", timeout=40000)
                page.wait_for_timeout(3000)
                if _pide_login(page):
                    raise ZoomPideLogin("Zoom sigue pidiendo iniciar sesión después del SSO")
            return ctx.storage_state()
        finally:
            ctx.close()


ESPERA_PAGINA = 60  # s máximos para que aparezca el botón de descarga o un aviso
ESPERA_INICIO = 180  # s para que empiece la descarga tras el clic (una vez iniciada no hay límite)
ESPERA_REINTENTO = 5  # s antes del segundo intento
MAX_FALLOS_CON_REINTENTO = 3  # corridas fallidas tras las cuales se intenta una sola vez

_SELECTORES_DESCARGA = (
    "a[download]",
    "[data-testid='download-btn']",
    ".recording-download-btn",
    "button[aria-label*='Download']",
)


def leer_fallos(marca: Path) -> int:
    """Corridas en las que la grabación falló, según su archivo .fail (0 si no existe)."""
    try:
        texto = marca.read_text(encoding="utf-8").strip()
    except OSError:
        return 0
    return int(texto) if texto.isdigit() else 1  # las marcas antiguas están vacías


def intentos_permitidos(fallos: int) -> int:
    """Intentos dentro de una corrida. La grabación nunca se abandona (Zoom la borra pronto),
    pero la que ya falló varias veces no vuelve a gastar tiempo reintentando."""
    return 1 if fallos >= MAX_FALLOS_CON_REINTENTO else 2


class _Navegador:
    """Un solo Chromium para todas las grabaciones; se vuelve a abrir si se cae."""

    def __init__(self, playwright):
        self._playwright = playwright
        self._navegador = None
        self._candado = asyncio.Lock()

    async def obtener(self):
        async with self._candado:
            if self._navegador is None or not self._navegador.is_connected():
                self._navegador = await self._playwright.chromium.launch(headless=True)
            return self._navegador

    async def cerrar(self):
        if self._navegador is not None:
            await self._navegador.close()


async def _grabacion_borrada(page) -> bool:
    body = (await page.inner_text("body") or "").lower()
    return any(err in body for err in ERRORES_ZOOM)


async def _buscar_boton(page):
    for selector in _SELECTORES_DESCARGA:
        boton = await page.query_selector(selector)
        if boton and await boton.is_visible():
            return boton
    # el botón real dice "Download (182 MB)"; hay otros con "Download" (Download Center,
    # Download the Zoom app) que sacan de la página, por eso se exige el tamaño entre paréntesis
    for boton in await page.query_selector_all("a, button"):
        texto = (await boton.text_content() or "").strip()
        if _RE_BOTON_DESCARGA.match(texto) and await boton.is_visible():
            return boton
    return None


async def _esperar_inicio(page, descargas: list, cancelar: threading.Event) -> str:
    """Pulsa el botón apenas aparece y espera a que empiece la descarga.
    Devuelve 'descarga', 'borrada', 'detenida' o 'sin_descarga'."""
    inicio = time.monotonic()
    pulsado = False
    while not descargas:
        if cancelar.is_set():
            return "detenida"
        if _pide_login(page):
            raise ZoomPideLogin()  # sin cookies de Zoom: no tiene sentido esperar ni marcar .fail
        transcurrido = time.monotonic() - inicio
        try:
            if await _grabacion_borrada(page):
                return "borrada"
            if not pulsado:
                boton = await _buscar_boton(page)
                if boton:
                    await boton.click(timeout=5000)
                    pulsado = True
        except Exception:  # la página está navegando: se vuelve a mirar en la siguiente vuelta
            pass
        if transcurrido > (ESPERA_INICIO if pulsado else ESPERA_PAGINA):
            return "sin_descarga"
        await asyncio.sleep(0.5)
    return "descarga"


async def _guardar(descarga, parcial: Path, cancelar: threading.Event) -> bool:
    """Guarda la descarga en 'parcial'. False si se pulsó Detener (la descarga se corta)."""
    tarea = asyncio.ensure_future(descarga.save_as(str(parcial)))
    while not tarea.done():
        if cancelar.is_set():
            await descarga.cancel()
            await asyncio.gather(tarea, return_exceptions=True)
            return False
        await asyncio.wait({tarea}, timeout=0.5)
    tarea.result()  # propaga el error si la descarga falló
    return True


async def _intentar(navegador: _Navegador, rec: dict, storage_state: dict, cancelar: threading.Event):
    """Un intento de descarga → (estado, mensaje), estado en ok / omitida / fallo / detenida."""
    titulo = rec["titulo"]
    destino = rec["destino"]
    parcial = destino.with_name(destino.name + ".part")
    ctx = None
    try:
        ctx = await (await navegador.obtener()).new_context(
            storage_state=storage_state,
            accept_downloads=True,
            viewport={"width": 1024, "height": 768},
        )
        descargas: list = []
        ctx.on("download", lambda d: descargas.append(d))  # un método nativo no sirve aquí
        page = await ctx.new_page()
        await page.goto(rec["grabacion"], wait_until="domcontentloaded", timeout=40000)
        resultado = await _esperar_inicio(page, descargas, cancelar)
        if resultado == "borrada":
            destino.with_suffix(".skip").touch()
            destino.with_suffix(".fail").unlink(missing_ok=True)
            return "omitida", f"ya no existe en Zoom: {titulo[:50]}"
        if resultado == "sin_descarga":
            return "fallo", f"no descargó: {titulo[:55]}"
        if resultado == "detenida" or not await _guardar(descargas[0], parcial, cancelar):
            return "detenida", DETENIDA
        parcial.replace(destino)  # desde .part: un corte no deja un .mp4 truncado como "completo"
    except ZoomPideLogin:
        raise
    except Exception as e:
        return "fallo", f"no descargó: {titulo[:55]} — {repr(e)[:120]}"
    finally:
        if ctx is not None:
            try:
                await ctx.close()
            except Exception:
                pass
        parcial.unlink(missing_ok=True)

    if not descargado(destino):
        return "fallo", f"descarga vacía: {titulo[:55]}"
    destino.with_suffix(".fail").unlink(missing_ok=True)
    marcar_de_internet(destino, rec["grabacion"])
    mb = destino.stat().st_size / 1024 / 1024
    return "ok", f"{titulo[:55]} ({mb:.0f} MB)"


async def _descargar_uno(navegador: _Navegador, rec: dict, storage_state: dict, cancelar: threading.Event):
    """Una grabación con sus reintentos. Si se cancela no se marca .fail: queda pendiente."""
    if cancelar.is_set():
        return "detenida", DETENIDA

    destino = rec["destino"]  # <curso>/Semana NN/<nombre>.mp4
    destino.parent.mkdir(parents=True, exist_ok=True)
    marca_fail = destino.with_suffix(".fail")
    fallos = leer_fallos(marca_fail)
    intentos = intentos_permitidos(fallos)

    for intento in range(1, intentos + 1):
        estado, mensaje = await _intentar(navegador, rec, storage_state, cancelar)
        if estado != "fallo":
            return estado, mensaje
        if intento < intentos:
            await asyncio.sleep(ESPERA_REINTENTO)
            if cancelar.is_set():
                return "detenida", DETENIDA

    marca_fail.write_text(str(fallos + 1), encoding="utf-8")
    return "fallo", mensaje + (f" (ya falló en {fallos + 1} corridas)" if fallos else "")


async def _descargar_todas(pendientes, storage_state, workers, log, progreso, cancelar) -> tuple[dict, bool]:
    """(cuenta por estado, ¿Zoom pidió iniciar sesión?)."""
    cuenta = {"ok": 0, "omitida": 0, "fallo": 0, "detenida": 0}
    pide_login = False
    cupo = asyncio.Semaphore(workers)

    async with async_playwright() as p:
        navegador = _Navegador(p)

        async def con_cupo(rec):
            async with cupo:
                return await _descargar_uno(navegador, rec, storage_state, cancelar)

        try:
            tareas = [asyncio.ensure_future(con_cupo(r)) for r in pendientes]
            for procesados, siguiente in enumerate(asyncio.as_completed(tareas), start=1):
                try:
                    estado, msg = await siguiente
                    cuenta[estado] += 1
                    if estado == "ok":
                        log("SUCCESS", "#22c55e", msg)
                    elif estado != "detenida":
                        log("WARN", "#f59e0b", msg)
                except ZoomPideLogin:
                    if not pide_login:  # se corta todo: las demás grabaciones darían lo mismo
                        pide_login = True
                        cancelar.set()
                except Exception as e:
                    cuenta["fallo"] += 1
                    log("WARN", "#f59e0b", f"excepción: {e}")
                progreso(procesados, len(pendientes))
        finally:
            await navegador.cerrar()
    return cuenta, pide_login


def descargar_zoom(
    sesion_dir: str,
    base_dir: str,
    cursos: list[dict],
    workers: int = 4,
    log=print,
    progreso=lambda actual, total: None,
    cancelar: threading.Event | None = None,
) -> dict:
    """Descarga las grabaciones de 'cursos' (entradas de scrape.listar_todo, sin re-consultar la API).
    Solo lanza el navegador si falta alguna: las ya bajadas o marcadas .skip se saltan antes."""
    cancelar = cancelar or threading.Event()

    pendientes = []
    ya = 0
    for curso in cursos:
        carpeta = carpeta_curso(base_dir, curso)
        for g in curso["videos"]:
            destino = ruta_archivo(carpeta, f"{g['archivo']}.mp4")
            if descargado(destino) or destino.with_suffix(".skip").exists():
                ya += 1
                continue
            pendientes.append({"titulo": g["titulo"], "destino": destino, "grabacion": g["url"]})

    total = len(pendientes)
    log("SUCCESS", "#22c55e", f"{total} grabaciones por bajar ({ya} ya descargadas o no disponibles)")
    if not pendientes:
        return {"ok": 0, "fail": 0}

    sesion_api(sesion_dir, log=log)  # asegura sesión UTP vigente (login solo si el token venció)

    log("INFO", "gray", "Comprobando sesión de Zoom...")
    try:
        storage = exportar_sesion(sesion_dir, pendientes[0]["grabacion"], log)
    except ZoomPideLogin as e:
        log("WARN", "#f59e0b", f"Zoom: {e}")
        return {"ok": 0, "fail": 0, "zoom_login": True}

    cuenta, pide_login = asyncio.run(_descargar_todas(pendientes, storage, workers, log, progreso, cancelar))

    resumen = {"ok": cuenta["ok"], "fail": cuenta["fallo"]}
    if pide_login:
        log(
            "WARN",
            "#f59e0b",
            "Zoom pide iniciar sesión (SSO UTP con Microsoft) — descarga detenida, "
            "no se marcó ninguna grabación como fallida",
        )
        return {**resumen, "zoom_login": True}
    detalle = f"{cuenta['ok']} ok, {cuenta['omitida']} ya no existen en Zoom, {cuenta['fallo']} fallidas"
    if cancelar.is_set():
        log("WARN", "#f59e0b", f"Descarga Zoom detenida — {detalle}, {cuenta['detenida']} quedan pendientes")
        return {**resumen, "detenido": True}
    log("SUCCESS", "#22c55e", f"Descarga Zoom completa — {detalle}")
    return resumen
