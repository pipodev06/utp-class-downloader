"""
Lógica de scraping (sin Qt) — login + listar cursos/materiales/videos.
Reusa auth.py para el login; el resto está portado de scraper.py original.
"""

import base64
import html
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

import auth

API = "https://api-pao.utpxpedition.com"
BASE_URL = "https://class.utp.edu.pe"

# la API de cursos solo trae el código crudo ("2263"), no una etiqueta legible —
# mismo patrón que config.py del proyecto original: "22" + último dígito del año + 2=I/3=II
_RE_PERIODO = re.compile(r"^22([0-9])([23])$")
_PERIODO_ROMANO = {"2": "I", "3": "II"}


def resolver_ciclo(periodo: str) -> str:
    m = _RE_PERIODO.match(periodo or "")
    if not m:
        # se sanitiza: el periodo viene de la API y termina siendo una carpeta
        return "Otros" if periodo == "9999" else (sanitizar(periodo or "") or "sin_ciclo")
    anio = 2020 + int(m.group(1))
    return f"{anio}-{_PERIODO_ROMANO[m.group(2)]}"


_RESERVADOS_WINDOWS = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitizar(nombre: str) -> str:
    """Nombre válido en Windows. Los saltos de línea/tabs (vienen en algunos títulos del portal)
    pasan a espacio: un '\\n' en la ruta abortaba la descarga entera (WinError 123).
    '.', '..' y nombres reservados (CON, NUL, COM1...) se anteponen con '_'."""
    nombre = re.sub(r"\s*[\x00-\x1f]+\s*", " ", nombre)
    nombre = re.sub(r'[\\/:*?"<>|]', "_", nombre).strip()[:120]
    if nombre.strip(" .") == "" or nombre.split(".")[0].strip().upper() in _RESERVADOS_WINDOWS:
        nombre = f"_{nombre}"
    return nombre


SKIP_TIPOS = {"HTML", "FORUM", "TASK", "QUIZ", "SURVEY", "URL", "TEXT", "LINK", "H5P", "HOMEWORK", "ZOOM", "EVALUATION"}

EXT_OK = {
    ".pdf",
    ".pptx",
    ".ppt",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".zip",
    ".rar",
    ".7z",
    ".mp4",
    ".mp3",
    ".png",
    ".jpg",
    ".jpeg",
}


def obtener_token(sesion_dir: str, log=print) -> tuple[str, str, dict]:
    """Inicia sesión en el portal con Chromium oculto y captura el Bearer que manda a la API.
    Si oculto no lo consigue (p. ej. el portal pide un paso extra), reintenta con la ventana visible."""
    capturado = _capturar_token(sesion_dir, log, visible=False)
    if not capturado.get("token"):
        log("WARN", "El inicio de sesión oculto no terminó — se abre el navegador para completarlo")
        capturado = _capturar_token(sesion_dir, log, visible=True)

    token = capturado.get("token", "")
    if not token:
        raise RuntimeError("No se capturó el token — verifica que el portal carga correctamente")

    student_id = _claims(token).get("sub", "")
    log("SUCCESS", f"Sesión iniciada y guardada — Student ID: {student_id}")
    return token, student_id, capturado.get("headers", {})


def _capturar_token(sesion_dir: str, log, visible: bool) -> dict:
    capturado: dict = {}
    with sync_playwright() as p:
        context = auth.abrir_contexto(p, sesion_dir, visible=visible)
        try:
            page = context.pages[0] if context.pages else context.new_page()

            def on_request(req):
                if "api-pao.utpxpedition.com" in req.url and not capturado.get("token"):
                    cabecera = req.headers.get("authorization", "")
                    if cabecera.startswith("Bearer "):
                        capturado["token"] = cabecera.split(" ", 1)[1]
                        capturado["headers"] = dict(req.headers)

            page.on("request", on_request)
            log("INFO", "Iniciando sesión en el portal...")
            try:
                auth.navegar(page, f"{BASE_URL}/student/courses")
            except RuntimeError as e:
                if not visible:
                    raise
                # sin credenciales (o formulario distinto): la persona inicia sesión en la ventana
                log("WARN", f"{e} — completa el inicio de sesión en la ventana del navegador")
            # visible: tiempo para que la persona complete lo que pida el portal
            for intento in range(240 if visible else 30):
                if capturado.get("token"):
                    break
                if intento == 4 and not auth.necesita_login(page):  # no recargar mientras alguien escribe
                    page.reload()
                page.wait_for_timeout(500)
        except (RuntimeError, PlaywrightError) as e:  # p. ej. la persona cerró la ventana
            log("WARN", str(e).splitlines()[0])
        finally:
            context.close()
    return capturado


def _claims(token: str) -> dict:
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))  # JWT usa base64 URL-safe


# El Bearer del portal dura 24 h: se guarda junto a la sesión de Playwright (sesion/, ignorada
# por git, ya contiene las cookies) y se reutiliza sin abrir Chromium mientras le queden > 10 min.
_MARGEN_TOKEN = 600
PARALELO_API = 8  # medido: 26 cursos en 2,1 s con 8 a la vez vs 27,8 s en serie


def _ruta_token(sesion_dir: str) -> Path:
    return Path(sesion_dir) / "token.json"


def token_vigente(sesion_dir: str) -> bool:
    try:
        datos = json.loads(_ruta_token(sesion_dir).read_text(encoding="utf-8"))
        return datos["exp"] - time.time() > _MARGEN_TOKEN
    except (OSError, ValueError, KeyError):
        return False


def invalidar_token(sesion_dir: str):
    _ruta_token(sesion_dir).unlink(missing_ok=True)


def sesion_api(sesion_dir: str, log=print) -> tuple[str, requests.Session]:
    """(student_id, Session HTTP con el Bearer). Reutiliza el token guardado si sigue vigente;
    si no, inicia sesión (Chromium oculto) y guarda el nuevo."""
    if token_vigente(sesion_dir):
        datos = json.loads(_ruta_token(sesion_dir).read_text(encoding="utf-8"))
        headers, student_id = datos["headers"], datos["student_id"]
        hasta = time.strftime("%d/%m %H:%M", time.localtime(datos["exp"]))
        log("INFO", f"Sesión reutilizada (vigente hasta {hasta}) — sin abrir el navegador")
    else:
        token, student_id, headers = obtener_token(sesion_dir, log=log)
        Path(sesion_dir).mkdir(exist_ok=True)
        _ruta_token(sesion_dir).write_text(
            json.dumps({"headers": headers, "student_id": student_id, "exp": _claims(token)["exp"]}),
            encoding="utf-8",
        )
    http = requests.Session()
    http.headers.update(headers)
    return student_id, http


def sesiones_por_hilo(cabeceras=None):
    """Devuelve una función que da la Session del hilo que la llama (requests no garantiza que
    una Session se pueda compartir entre hilos)."""
    local = threading.local()

    def sesion() -> requests.Session:
        if not hasattr(local, "http"):
            local.http = requests.Session()
            local.http.headers.update(cabeceras or {})
        return local.http

    return sesion


def api_get(url: str, http: requests.Session):
    """JSON de la API, o None si falla (red, 401/403 de token vencido, etc.)."""
    try:
        res = http.get(url, timeout=30)
        if not res.ok:
            return None
        return res.json()
    except (requests.RequestException, ValueError):
        return None


def obtener_cursos(student_id: str, http: requests.Session) -> list[dict]:
    data = api_get(f"{API}/learning/student/{student_id}/dashboard-courses", http)
    if not data:
        return []
    items = data if isinstance(data, list) else (data.get("data") or [])
    cursos = []
    for c in items:
        if isinstance(c, dict) and c.get("courseId") and c.get("sectionId"):
            cursos.append(
                {
                    "nombre": c.get("name", "sin_nombre"),
                    "courseId": c["courseId"],
                    "sectionId": c["sectionId"],
                    "periodo": str(c.get("period", "")),
                }
            )
    return cursos


def obtener_contenido(course_id: str, section_id: str, http: requests.Session) -> list[dict] | None:
    """Contenidos del curso con su semana en '_week'. None si la API falló (≠ curso vacío)."""
    resp = api_get(f"{API}/course/student/courses/{course_id}/sections/{section_id}/full", http)
    if resp is None:
        return None
    # 'x or []' en cada nivel: la API a veces manda null en vez de lista y eso tumbaba el listado
    items = []
    for unity in (resp.get("data") or {}).get("unities") or []:
        for theme in unity.get("themes") or []:
            week = theme.get("weekNumber") or 0
            for content in theme.get("contents") or []:
                content["_week"] = week
                items.append(content)
    return items


def obtener_zoom(course_id: str, section_id: str, http: requests.Session) -> list[dict] | None:
    resp = api_get(
        f"{API}/course/student/video-conference/meeting?courseId={course_id}&sectionId={section_id}",
        http,
    )
    if resp is None:
        return None
    return (resp.get("data") or {}).get("listVideoConferenceResponse") or []


def _nombre_unico(base: str, usados: dict) -> str:
    """Si el nombre ya salió en este curso, agrega ' (2)', ' (3)'...
    La primera aparición conserva el nombre de siempre, así no se re-descarga lo que ya existe.
    La clave ignora mayúsculas: en NTFS 'Práctica' y 'práctica' son el mismo archivo."""
    clave = base.casefold()
    usados[clave] = usados.get(clave, 0) + 1
    return base if usados[clave] == 1 else f"{base} ({usados[clave]})"


_RE_SUFIJO_REPETIDO = re.compile(r" \(\d+\)(?=(\.\w{1,5})?$)")


def _sin_sufijo(archivo: str) -> str:
    return _RE_SUFIJO_REPETIDO.sub("", archivo).casefold()


def _nombres_estables(candidatos: list[tuple], previos: list[dict] | None) -> list[str]:
    """Nombre en disco de cada candidato (url, base, armar), en el orden de la API;
    armar(nombre) da la ruta relativa. Una URL que ya estaba en 'previos' conserva su nombre
    (salvo que cambie su título o semana), así el sufijo ' (2)' no depende del orden.
    La URL se compara sin la consulta, que puede llevar una firma temporal."""
    anteriores = {p["url"].split("?")[0]: p["archivo"] for p in previos or []}
    nombres: list = [None] * len(candidatos)
    ocupados: set = set()
    for i, (url, base, armar) in enumerate(candidatos):
        previo = anteriores.get(url.split("?")[0])
        if previo and previo.casefold() not in ocupados and _sin_sufijo(previo) == _sin_sufijo(armar(base)):
            nombres[i] = previo
            ocupados.add(previo.casefold())
    usados: dict = {}
    for i, (_url, base, armar) in enumerate(candidatos):
        if nombres[i] is not None:
            continue
        nombre = armar(_nombre_unico(base, usados))
        while nombre.casefold() in ocupados:
            nombre = armar(_nombre_unico(base, usados))
        nombres[i] = nombre
        ocupados.add(nombre.casefold())
    return nombres


# solo se descarga por https y desde los servidores de la UTP (S3) y Zoom
_HOSTS_ARCHIVOS = (".amazonaws.com",)
_HOSTS_ZOOM = (".zoom.us",)


def url_permitida(url: str, hosts: tuple[str, ...]) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and bool(u.hostname) and u.hostname.endswith(hosts)


# ── organización en disco: <periodo>/<curso>/Semana NN/<archivo> (semana 0 → General) ──


def carpeta_semana(semana: int) -> str:
    return f"Semana {semana:02d}" if semana else "General"


def _ruta_material(semana: int, base_con_prefijo: str, ext: str) -> str:
    """'S05_Práctica (2)' → 'Semana 05/Práctica (2).pdf'.
    Es el nombre histórico (con prefijo, ya recortado a 120) sin 'S05_': no cambiarlo, o los
    archivos ya descargados se volverían a bajar con otro nombre."""
    return f"{carpeta_semana(semana)}/{base_con_prefijo[4:].strip()}{ext}"


_RE_SEMANA = re.compile(r"semana\s*(\d{1,2})", re.I)


def semana_de_texto(texto: str) -> int:
    """'Semana 1' / 'CÁLCULO II (21180) ( Semana 12 ) -Lunes' → 1 / 12; 0 si no dice."""
    m = _RE_SEMANA.search(texto or "")
    return int(m.group(1)) if m else 0


# archivos enlazados DENTRO de las lecturas (contenido HTML): documentos y videos de la UTP.
# mp3 (audios de Inglés) e imágenes (banners) se dejan fuera a propósito.
EXT_INCRUSTADOS = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".mp4", ".m4v"}
# href/src con comillas dobles, simples o SIN comillas (el contenido migrado de Canvas trae
# href=https://...pdf sin comillas y se perdía). Grupos: 1 = "...", 2 = '...', 3 = sin comillas.
_VALOR_URL = r"""\s*=\s*(?:"(https?://[^"]+)"|'(https?://[^']+)'|(https?://[^\s"'<>]+))"""
_RE_ENLACE_HTML = re.compile(r"<(?:a|source|video|embed)\b[^>]*?\b(?:href|src)" + _VALOR_URL, re.I)
_RE_YOUTUBE_HTML = re.compile(r"\b(?:href|src)" + _VALOR_URL, re.I)
_ES_YOUTUBE = re.compile(r"^https?://(?:www\.)?(?:youtube\.com|youtu\.be)/", re.I)


def _urls(patron: re.Pattern, texto: str) -> list[str]:
    return [next(g for g in grupos if g) for grupos in patron.findall(texto)]


_RE_YOUTUBE_ID = re.compile(r"(?:embed/|watch\?v=|youtu\.be/|shorts/)([\w-]{11})")


_RE_PREFIJO_EMOJI = re.compile(r"^[^\w(¿¡]+")  # '📺 Video...' → 'Video...'
_RE_SUFIJO_S3 = re.compile(r"(?:_[A-Z0-9]{6})+$")  # 'Lectura_WGZAGL_ISVGIB' → 'Lectura'


def limpiar_titulo(titulo: str) -> str:
    """Quita emojis/símbolos del inicio ('📝', '🔴 ') que el portal pone en los títulos."""
    return _RE_PREFIJO_EMOJI.sub("", titulo or "").strip()


def _nombre_original(url: str) -> str:
    """'.../Semana%2B01%2B-%2BLectura_WGZAGL.pdf' → 'Semana 01 - Lectura' (sin extensión)."""
    base = unquote(unquote(url.split("?")[0].rsplit("/", 1)[-1])).replace("+", " ")
    return _RE_SUFIJO_S3.sub("", Path(base).stem).strip()


def _incrustados(item: dict) -> list[tuple[str, str]]:
    """[(url, nombre_original)] de archivos útiles dentro de una lectura HTML o MULTIMEDIA."""
    meta = item.get("metadata") or {}
    urls = [f.get("url") or "" for f in meta.get("formats") or []]
    urls += _urls(_RE_ENLACE_HTML, meta.get("contentHtml") or "")
    resultado = []
    for url in urls:
        url = html.unescape(url)
        if (
            url_permitida(url, _HOSTS_ARCHIVOS)
            and "upload-file-storage" in url
            and Path(unquote(url.split("?")[0])).suffix.lower() in EXT_INCRUSTADOS
        ):
            resultado.append((url, _nombre_original(url)))
    return resultado


def materiales_descargables(items: list[dict], previos: list[dict] | None = None) -> list[dict]:
    """Archivos descargables del curso: [{archivo, url}]. Única fuente del nombre en disco.
    Incluye los archivos sueltos (FILE) y los enlazados dentro de las lecturas; cada URL una sola vez."""
    candidatos = []  # (url, base, armar) para _nombres_estables
    vistos: set = set()

    def agregar(url: str, semana: int, titulo: str, ext: str):
        base = sanitizar(f"S{semana:02d}_{titulo}")
        candidatos.append((url, base, lambda nombre: _ruta_material(semana, nombre, ext)))

    # 1ª pasada: archivos sueltos (nombres históricos, no deben cambiar)
    for item in items:
        tipo = (item.get("type") or "").upper()
        meta = item.get("metadata") or {}
        if tipo in SKIP_TIPOS or tipo == "MULTIMEDIA":
            continue
        url = (
            meta.get("url") or meta.get("videoUrl") or meta.get("fileUrl") or meta.get("src") or meta.get("link") or ""
        )
        if not url_permitida(url, _HOSTS_ARCHIVOS):
            continue
        ext = Path(unquote(url.split("?")[0])).suffix.lower()
        if ext not in EXT_OK:  # también en S3: nada de .exe/.lnk/.hta aunque vengan de la UTP
            continue
        if url in vistos:
            continue
        vistos.add(url)
        titulo = item.get("title") or item.get("name") or "archivo"
        agregar(url, item.get("_week") or 0, titulo, ext or ".bin")

    # 2ª pasada: archivos enlazados dentro de las lecturas (si no salieron ya como sueltos)
    for item in items:
        if (item.get("type") or "").upper() not in ("HTML", "MULTIMEDIA"):
            continue
        titulo = limpiar_titulo(item.get("title")) or "lectura"
        for url, original in _incrustados(item):
            if url in vistos:
                continue
            vistos.add(url)
            ext = Path(unquote(url.split("?")[0])).suffix.lower()
            agregar(url, item.get("_week") or 0, f"{titulo} - {original}", ext)
    nombres = _nombres_estables(candidatos, previos)
    return [{"archivo": nombre, "url": url} for nombre, (url, _base, _armar) in zip(nombres, candidatos, strict=True)]


def enlaces_youtube(items: list[dict]) -> list[dict]:
    """Videos de YouTube citados en el curso (lecturas HTML y enlaces URL): [{semana, titulo, url}].
    No se descargan (términos de YouTube): solo se guardan para abrirlos rápido."""
    resultado = []
    vistos: set = set()
    for item in items:
        meta = item.get("metadata") or {}
        texto = (meta.get("contentHtml") or "") + f' href="{meta.get("url") or ""}"'
        for url in (u for u in _urls(_RE_YOUTUBE_HTML, texto) if _ES_YOUTUBE.match(u)):
            m = _RE_YOUTUBE_ID.search(html.unescape(url))
            if not m or m.group(1) in vistos:
                continue
            vistos.add(m.group(1))
            resultado.append(
                {
                    "semana": item.get("_week") or 0,
                    "titulo": (item.get("title") or "").strip(),
                    "url": f"https://www.youtube.com/watch?v={m.group(1)}",
                }
            )
    return resultado


def escribir_indice_youtube(carpeta: Path, nombre_curso: str, enlaces: list[dict]) -> bool:
    """Guarda <curso>/youtube.html con los enlaces agrupados por semana (doble clic → navegador).
    Devuelve True si el archivo cambió."""
    if not enlaces:
        return False
    filas = []
    semana_actual = None
    for e in sorted(enlaces, key=lambda e: e["semana"]):
        if e["semana"] != semana_actual:
            semana_actual = e["semana"]
            filas.append(f"<h2>{'Semana ' + str(semana_actual) if semana_actual else 'General'}</h2>")
        filas.append(f'<p><a href="{e["url"]}" target="_blank">{html.escape(e["titulo"] or e["url"])}</a></p>')
    contenido = (
        '<!doctype html><meta charset="utf-8">'
        f"<title>YouTube — {html.escape(nombre_curso)}</title>"
        "<style>body{font:15px Segoe UI,sans-serif;max-width:760px;margin:32px auto;padding:0 16px;"
        "background:#0e1013;color:#e5e7eb}h1{font-size:20px}h2{font-size:15px;color:#9aa1ac;"
        "margin-top:24px}a{color:#3b82f6;text-decoration:none}a:hover{text-decoration:underline}</style>"
        f"<h1>{html.escape(nombre_curso)} — videos de YouTube</h1>" + "".join(filas)
    )
    destino = carpeta / "youtube.html"
    if destino.exists() and destino.read_text(encoding="utf-8") == contenido:
        return False
    carpeta.mkdir(parents=True, exist_ok=True)
    destino.write_text(contenido, encoding="utf-8")
    return True


def grabaciones(zoom: list[dict], previos: list[dict] | None = None) -> list[dict]:
    """Grabaciones con URL: [{titulo, archivo ('Semana NN/<nombre>', sin extensión), url}].
    Varias clases comparten título (ej. 'CURSO - 19591'), por eso el nombre se desambigua
    (por curso, igual que antes: el nombre de archivo no cambió, solo la carpeta)."""
    titulos, candidatos = [], []
    for clase in zoom:
        url = clase.get("playUrl") or ""
        if not url_permitida(url, _HOSTS_ZOOM):
            continue
        titulo = clase.get("title") or "sin_titulo"
        semana = semana_de_texto(clase.get("weekNumber")) or semana_de_texto(titulo)
        carpeta = carpeta_semana(semana)
        titulos.append(titulo)
        candidatos.append((url, sanitizar(titulo), lambda nombre, carpeta=carpeta: f"{carpeta}/{nombre}"))
    nombres = _nombres_estables(candidatos, previos)
    return [
        {"titulo": titulo, "archivo": nombre, "url": url}
        for titulo, nombre, (url, _base, _armar) in zip(titulos, nombres, candidatos, strict=True)
    ]


TIPOS_TAREA = {"HOMEWORK": "Tarea", "EVALUATION": "Evaluación", "FORUM": "Foro"}


def extraer_tareas(items: list[dict], curso: dict) -> list[dict]:
    """Tareas y evaluaciones del curso con su estado de entrega y enlace directo.
    Los foros solo entran si son calificados (los de consultas no cuentan)."""
    tareas = []
    for item in items:
        tipo = (item.get("type") or "").upper()
        meta = item.get("metadata") or {}
        if tipo not in TIPOS_TAREA or (tipo == "FORUM" and not meta.get("isQualified")):
            continue
        semana = item.get("_week") or 0
        # el último tramo del enlace es el id de la actividad: en muchos cursos no coincide con el del
        # contenido y el portal responde "Tuvimos un problema al cargar la página"
        actividad = meta.get("activityId") or item.get("contentId")
        tareas.append(
            {
                "id": item.get("contentId") or "",
                "curso": curso["nombre"],
                "tipo": TIPOS_TAREA[tipo],
                "titulo": (item.get("title") or "").strip(),
                "estado": meta.get("status") or "",  # DELIVERED / NOT_DELIVERED / OUT_OF_DATE / SCHEDULED
                "calificada": bool(meta.get("isQualified")),
                "desde": item.get("visibleFrom") or "",
                "vence": item.get("visibleTo") or "",
                "url": (
                    f"{BASE_URL}/student/courses/{curso['courseId']}/section/{curso['sectionId']}"
                    f"/learnv2/week/{semana}/unit/{curso['sectionId']}/theme/{item.get('themeId')}"
                    f"/content/{item.get('contentId')}/{tipo.lower()}/{actividad}"
                ),
            }
        )
    return tareas


def clave_curso(curso: dict) -> str:
    """Identidad de un curso: el mismo nombre puede repetirse en otro periodo (curso llevado de nuevo)."""
    return f"{curso['courseId']}/{curso['sectionId']}"


def _armar_entrada(curso: dict, http: requests.Session, previo: dict | None = None) -> dict:
    """Una entrada por curso con TODO lo necesario para descargar sin volver a consultar la API.
    Un curso con datos raros queda con error=True en vez de tumbar todo el listado."""
    previo = previo or {}
    base = {
        "nombre": curso["nombre"],
        "periodo": resolver_ciclo(curso["periodo"]),
        "courseId": curso["courseId"],
        "sectionId": curso["sectionId"],
    }
    try:
        items = obtener_contenido(curso["courseId"], curso["sectionId"], http)
        zoom = obtener_zoom(curso["courseId"], curso["sectionId"], http)
        return {
            **base,
            "materiales": materiales_descargables(items or [], previo.get("materiales")),  # [{archivo, url}]
            "videos": grabaciones(zoom or [], previo.get("videos")),  # [{titulo, archivo, url}]
            "youtube": enlaces_youtube(items or []),
            "tareas": extraer_tareas(items or [], curso),
            "error": items is None or zoom is None,
        }
    except (AttributeError, TypeError, KeyError, ValueError):
        return {**base, "materiales": [], "videos": [], "youtube": [], "tareas": [], "error": True}


def listar_todo(
    sesion_dir: str,
    log=print,
    progreso=lambda actual, total: None,
    curso_listo=lambda curso: None,
    previos: list[dict] | None = None,
) -> list[dict]:
    """Recorre todos los cursos en paralelo (orden original). Si un curso falla en la API,
    se usa su versión de 'previos' (último listado) para no perder datos.
    Llama curso_listo(curso) apenas cada uno está listo, para pintarlo en vivo."""
    student_id, http = sesion_api(sesion_dir, log=log)

    log("INFO", "Consultando cursos...")
    cursos = obtener_cursos(student_id, http)
    if not cursos:  # el token guardado pudo ser revocado: un reintento con login nuevo
        invalidar_token(sesion_dir)
        student_id, http = sesion_api(sesion_dir, log=log)
        cursos = obtener_cursos(student_id, http)
    if not cursos:
        raise RuntimeError("La API no devolvió cursos — revisa tu conexión o vuelve a intentar")
    log("SUCCESS", f"{len(cursos)} cursos encontrados")

    por_clave = {clave_curso(c): c for c in previos or []}
    total = len(cursos)
    resultado = []
    por_hilo = sesiones_por_hilo(http.headers)
    with ThreadPoolExecutor(PARALELO_API) as pool:
        for i, entrada in enumerate(
            pool.map(lambda c: _armar_entrada(c, por_hilo(), por_clave.get(clave_curso(c))), cursos), start=1
        ):
            if entrada["error"]:
                previo = por_clave.get(clave_curso(entrada))
                log(
                    "WARN",
                    f"{entrada['nombre']}: la API falló" + (" — se muestra el último listado" if previo else ""),
                )
                # se conserva el error=True: la UI avisa y no da por actualizado ese curso
                entrada = {**previo, "error": True} if previo else entrada
            resultado.append(entrada)
            log(
                "INFO",
                f"{entrada['nombre']}: {len(entrada['materiales'])} materiales, "
                f"{len(entrada['videos'])} videos, {len(entrada['tareas'])} tareas",
            )
            progreso(i, total)
            curso_listo(entrada)

    fusionar_vistos(resultado, previos)
    return resultado


# ── caché del último listado + detección de tareas nuevas ──

DIAS_NUEVA = 3  # una tarea se marca "Nueva" los primeros 3 días desde que apareció


def fusionar_vistos(cursos: list[dict], previos: list[dict] | None):
    """Pone en cada tarea 'visto' = cuándo apareció por primera vez.
    Sin listado previo (primera vez) todas quedan como ya conocidas ('visto' vacío)."""
    if not previos:
        for c in cursos:
            for t in c["tareas"]:
                t.setdefault("visto", "")
        return
    vistos = {t["id"]: t.get("visto", "") for c in previos for t in c["tareas"] if t.get("id")}
    ahora = datetime.now().isoformat(timespec="minutes")
    for c in cursos:
        for t in c["tareas"]:
            # sin id no se puede saber si es nueva: se trata como conocida
            t["visto"] = vistos.get(t["id"], ahora) if t.get("id") else t.get("visto", "")


def es_nueva(tarea: dict) -> bool:
    visto = tarea.get("visto")
    if not visto:
        return False
    try:
        return datetime.now() - datetime.fromisoformat(visto) < timedelta(days=DIAS_NUEVA)
    except (TypeError, ValueError):  # caché editada o corrupta: no romper la pestaña Tareas
        return False


def fecha_portal(texto: str) -> datetime:
    """Fechas del portal: '2026-11-15 23:59:59', '…59.000' o ISO con 'T'/'Z'. Sin fecha → datetime.max.
    (Las fechas del portal son hora de Lima y se tratan como hora local.)"""
    try:
        return datetime.fromisoformat((texto or "").strip().replace("Z", "")[:19])
    except ValueError:
        return datetime.max


HORAS_URGENTE = 48


def es_urgente(tarea: dict, ahora: datetime) -> bool:
    """Pendiente que vence dentro de las próximas 48 h (si la fecha ya pasó, no cuenta)."""
    restan = fecha_portal(tarea["vence"]) - ahora
    return tarea["estado"] == "NOT_DELIVERED" and timedelta(0) <= restan < timedelta(hours=HORAS_URGENTE)


def contar_pendientes(tareas: list[dict], ahora: datetime) -> dict:
    """{'pendientes', 'urgentes', 'pasadas'}: 'pasadas' = siguen pendientes con la fecha ya vencida."""
    pendientes = [t for t in tareas if t["estado"] == "NOT_DELIVERED"]
    return {
        "pendientes": len(pendientes),
        "urgentes": sum(es_urgente(t, ahora) for t in pendientes),
        "pasadas": sum(fecha_portal(t["vence"]) < ahora for t in pendientes),
    }


VERSION_CACHE = 2  # subir si cambia la forma de las entradas: la caché vieja se ignora
# v2: 'archivo' pasó a ser ruta relativa al curso ('Semana 05/...') en materiales y videos


def guardar_cache(ruta: Path, cursos: list[dict]):
    ruta.parent.mkdir(exist_ok=True)
    datos = {
        "version": VERSION_CACHE,
        "fecha": datetime.now().isoformat(timespec="minutes"),
        "cursos": [{k: v for k, v in c.items() if k != "disco"} for c in cursos],
    }
    temporal = ruta.with_suffix(".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    temporal.replace(ruta)  # escritura atómica: un cierre a medias no corrompe la caché


def cargar_cache(ruta: Path) -> tuple[str, list[dict]] | None:
    """(fecha, cursos) del último listado, o None si no hay caché o es de otra versión."""
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        if datos.get("version") != VERSION_CACHE:
            return None
        return datos["fecha"], datos["cursos"]
    except (OSError, ValueError, KeyError):
        return None


def faltan(curso: dict) -> tuple[int | None, int | None]:
    """(materiales, clases) que faltan bajar del curso; (None, None) si aún no se revisó el disco.
    Las grabaciones que Zoom ya borró (.skip) no cuentan como faltantes."""
    d = curso.get("disco")
    if not d:
        return None, None
    return (len(curso["materiales"]) - d["materiales_ok"], len(curso["videos"]) - d["videos_ok"] - d["videos_no_disp"])


def estado_en_disco(base_dir: str, curso: dict) -> dict:
    """Compara archivo por archivo lo esperado del curso con lo que hay en disco.
    'videos_no_disp' = grabaciones marcadas .skip (Zoom ya las borró)."""
    carpeta = carpeta_curso(base_dir, curso)
    return {
        "materiales_ok": sum(descargado(ruta_archivo(carpeta, m["archivo"])) for m in curso["materiales"]),
        "videos_ok": sum(descargado(ruta_archivo(carpeta, f"{v['archivo']}.mp4")) for v in curso["videos"]),
        "videos_no_disp": sum(
            ruta_archivo(carpeta, f"{v['archivo']}.skip").exists()
            and not descargado(ruta_archivo(carpeta, f"{v['archivo']}.mp4"))
            for v in curso["videos"]
        ),
    }


def descargado(ruta: Path) -> bool:
    """Existe y no está vacío: un archivo de 0 bytes es una descarga cortada, se vuelve a bajar."""
    try:
        return ruta.stat().st_size > 0
    except OSError:
        return False


DETENIDA = "detenida por el usuario"  # resultado de una descarga cancelada con el botón Detener


def marcar_de_internet(ruta: Path, url: str):
    """Mark-of-the-Web (Windows): igual que un archivo bajado con el navegador, Office lo abre en
    vista protegida y SmartScreen avisa. Sin esto, las macros de un .docx/.xlsx no se bloquean."""
    if sys.platform != "win32":
        return
    origen = urlparse(url)._replace(query="", fragment="").geturl()  # sin firma ni tokens
    try:
        with open(f"{ruta}:Zone.Identifier", "w", encoding="utf-8", newline="") as f:  # \r\n tal cual
            f.write(f"[ZoneTransfer]\r\nZoneId=3\r\nHostUrl={origen}\r\n")
    except OSError:
        pass  # disco sin NTFS (USB FAT32): no hay dónde guardar la marca


# Windows corta las rutas en 260 caracteres; se deja margen para ".part" y ":Zone.Identifier"
_LARGO_SEGURO = 240


def ruta_archivo(carpeta: Path, relativa: str) -> Path:
    """<carpeta>/<relativa>. En Windows, si queda demasiado larga lleva el prefijo de rutas largas."""
    ruta = carpeta / relativa
    if sys.platform != "win32":
        return ruta
    absoluta = os.path.abspath(ruta)
    if len(absoluta) < _LARGO_SEGURO or absoluta.startswith("\\\\?\\"):
        return ruta
    if absoluta.startswith("\\\\"):  # carpeta de red
        return Path("\\\\?\\UNC\\" + absoluta[2:])
    return Path("\\\\?\\" + absoluta)


def carpeta_curso(base_dir: str, curso: dict) -> Path:
    """<base>/<periodo>/<curso>: aquí cuelgan 'Semana NN/', 'General/' y youtube.html.
    Falla si la ruta escapa de la carpeta base (periodo/nombre hostil o caché manipulada)."""
    base = Path(base_dir).expanduser()
    carpeta = base / sanitizar(curso["periodo"]) / sanitizar(curso["nombre"])
    if not carpeta.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"Ruta de curso fuera de la carpeta de descargas: {carpeta}")
    return carpeta
