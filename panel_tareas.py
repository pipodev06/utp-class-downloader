"""Pestaña Tareas: filtros, resumen y tabla de tareas y evaluaciones."""

from datetime import datetime

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

import scrape
from comun import fecha_corta
from estilos import BLUE, GREEN, ORANGE, RED, TEXT_MAIN, TEXT_MUTED

ESTADOS_TAREA = {  # metadata.status del portal → (etiqueta, color)
    "NOT_DELIVERED": ("Pendiente", ORANGE),
    "DELIVERED": ("Entregada", GREEN),
    "OUT_OF_DATE": ("Vencida", RED),
    "SCHEDULED": ("Programada", TEXT_MUTED),
}
ORDEN_ESTADO = {"NOT_DELIVERED": 0, "SCHEDULED": 1, "OUT_OF_DATE": 2, "DELIVERED": 3}
FILTROS_TAREA = {  # texto del combo → estados que muestra (None = todos)
    "Pendientes": {"NOT_DELIVERED"},
    "Nuevas": "NUEVAS",  # aparecidas en los últimos días (scrape.es_nueva)
    "Próximas": {"NOT_DELIVERED", "SCHEDULED"},
    "Vencidas sin entregar": {"OUT_OF_DATE"},
    "Entregadas": {"DELIVERED"},
    "Todas": None,
}


def tiempo_restante(vence: datetime, ahora: datetime) -> str:
    if vence == datetime.max:
        return "sin fecha"
    dias = (vence.date() - ahora.date()).days
    if vence < ahora:
        return "vencida"
    if dias == 0:
        return "hoy"
    if dias == 1:
        return "mañana"
    return f"en {dias} días"


class PanelTareas(QFrame):
    pendientes = Signal(int)  # cuántas hay en el periodo elegido (para el título de la pestaña)

    def __init__(self, obtener_cursos):
        """obtener_cursos() devuelve el listado vigente (crece mientras se va consultando)."""
        super().__init__()
        self._obtener_cursos = obtener_cursos
        self.setObjectName("resultadosPanel")
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(14, 12, 14, 8)
        panel_layout.setSpacing(10)

        fila = QHBoxLayout()
        label_mostrar = QLabel("Mostrar")
        label_mostrar.setProperty("muted", "true")
        self.filtro_estado = QComboBox()
        self.filtro_estado.addItems(FILTROS_TAREA)
        self.filtro_estado.currentTextChanged.connect(lambda _: self.pintar())
        label_periodo = QLabel("Periodo")
        label_periodo.setProperty("muted", "true")
        self.filtro_periodo = QComboBox()
        self.filtro_periodo.addItem("Todos")
        self.filtro_periodo.currentTextChanged.connect(lambda _: self.pintar())
        fila.addWidget(label_mostrar)
        fila.addWidget(self.filtro_estado)
        fila.addSpacing(12)
        fila.addWidget(label_periodo)
        fila.addWidget(self.filtro_periodo)
        fila.addSpacing(12)
        self.label_resumen = QLabel("Corre Iniciar para ver tus tareas")
        self.label_resumen.setProperty("muted", "true")
        fila.addWidget(self.label_resumen)
        fila.addStretch()

        self.arbol = QTreeWidget()
        self.arbol.setHeaderLabels(["Estado", "Vence", "Curso", "Actividad", "Tipo", ""])
        self.arbol.setRootIsDecorated(False)
        self.arbol.setColumnWidth(0, 170)
        self.arbol.setColumnWidth(1, 170)
        self.arbol.setColumnWidth(2, 260)
        self.arbol.setColumnWidth(3, 520)
        self.arbol.setColumnWidth(4, 110)
        self.arbol.itemDoubleClicked.connect(self._abrir_item)

        panel_layout.addLayout(fila)
        panel_layout.addWidget(self.arbol)

    def pintar(self):
        self.arbol.clear()
        cursos = self._obtener_cursos()
        if not cursos:
            return
        periodo = self.filtro_periodo.currentText()
        filtro = FILTROS_TAREA[self.filtro_estado.currentText()]
        ahora = datetime.now()

        tareas = [t for c in cursos if periodo in ("Todos", c["periodo"]) for t in c["tareas"]]
        cuenta = scrape.contar_pendientes(tareas, ahora)
        nuevas = [t for t in tareas if scrape.es_nueva(t)]
        self.pendientes.emit(cuenta["pendientes"])

        partes = [f"{len(nuevas)} nuevas"] if nuevas else []
        partes.append(f"{cuenta['pendientes']} pendientes")
        if cuenta["urgentes"]:
            partes.append(f"{cuenta['urgentes']} vencen en menos de 48 h")
        if cuenta["pasadas"]:
            partes.append(f"{cuenta['pasadas']} pendientes con fecha pasada")
        vencidas = sum(t["estado"] == "OUT_OF_DATE" for t in tareas)
        if vencidas:
            partes.append(f"{vencidas} vencidas sin entregar")
        self.label_resumen.setText(" · ".join(partes))

        if filtro == "NUEVAS":
            visibles = nuevas
        else:
            visibles = [t for t in tareas if filtro is None or t["estado"] in filtro]
        visibles.sort(
            key=lambda t: (ORDEN_ESTADO.get(t["estado"], 9), not scrape.es_nueva(t), scrape.fecha_portal(t["vence"]))
        )
        for t in visibles:
            self._agregar_fila(t, ahora)
        if not visibles:
            vacio = QTreeWidgetItem(["", "", "", "Nada que mostrar con este filtro"])
            vacio.setForeground(3, QColor(TEXT_MUTED))
            self.arbol.addTopLevelItem(vacio)

    def _agregar_fila(self, t: dict, ahora: datetime):
        vence = scrape.fecha_portal(t["vence"])
        etiqueta, color = ESTADOS_TAREA.get(t["estado"], (t["estado"] or "—", TEXT_MUTED))
        # rojo = vencido o vence en menos de 48 h
        if t["estado"] == "NOT_DELIVERED" and (vence < ahora or scrape.es_urgente(t, ahora)):
            color = RED

        texto_vence = vence.strftime("%d/%m %H:%M") if t["vence"] else "—"
        if t["estado"] in ("NOT_DELIVERED", "SCHEDULED"):
            texto_vence += f"  ·  {tiempo_restante(vence, ahora)}"

        titulo = scrape.limpiar_titulo(t["titulo"])
        tipo = t["tipo"] + (" ★" if t["calificada"] else "")
        item = QTreeWidgetItem([f"●  {etiqueta}", texto_vence, t["curso"], titulo, tipo, ""])
        item.setForeground(0, QColor(color))
        item.setForeground(1, QColor(TEXT_MAIN if t["estado"] == "NOT_DELIVERED" else TEXT_MUTED))
        item.setForeground(2, QColor(TEXT_MUTED))
        item.setForeground(4, QColor(TEXT_MUTED))
        item.setToolTip(3, t["titulo"])
        item.setToolTip(4, "★ = calificada" if t["calificada"] else "")
        if scrape.es_nueva(t):  # nueva: título en azul con un rótulo, sin agregar columnas
            item.setText(3, f"Nueva  ·  {titulo}")
            item.setForeground(3, QColor(BLUE))
            item.setToolTip(3, f"Apareció el {fecha_corta(t['visto'])}\n{t['titulo']}")
        item.setData(0, Qt.ItemDataRole.UserRole, t["url"])
        self.arbol.addTopLevelItem(item)

        btn = QPushButton("Abrir")
        btn.setObjectName("accionFila")
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setIcon(qta.icon("ph.arrow-square-out", color=TEXT_MAIN))
        btn.setIconSize(QSize(14, 14))
        btn.setFixedWidth(90)
        btn.setToolTip("Abrir en el portal UTP")
        btn.clicked.connect(lambda _=False, url=t["url"]: QDesktopServices.openUrl(QUrl(url)))
        contenedor = QWidget()
        fila = QHBoxLayout(contenedor)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addWidget(btn)
        fila.addStretch()
        self.arbol.setItemWidget(item, 5, contenedor)

    def _abrir_item(self, item: QTreeWidgetItem, _columna: int):
        url = item.data(0, Qt.ItemDataRole.UserRole)
        if url:
            QDesktopServices.openUrl(QUrl(url))
