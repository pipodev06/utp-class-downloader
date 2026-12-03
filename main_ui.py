import logging
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

if sys.platform == "win32" and sys.stdout is not None:  # en el .exe sin consola no hay stdout
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import actualizador
import descargar_materiales
import descargar_zoom
import scrape
from comun import boton, fecha_corta, ordenar_periodos, refrescar_iconos, reiniciar_combo
from configuracion import cargar_config, guardar_config
from dialogos import ConfiguracionDialog, DialogoCarga, LogsWindow
from estilos import aplicar_tema
from panel_cursos import PanelCursos
from panel_tareas import PanelTareas
from rutas import CACHE_PATH, DATOS, EMPAQUETADA, LOGS_DIR, SESION_DIR
from trabajos import ChromiumWorker, Trabajo
from version import VERSION

# log persistente en logs/app.log (rota a 1 MB, guarda 3 copias)
LOGS_DIR.mkdir(exist_ok=True)
_handler = RotatingFileHandler(LOGS_DIR / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger = logging.getLogger("utp")
logger.setLevel(logging.INFO)
logger.addHandler(_handler)
sys.excepthook = lambda tipo, valor, tb: logger.critical("Excepción no capturada", exc_info=(tipo, valor, tb))


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("UTP Class Downloader")
        self.resize(1500, 750)

        self.config = cargar_config()
        self.carga = DialogoCarga(self)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(20, 16, 20, 20)
        root.setSpacing(16)

        # ── cabecera: título · actualización · configuración ──
        header = QHBoxLayout()
        titulo = QLabel("UTP CLASS DOWNLOADER")
        titulo.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        header.addWidget(titulo)
        header.addStretch()
        self.btn_actualizar = boton("Actualizar", "primario", "ph.arrow-circle-up")
        self.btn_actualizar.clicked.connect(lambda: self._ofrecer_actualizacion(self._actualizacion))
        self.btn_actualizar.setVisible(False)
        header.addWidget(self.btn_actualizar)
        btn_buscar = boton(tipo="icono", icono_ph="ph.arrows-clockwise", tip="Buscar actualizaciones")
        btn_buscar.clicked.connect(lambda: self.buscar_actualizacion(manual=True))
        header.addWidget(btn_buscar)
        btn_gear = boton(tipo="icono", icono_ph="ph.gear", tip="Configuración", tam=18)
        btn_gear.clicked.connect(self.abrir_configuracion)
        header.addWidget(btn_gear)
        root.addLayout(header)

        # ── barra: Iniciar · descargas masivas · Detener · seleccionados · logs ──
        toolbar = QHBoxLayout()
        toolbar.setSpacing(12)
        self.btn_iniciar = boton("Iniciar", "primario", tip="Actualiza cursos, materiales y tareas")
        self.btn_iniciar.setMinimumWidth(120)
        self.btn_iniciar.clicked.connect(self.iniciar)
        toolbar.addWidget(self.btn_iniciar)
        toolbar.addStretch()

        self.btn_descargar_materiales = boton("Todos los materiales", icono_ph="ph.download-simple")
        self.btn_descargar_materiales.clicked.connect(lambda: self.descargar("materiales"))
        self.btn_descargar_zoom = boton("Todas las clases", icono_ph="ph.download-simple")
        self.btn_descargar_zoom.clicked.connect(lambda: self.descargar("clases"))
        self.btn_detener = boton(
            "Detener", icono_ph="ph.stop-circle", tip="Para la descarga; lo que falte queda pendiente para la próxima"
        )
        self.btn_detener.clicked.connect(self.detener)
        self.btn_descargar_seleccionados = boton("Descargar seleccionados", "primario", "ph.download-simple")
        self.btn_descargar_seleccionados.clicked.connect(self.descargar_seleccionados)
        for btn in (
            self.btn_descargar_materiales,
            self.btn_descargar_zoom,
            self.btn_detener,
            self.btn_descargar_seleccionados,
        ):
            btn.setVisible(False)
            toolbar.addWidget(btn)

        self.logs_window = LogsWindow(self)
        btn_terminal = boton(tipo="icono", icono_ph="ph.terminal", tip="Ver logs", tam=18)
        btn_terminal.clicked.connect(self._abrir_logs)
        toolbar.addWidget(btn_terminal)
        root.addLayout(toolbar)

        # ── pestañas: Cursos / Tareas ──
        self.tabs = QTabWidget()
        self.panel_cursos = PanelCursos(lambda: self._todos_cursos)
        self.panel_cursos.pide_descarga.connect(self.descargar)
        self.panel_cursos.seleccion_cambiada.connect(self.btn_descargar_seleccionados.setVisible)
        self.panel_cursos.repintado.connect(self._tras_repintar)
        self.panel_tareas = PanelTareas(lambda: self._todos_cursos)
        self.panel_tareas.pendientes.connect(self._titulo_tareas)
        self.tabs.addTab(self.panel_cursos, "Cursos")
        self.tabs.addTab(self.panel_tareas, "Tareas")
        root.addWidget(self.tabs, stretch=1)
        self.setCentralWidget(central)

        self.worker = None
        self._trabajo_actualizacion = None
        self._actualizacion = None  # info de la versión nueva, si la hay
        self._todos_cursos = []
        self._previos = []
        self._cola_seleccionados = []
        self._fecha_listado = ""  # ISO del último listado mostrado (caché o recién hecho)
        self._unidad_progreso = "cursos"

        self.aplicar_tema()
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _: self._tema_del_sistema_cambio())

        # lo último que se listó aparece al instante; el refresco llega en segundo plano
        cache = scrape.cargar_cache(CACHE_PATH)
        if cache:
            self._fecha_listado, cursos = cache
            self._mostrar_cursos(cursos)
        self._preparar_chromium()
        self.buscar_actualizacion(manual=False)

    # ───────────────────────── tema ─────────────────────────

    def aplicar_tema(self):
        aplicar_tema(QApplication.instance(), self.config["tema"], DATOS / "recursos")
        refrescar_iconos(self)
        refrescar_iconos(self.carga)
        if self._todos_cursos:  # colores de celdas y filas se fijan al pintar
            self.panel_cursos.repintar()
            self.panel_tareas.pintar()

    def _tema_del_sistema_cambio(self):
        if self.config["tema"] == "sistema":
            self.aplicar_tema()

    # ───────────────────────── actualizaciones ─────────────────────────

    def buscar_actualizacion(self, manual: bool):
        """Consulta GitHub en segundo plano. Al abrir la app es silenciosa (sin red no molesta)."""
        if self._trabajo_actualizacion is not None and self._trabajo_actualizacion.isRunning():
            return

        def consultar(_log, _prog, _curso, _cancelar):
            try:
                return {"info": actualizador.buscar_actualizacion()}
            except Exception as e:  # sin red, GitHub caído, límite de la API...
                logger.warning("No se pudo buscar actualizaciones: %s", e)
                return {"error": str(e)}

        self._trabajo_actualizacion = Trabajo(consultar)
        self._trabajo_actualizacion.terminado.connect(lambda r: self._actualizacion_consultada(r or {}, manual))
        self._trabajo_actualizacion.start()

    def _actualizacion_consultada(self, resultado: dict, manual: bool):
        info = resultado.get("info")
        if info:
            self._actualizacion = info
            self.btn_actualizar.setText(f"Actualizar a v{info['version']}")
            self.btn_actualizar.setVisible(True)
            self._log("OK", f"Hay una versión nueva: v{info['version']} (tienes v{VERSION})")
            if manual:
                self._ofrecer_actualizacion(info)
        elif manual and "error" in resultado:
            QMessageBox.warning(self, "Actualizaciones", "No se pudo consultar GitHub. Revisa tu conexión.")
        elif manual:
            QMessageBox.information(self, "Actualizaciones", f"Ya tienes la última versión (v{VERSION}).")

    def _ofrecer_actualizacion(self, info: dict | None):
        if not info:
            return
        if not EMPAQUETADA:  # corriendo desde el código: se actualiza con git, no con el instalador
            QDesktopServices.openUrl(QUrl(info["pagina"]))
            return
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self, "Actualizar", "Espera a que termine lo que está en curso.")
            return
        respuesta = QMessageBox.question(
            self,
            "Actualizar",
            f"Se instalará la versión {info['version']}.\nLa app se cerrará y volverá a abrirse sola.",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        self.carga.mostrar("Descargando actualización", f"Versión {info['version']}")
        self._lanzar(
            lambda _log, prog, _curso, cancelar: actualizador.descargar_instalador(info, prog, cancelar),
            self._instalador_listo,
            "MB",
        )

    def _instalador_listo(self, ruta):
        self._set_ocupado(False)
        self.carga.hide()
        if ruta is None:
            QMessageBox.warning(self, "Actualizar", "No se pudo descargar la actualización. Revisa los logs.")
            return
        logger.info("Instalando actualización desde %s", ruta)
        actualizador.ejecutar_instalador(ruta)
        QApplication.quit()

    # ───────────────────────── flujo general ─────────────────────────

    def _preparar_chromium(self):
        self.btn_iniciar.setEnabled(False)
        if not self._todos_cursos:
            self.panel_cursos.label_estado.setText("Preparando Chromium...")
        self.chromium_worker = ChromiumWorker()
        self.chromium_worker.log.connect(self._log)
        self.chromium_worker.terminado.connect(self._chromium_listo)
        self.chromium_worker.start()
        # si ya está instalado tarda ~1 s; la ventana de espera solo aparece si de verdad está descargando
        QTimer.singleShot(1500, self._avisar_descarga_chromium)

    def _avisar_descarga_chromium(self):
        if self.chromium_worker.isRunning():
            self.carga.mostrar(
                "Preparando el navegador interno", "Solo la primera vez: descarga unos 190 MB. No cierres la app."
            )

    def _chromium_listo(self, exito: bool):
        self.carga.hide()
        self.btn_iniciar.setEnabled(True)
        if not exito:
            self.panel_cursos.label_estado.setText("Chromium no disponible — revisa los logs")
        elif scrape.token_vigente(SESION_DIR):
            self.iniciar()  # refresco automático: con token vigente no abre ninguna ventana
        elif not self._todos_cursos:
            self.panel_cursos.label_estado.setText("")

    def closeEvent(self, evento):
        """Cerrar con un trabajo corriendo: se pide confirmación si es una descarga, se cancela y se
        espera al hilo (si no, Qt aborta y quedan Chromium/.part huérfanos)."""
        corriendo = self.worker is not None and self.worker.isRunning()
        if corriendo and self.btn_detener.isVisible():
            respuesta = QMessageBox.question(
                self,
                "Descarga en curso",
                "Hay una descarga en curso. ¿Detenerla y salir?\nLo que falte queda pendiente para la próxima vez.",
            )
            if respuesta != QMessageBox.StandardButton.Yes:
                evento.ignore()
                return
        if corriendo:
            self.worker.cancelar.set()
            self.panel_cursos.label_estado.setText("Cerrando...")
            if not self.worker.wait(20000):  # una grabación de Zoom a medio guardar puede tardar
                logger.warning("Se cerró la app sin que el trabajo en curso terminara")
        for hilo in (getattr(self, "chromium_worker", None), self._trabajo_actualizacion):
            if hilo is not None:
                hilo.wait(5000)
        evento.accept()

    def _abrir_logs(self):
        self.logs_window.show()
        self.logs_window.raise_()
        self.logs_window.activateWindow()

    def abrir_configuracion(self):
        dialogo = ConfiguracionDialog(self, valores=self.config)
        if dialogo.exec():
            self.config = dialogo.obtener_valores()
            guardar_config(self.config)
            self.aplicar_tema()
            self._log("OK", "Configuración guardada")
            if self._todos_cursos:
                self.detectar_descargas()

    def _set_ocupado(self, ocupado: bool):
        # los 3 flujos abren Playwright sobre el mismo sesion/ — no pueden correr a la vez
        self.panel_cursos.set_ocupado(ocupado)
        self.btn_iniciar.setEnabled(not ocupado)
        self.btn_descargar_seleccionados.setEnabled(not ocupado)
        if not ocupado:
            self.btn_detener.setVisible(False)
        self._actualizar_botones_masivos()

    def _actualizar_botones_masivos(self):
        """'Todos los materiales' / 'Todas las clases' actúan sobre el periodo filtrado:
        el texto lo dice, y se apagan si en ese periodo ya no falta nada."""
        periodo = self.panel_cursos.filtro_periodo.currentText()
        faltan = [scrape.faltan(c) for c in self.panel_cursos.visibles()]
        for btn, i, todo, de_periodo in (
            (self.btn_descargar_materiales, 0, "Todos los materiales", "Materiales de"),
            (self.btn_descargar_zoom, 1, "Todas las clases", "Clases de"),
        ):
            btn.setText(todo if periodo == "Todos" else f"{de_periodo} {periodo}")
            # sin detección de disco todavía (None) se asume que falta algo
            pendiente = any(f[i] is None or f[i] > 0 for f in faltan)
            btn.setEnabled(not self.panel_cursos.ocupado and pendiente)
            btn.setToolTip("" if pendiente else "Todo descargado en este periodo")

    def _reiniciar_vista(self):
        """Deja tablas, filtros y selección vacíos (antes de pintar un listado)."""
        self._todos_cursos = []
        self.panel_cursos.limpiar()
        self.panel_tareas.arbol.clear()
        reiniciar_combo(self.panel_tareas.filtro_periodo)

    def _mostrar_cursos(self, cursos: list[dict]):
        """Pinta un listado completo (de la caché o recién traído) y recalcula disco y tareas."""
        combo_tareas = self.panel_tareas.filtro_periodo
        periodo_tareas = combo_tareas.currentText()
        self._reiniciar_vista()
        for c in cursos:
            self._agregar_curso(c)
        for combo in (self.panel_cursos.filtro_periodo, combo_tareas):
            ordenar_periodos(combo)
        # en Tareas lo útil es el ciclo en curso: el periodo más reciente (o el que ya estaba)
        if combo_tareas.findText(periodo_tareas) > 0:
            combo_tareas.setCurrentText(periodo_tareas)
        elif combo_tareas.count() > 1:
            combo_tareas.setCurrentIndex(1)
        self.btn_descargar_materiales.setVisible(bool(self._todos_cursos))
        self.btn_descargar_zoom.setVisible(bool(self._todos_cursos))
        self.panel_tareas.pintar()
        self.detectar_descargas()

    def _lanzar(
        self, fn, al_terminar, unidad: str, con_credenciales: bool = False, en_vivo=None, cancelable: bool = False
    ):
        """Arranca un Trabajo en segundo plano con log y progreso conectados.
        cancelable=True muestra el botón Detener mientras corre (descargas; el listado tarda ~3 s).
        Si la ventana de espera está abierta, se cierra con el primer avance o al terminar."""
        # el Trabajo anterior emite 'terminado' justo antes de salir de run(): se espera a que el hilo
        # termine de verdad, si no Qt aborta con "QThread: Destroyed while thread is still running"
        if self.worker is not None:
            self.worker.wait()
        self._unidad_progreso = unidad
        self._set_ocupado(True)
        self.btn_detener.setVisible(cancelable)
        self.btn_detener.setEnabled(True)
        cred = (self.config["utp_user"], self.config["utp_pass"]) if con_credenciales else ()
        self.worker = Trabajo(fn, *cred)
        self.worker.log.connect(self._log)
        self.worker.progreso.connect(self._actualizar_progreso)
        if en_vivo:
            self.worker.curso.connect(en_vivo)
        self.worker.terminado.connect(lambda _r: self.carga.hide())
        self.worker.terminado.connect(al_terminar)
        self.worker.start()

    def iniciar(self):
        self.logs_window.texto.clear()
        previos = list(self._todos_cursos)  # para detectar tareas nuevas y cubrir fallos de la API
        self._previos = previos  # se restauran si el refresco falla
        self._reiniciar_vista()
        self.panel_tareas.label_resumen.setText("Actualizando...")
        self.panel_cursos.label_estado.setText("Actualizando...")
        if not scrape.token_vigente(SESION_DIR):
            self.carga.mostrar("Conectando con la UTP", "Iniciando sesión en el portal. Puede tardar unos segundos.")
        self._lanzar(
            lambda log, prog, curso, _cancelar: scrape.listar_todo(SESION_DIR, log, prog, curso, previos=previos),
            self._login_terminado,
            "cursos",
            con_credenciales=True,
            en_vivo=self._agregar_curso,
        )

    def _cursos_para(self, claves: list[str] | None) -> list[dict]:
        """Cursos por clave (scrape.clave_curso), o sin claves los del periodo filtrado.
        No por nombre: el mismo curso puede repetirse en otro periodo."""
        if claves is None:
            return self.panel_cursos.visibles()
        return [c for c in self._todos_cursos if scrape.clave_curso(c) in claves]

    def descargar(self, que: str, claves: list[str] | None = None, limpiar_log: bool = True):
        """que = 'materiales' | 'clases'. Sin claves: los cursos del periodo filtrado."""
        cursos = self._cursos_para(claves)
        base_dir, paralelo = self.config["base_dir"], self.config["zoom_workers"]
        if limpiar_log:
            self.logs_window.texto.clear()
        self.panel_cursos.label_estado.setText(f"Descargando {que} de {len(cursos)} curso(s)...")
        if que == "materiales":
            self._lanzar(
                lambda log, prog, _curso, cancelar: descargar_materiales.descargar_materiales(
                    base_dir, cursos, paralelo, log, prog, cancelar
                ),
                self._descarga_terminada,
                "archivos",
                cancelable=True,
            )
        else:
            self.carga.mostrar("Preparando las clases", "Comprobando la sesión de Zoom...")
            self._lanzar(
                lambda log, prog, _curso, cancelar: descargar_zoom.descargar_zoom(
                    SESION_DIR, base_dir, cursos, paralelo, log, prog, cancelar
                ),
                self._descarga_terminada,
                "clases",
                con_credenciales=True,
                cancelable=True,
            )

    def detener(self):
        """Pide a la descarga en curso que pare (termina lo que está a medio guardar y se detiene)."""
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancelar.set()
            self._cola_seleccionados = []
            self.btn_detener.setEnabled(False)
            self.panel_cursos.label_estado.setText("Deteniendo...")
            self._log("WARN", "Detención pedida por el usuario")

    # ───────────────────────── disco ─────────────────────────

    def detectar_descargas(self):
        base_dir = self.config["base_dir"]
        if not Path(base_dir).expanduser().is_dir():
            self.panel_cursos.label_estado.setText("No encuentro la carpeta de descargas — elígela en ⚙")
            self._log("WARN", f"Carpeta de descargas no existe: {base_dir}")
            return

        for c in self._todos_cursos:
            c["disco"] = scrape.estado_en_disco(base_dir, c)
        self.panel_cursos.repintar()
        self._actualizar_resumen_cursos()
        self._log("OK", "Detección de archivos en disco completa")

    def _actualizar_resumen_cursos(self):
        visibles = self.panel_cursos.visibles()
        faltan = [scrape.faltan(c) for c in visibles if "disco" in c]
        faltan_mat = sum(f[0] for f in faltan)
        faltan_vid = sum(f[1] for f in faltan)
        self._actualizar_botones_masivos()
        partes = [f"{len(visibles)} cursos"]
        if faltan_mat or faltan_vid:
            partes.append(f"faltan {faltan_mat} materiales y {faltan_vid} clases")
        elif any("disco" in c for c in visibles):
            partes.append("todo descargado")
        if self._fecha_listado:
            partes.append(f"actualizado {fecha_corta(self._fecha_listado)}")
        self.panel_cursos.label_estado.setText(" · ".join(partes))

    # ───────────────────────── selección y descargas ─────────────────────────

    def descargar_seleccionados(self):
        materiales_sel = list(self.panel_cursos.sel_materiales)
        videos_sel = list(self.panel_cursos.sel_videos)
        if not materiales_sel and not videos_sel:
            return

        self.logs_window.texto.clear()
        self._cola_seleccionados = []
        if materiales_sel:
            self._cola_seleccionados.append(("materiales", materiales_sel))
        if videos_sel:
            self._cola_seleccionados.append(("clases", videos_sel))
        self._procesar_siguiente_seleccionado()

    def _procesar_siguiente_seleccionado(self):
        if not self._cola_seleccionados:
            return
        que, claves = self._cola_seleccionados.pop(0)
        self.descargar(que, claves, limpiar_log=False)  # el log se limpió al armar la cola

    def _descarga_terminada(self, resumen: dict | None):
        if self._cola_seleccionados:
            self._procesar_siguiente_seleccionado()
            return
        resumen = resumen or {}
        self._set_ocupado(False)
        self.panel_cursos.progreso_bar.setVisible(False)
        self.detectar_descargas()
        if resumen.get("zoom_login"):
            self.panel_cursos.label_estado.setText(
                "Zoom pide iniciar sesión — las clases no se pudieron bajar (revisa los logs)"
            )
        elif resumen.get("detenido"):
            self.panel_cursos.label_estado.setText(
                f"Detenido · {resumen.get('ok', 0)} bajados · lo que faltó queda pendiente"
            )

    def _actualizar_progreso(self, actual: int, total: int):
        if self._unidad_progreso == "MB":  # descarga de la actualización: el avance va en la ventana de espera
            self.carga.detalle.setText(f"{actual / 1e6:.0f} de {total / 1e6:.0f} MB")
            return
        self.carga.hide()
        self.panel_cursos.progreso_bar.setVisible(True)
        self.panel_cursos.progreso_bar.setMaximum(total)
        self.panel_cursos.progreso_bar.setValue(actual)
        self.panel_cursos.label_estado.setText(f"Procesando {actual}/{total} {self._unidad_progreso}...")

    # ───────────────────────── listado ─────────────────────────

    def _agregar_curso(self, c: dict):
        self.carga.hide()
        if not (c["materiales"] or c["videos"] or c["tareas"]):
            return  # cursos vacíos (ej. "Inducción", periodo 9999) solo meten ruido
        self._todos_cursos.append(c)
        for combo in (self.panel_cursos.filtro_periodo, self.panel_tareas.filtro_periodo):
            if combo.findText(c["periodo"]) == -1:
                combo.addItem(c["periodo"])
        self.panel_cursos.agregar_si_visible(c)

    def _tras_repintar(self):
        listando = self.worker is not None and self.worker.isRunning()
        if self._todos_cursos and not listando:
            self._actualizar_resumen_cursos()

    def _titulo_tareas(self, pendientes: int):
        self.tabs.setTabText(1, f"Tareas ({pendientes})" if pendientes else "Tareas")

    def _login_terminado(self, cursos: list[dict] | None):
        self._set_ocupado(False)
        self.panel_cursos.progreso_bar.setVisible(False)
        if cursos is None:
            if self._previos:  # no perder lo que se veía: vuelve el último listado
                self._mostrar_cursos(self._previos)
                self.panel_cursos.label_estado.setText(
                    f"No se pudo actualizar — se muestra el listado de "
                    f"{fecha_corta(self._fecha_listado)} · revisa los logs"
                )
            else:
                self.panel_cursos.label_estado.setText("Falló — revisa los logs")
                self.panel_tareas.label_resumen.setText("Sin datos")
            return
        errores = sum(bool(c.get("error")) for c in cursos)
        if errores == len(cursos):  # p. ej. token rechazado en todos: no es un listado nuevo
            self._login_terminado(None)
            return
        scrape.guardar_cache(CACHE_PATH, cursos)
        self._fecha_listado = datetime.now().isoformat(timespec="minutes")
        # se repinta desde el resultado final: trae 'visto' (tareas nuevas) que se calcula al terminar
        self._mostrar_cursos(cursos)
        if errores:
            self.panel_cursos.label_estado.setText(
                f"{self.panel_cursos.label_estado.text()} · {errores} curso(s) sin actualizar (la API falló; se muestra lo anterior)"
            )
        nuevas = sum(scrape.es_nueva(t) for c in cursos for t in c["tareas"])
        if nuevas:
            self._log("SUCCESS", f"{nuevas} tarea(s) nueva(s) desde el último listado")

    def _log(self, nivel: str, mensaje: str):
        self.logs_window.agregar(nivel, mensaje)
        logger.log(logging.WARNING if nivel == "WARN" else logging.INFO, "%s | %s", nivel, mensaje)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("UTP Class Downloader")
    app.setApplicationVersion(VERSION)
    icono_app = Path(__file__).parent / "recursos" / "icono.ico"
    if icono_app.exists():
        app.setWindowIcon(QIcon(str(icono_app)))
    ventana = VentanaPrincipal()
    ventana.show()
    sys.exit(app.exec())
