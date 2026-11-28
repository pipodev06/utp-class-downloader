"""Pestaña Cursos: filtro por periodo, estado, tabla de cursos y selección múltiple."""

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

import scrape
from estilos import GREEN, ORANGE, TEXT_MAIN, TEXT_MUTED


class PanelCursos(QFrame):
    pide_descarga = Signal(str, list)  # que ('materiales' | 'clases'), claves de curso
    seleccion_cambiada = Signal(bool)  # ¿hay algo marcado?
    repintado = Signal()  # se volvió a pintar la tabla (cambió el filtro o el modo)

    def __init__(self, obtener_cursos):
        """obtener_cursos() devuelve el listado vigente (crece mientras se va consultando)."""
        super().__init__()
        self._obtener_cursos = obtener_cursos
        self.ocupado = False
        self.sel_materiales: set = set()
        self.sel_videos: set = set()
        self._widgets_fila: list = []
        self._modo_seleccion = False

        self.setObjectName("resultadosPanel")
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(14, 12, 14, 8)
        panel_layout.setSpacing(10)

        fila = QHBoxLayout()
        label_periodo = QLabel("Periodo")
        label_periodo.setProperty("muted", "true")
        self.filtro_periodo = QComboBox()
        self.filtro_periodo.addItem("Todos")
        self.filtro_periodo.currentTextChanged.connect(lambda _: self.repintar())
        fila.addWidget(label_periodo)
        fila.addWidget(self.filtro_periodo)
        fila.addSpacing(12)
        self.label_estado = QLabel("")
        self.label_estado.setProperty("muted", "true")
        fila.addWidget(self.label_estado)
        fila.addStretch()
        self.progreso_bar = QProgressBar()
        self.progreso_bar.setFixedWidth(160)
        self.progreso_bar.setFixedHeight(18)
        self.progreso_bar.setVisible(False)
        fila.addWidget(self.progreso_bar)
        self.btn_seleccionar = QPushButton("Seleccionar")
        self.btn_seleccionar.setObjectName("seleccionar")
        self.btn_seleccionar.setCheckable(True)
        self.btn_seleccionar.setToolTip("Marcar materiales/clases de varios cursos y bajarlos juntos")
        self.btn_seleccionar.toggled.connect(self._toggle_modo_seleccion)
        fila.addWidget(self.btn_seleccionar)

        self.arbol = QTreeWidget()
        self.arbol.setHeaderLabels(["Curso", "Periodo", "Materiales", "Clases", "Descargar"])
        self.arbol.setRootIsDecorated(False)
        self.arbol.setColumnWidth(0, 420)
        self.arbol.setColumnWidth(1, 110)
        self.arbol.setColumnWidth(2, 130)
        self.arbol.setColumnWidth(3, 130)
        for col in (1, 2, 3, 4):
            self.arbol.headerItem().setTextAlignment(col, Qt.AlignmentFlag.AlignCenter)

        panel_layout.addLayout(fila)
        panel_layout.addWidget(self.arbol)

    def limpiar(self):
        """Deja la tabla, el filtro y la selección vacíos (antes de pintar un listado)."""
        self.arbol.clear()
        self._widgets_fila = []
        self.sel_materiales = set()
        self.sel_videos = set()
        self.btn_seleccionar.blockSignals(True)
        self.btn_seleccionar.setChecked(False)
        self.btn_seleccionar.blockSignals(False)
        self._modo_seleccion = False
        self.seleccion_cambiada.emit(False)
        self.filtro_periodo.blockSignals(True)
        self.filtro_periodo.clear()
        self.filtro_periodo.addItem("Todos")
        self.filtro_periodo.blockSignals(False)

    def visibles(self) -> list[dict]:
        periodo = self.filtro_periodo.currentText()
        return [c for c in self._obtener_cursos() if periodo in ("Todos", c["periodo"])]

    def agregar_si_visible(self, c: dict):
        if self.filtro_periodo.currentText() in ("Todos", c["periodo"]):
            self._agregar_fila(c)

    def repintar(self):
        self.arbol.clear()
        self._widgets_fila = []
        self._avisar_seleccion()
        for c in self.visibles():
            self._agregar_fila(c)
        self.repintado.emit()

    def set_ocupado(self, ocupado: bool):
        self.ocupado = ocupado
        for widget in self._widgets_fila:
            widget.setEnabled(not ocupado)

    def _toggle_modo_seleccion(self, activo: bool):
        self._modo_seleccion = activo
        self.repintar()

    def _agregar_fila(self, c: dict):
        nombre_curso = c["nombre"]
        item = QTreeWidgetItem([nombre_curso, c["periodo"], "", "", ""])
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignCenter)
        item.setForeground(1, QColor(TEXT_MUTED))
        self.arbol.addTopLevelItem(item)

        disco = c.get("disco")
        mat_total, vid_total = len(c["materiales"]), len(c["videos"])
        if disco:
            mat = (disco["materiales_ok"], mat_total, 0)
            vid = (disco["videos_ok"], vid_total, disco["videos_no_disp"])
        else:
            mat, vid = (None, mat_total, 0), (None, vid_total, 0)

        clave = scrape.clave_curso(c)
        self.arbol.setItemWidget(item, 2, self._crear_celda_conteo(clave, *mat, self.sel_materiales, "materiales"))
        self.arbol.setItemWidget(item, 3, self._crear_celda_conteo(clave, *vid, self.sel_videos, "clases"))
        self.arbol.setItemWidget(item, 4, self._crear_widget_acciones(c))

    def _crear_celda_conteo(
        self, clave: str, ok: int | None, total: int, no_disp: int, conjunto: set, que: str
    ) -> QWidget:
        """Celda 'descargados / total'. Verde = nada más por bajar; ámbar = faltan; gris = sin datos."""
        if total == 0:
            texto, color, tip = "—", TEXT_MUTED, f"Sin {que}"
        elif ok is None:
            texto, color, tip = str(total), TEXT_MAIN, f"{total} {que} en el portal"
        else:
            faltan = total - ok - no_disp
            texto = f"{ok} / {total}"
            color = GREEN if faltan == 0 else ORANGE
            tip = f"{ok} descargados" + (f", faltan {faltan}" if faltan else "")
            if no_disp:
                tip += f"\n{no_disp} ya no están disponibles en Zoom"

        contenedor = QWidget()
        fila = QHBoxLayout(contenedor)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if self._modo_seleccion and total:
            widget = QCheckBox(texto)
            widget.setChecked(clave in conjunto)
            widget.toggled.connect(lambda marcado, k=clave: self._marcar(conjunto, k, marcado))
            self._widgets_fila.append(widget)
        else:
            widget = QLabel(texto)
        widget.setStyleSheet(f"color: {color};")
        widget.setToolTip(tip)
        fila.addWidget(widget)
        return contenedor

    def _marcar(self, conjunto: set, clave: str, marcado: bool):
        if marcado:
            conjunto.add(clave)
        else:
            conjunto.discard(clave)
        self._avisar_seleccion()

    def _avisar_seleccion(self):
        self.seleccion_cambiada.emit(bool(self.sel_materiales) or bool(self.sel_videos))

    def _crear_widget_acciones(self, c: dict) -> QWidget:
        """Botones Materiales/Clases del curso. Completo → 'Materiales ✓' apagado; se vuelve a
        activar solo cuando el listado trae algo nuevo que no está en disco."""
        contenedor = QWidget()
        fila = QHBoxLayout(contenedor)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(6)
        fila.setAlignment(Qt.AlignmentFlag.AlignCenter)

        nombre_curso = c["nombre"]
        faltan_mat, faltan_vid = scrape.faltan(c)
        botones = [
            ("Materiales", "materiales", "ph.file-text", len(c["materiales"]), faltan_mat),
            ("Clases", "clases", "ph.video-camera", len(c["videos"]), faltan_vid),
        ]
        for texto, que, icono, total, faltan in botones:
            completo = bool(total) and faltan == 0
            btn = QPushButton(f"{texto}  ✓" if completo else texto)
            btn.setObjectName("accionFila")
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setIcon(qta.icon(icono, color=TEXT_MUTED if completo or not total else TEXT_MAIN))
            btn.setIconSize(QSize(14, 14))
            btn.setFixedWidth(120)
            btn.clicked.connect(lambda _=False, q=que: self.pide_descarga.emit(q, [scrape.clave_curso(c)]))
            if not total:
                btn.setEnabled(False)
                btn.setToolTip(f"Este curso no tiene {que}")
            elif completo:
                btn.setEnabled(False)
                btn.setToolTip("Todo descargado — se activa si aparece algo nuevo")
            else:
                self._widgets_fila.append(btn)
                btn.setEnabled(not self.ocupado)
                btn.setToolTip(
                    f"Bajar {faltan} {que} que faltan de {nombre_curso}"
                    if faltan
                    else f"Descargar {que} de {nombre_curso}"
                )
            fila.addWidget(btn)
        return contenedor
