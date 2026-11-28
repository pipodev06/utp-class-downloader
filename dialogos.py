"""Ventanas secundarias: logs y configuración."""

import html
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
)

from configuracion import resumir_carpeta
from estilos import BLUE, COLOR_NIVEL, ORANGE, TEXT_MAIN, TEXT_MUTED


class LogsWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Logs")
        self.resize(832, 546)

        layout = QVBoxLayout(self)
        panel = QFrame()
        panel.setObjectName("logsPanel")
        panel_layout = QVBoxLayout(panel)
        label = QLabel("Logs")
        label.setProperty("muted", "true")
        self.texto = QTextEdit()
        self.texto.setObjectName("logs")
        self.texto.setReadOnly(True)
        panel_layout.addWidget(label)
        panel_layout.addWidget(self.texto)
        layout.addWidget(panel)

    def agregar(self, nivel: str, color: str, mensaje: str):
        # el color lo decide el nivel (los flujos pasan hex/"gray" sueltos; aquí se unifica a la paleta)
        tono = COLOR_NIVEL.get(nivel, TEXT_MUTED)
        self.texto.append(
            f'<span style="color:{tono}">[{nivel}]</span> <span style="color:{TEXT_MAIN}">{html.escape(mensaje)}</span>'
        )


class ConfiguracionDialog(QDialog):
    def __init__(self, parent=None, valores: dict | None = None):
        super().__init__(parent)
        valores = valores or {}
        self.setWindowTitle("Configuración")
        self.setFixedWidth(540)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        fila_titulo_dialogo = QHBoxLayout()
        icono_titulo = QLabel()
        icono_titulo.setPixmap(qta.icon("ph.gear", color=TEXT_MAIN).pixmap(20, 20))
        titulo = QLabel("Configuración")
        titulo.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        fila_titulo_dialogo.addWidget(icono_titulo)
        fila_titulo_dialogo.addWidget(titulo)
        fila_titulo_dialogo.addStretch()
        layout.addLayout(fila_titulo_dialogo)

        form = QFormLayout()
        form.setSpacing(10)

        ALTO_CAMPO = 34

        self.utp_user = QLineEdit(valores.get("utp_user", ""))
        self.utp_user.setPlaceholderText("tu_usuario_aqui")
        self.utp_user.setFixedHeight(ALTO_CAMPO)

        fila_pass = QHBoxLayout()
        fila_pass.setSpacing(6)
        self.utp_pass = QLineEdit(valores.get("utp_pass", ""))
        self.utp_pass.setPlaceholderText("tu_contraseña_aqui")
        self.utp_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.utp_pass.setFixedHeight(ALTO_CAMPO)
        self.btn_ojo = QPushButton()
        self.btn_ojo.setObjectName("spinBtn")
        self.btn_ojo.setFixedSize(32, ALTO_CAMPO)
        self.btn_ojo.setIcon(qta.icon("ph.eye", color=TEXT_MAIN))
        self.btn_ojo.setIconSize(QSize(16, 16))
        self.btn_ojo.setCheckable(True)
        self.btn_ojo.toggled.connect(self._toggle_pass)
        fila_pass.addWidget(self.utp_pass, stretch=1)
        fila_pass.addWidget(self.btn_ojo)

        fila_ruta = QHBoxLayout()
        self.base_dir = QLineEdit(valores.get("base_dir", str(Path.home() / "Documents" / "utp-class-downloader")))
        self.base_dir.setReadOnly(True)
        self.base_dir.setFixedHeight(ALTO_CAMPO)
        btn_ruta = QPushButton()
        btn_ruta.setObjectName("cambiarRuta")
        btn_ruta.setFixedSize(32, ALTO_CAMPO)
        btn_ruta.setIcon(qta.icon("ph.folder-open", color=BLUE))
        btn_ruta.setIconSize(QSize(16, 16))
        btn_ruta.clicked.connect(self.elegir_ruta)
        fila_ruta.addWidget(self.base_dir, stretch=1)
        fila_ruta.addWidget(btn_ruta)

        fila_zoom = QHBoxLayout()
        fila_zoom.setSpacing(6)
        self.zoom_workers = QSpinBox()
        self.zoom_workers.setRange(1, 8)
        self.zoom_workers.setValue(valores.get("zoom_workers", 4))
        self.zoom_workers.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.zoom_workers.setFixedHeight(ALTO_CAMPO)
        btn_zoom_arriba = QPushButton()
        btn_zoom_arriba.setObjectName("spinBtn")
        btn_zoom_arriba.setFixedSize(28, ALTO_CAMPO)
        btn_zoom_arriba.setIcon(qta.icon("ph.caret-up", color=TEXT_MAIN))
        btn_zoom_arriba.setIconSize(QSize(14, 14))
        btn_zoom_arriba.clicked.connect(self.zoom_workers.stepUp)
        btn_zoom_abajo = QPushButton()
        btn_zoom_abajo.setObjectName("spinBtn")
        btn_zoom_abajo.setFixedSize(28, ALTO_CAMPO)
        btn_zoom_abajo.setIcon(qta.icon("ph.caret-down", color=TEXT_MAIN))
        btn_zoom_abajo.setIconSize(QSize(14, 14))
        btn_zoom_abajo.clicked.connect(self.zoom_workers.stepDown)
        fila_zoom.addWidget(self.zoom_workers, stretch=1)
        fila_zoom.addWidget(btn_zoom_arriba)
        fila_zoom.addWidget(btn_zoom_abajo)

        form.addRow("UTP USER", self.utp_user)
        form.addRow("UTP PASS", fila_pass)
        form.addRow("BASE DIR", fila_ruta)
        self.resumen_carpeta = QLabel()
        self.resumen_carpeta.setProperty("muted", "true")
        form.addRow("", self.resumen_carpeta)
        self._actualizar_resumen_carpeta()
        hint = QLabel("1-8 a la vez, para materiales y clases (default 4)")
        hint.setProperty("muted", "true")
        form.addRow("EN PARALELO", fila_zoom)
        form.addRow("", hint)

        layout.addLayout(form)

        btn_guardar = QPushButton("Guardar Configuración")
        btn_guardar.setObjectName("guardar")
        btn_guardar.clicked.connect(self.guardar)
        layout.addWidget(btn_guardar)

    def _toggle_pass(self, visible: bool):
        self.utp_pass.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        icono = "ph.eye-slash" if visible else "ph.eye"
        self.btn_ojo.setIcon(qta.icon(icono, color=TEXT_MAIN))

    def elegir_ruta(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Elegir carpeta", self.base_dir.text())
        if carpeta:
            self.base_dir.setText(carpeta)
            self._actualizar_resumen_carpeta()

    def _actualizar_resumen_carpeta(self):
        """Muestra qué hay en la carpeta elegida, para notar al tiro si es la equivocada."""
        resumen = resumir_carpeta(self.base_dir.text())
        if resumen is None:
            texto, color = "La carpeta no existe", ORANGE
        elif not resumen["periodos"]:
            texto, color = "Sin descargas aquí (no hay carpetas de periodo como 2026-II)", ORANGE
        else:
            texto = (
                f"{resumen['archivos']} archivos · {resumen['videos']} videos · "
                f"periodos {', '.join(resumen['periodos'])}"
            )
            color = TEXT_MUTED
        self.resumen_carpeta.setText(texto)
        self.resumen_carpeta.setStyleSheet(f"color: {color};")

    def obtener_valores(self) -> dict:
        return {
            "utp_user": self.utp_user.text(),
            "utp_pass": self.utp_pass.text(),
            "base_dir": self.base_dir.text(),
            "zoom_workers": self.zoom_workers.value(),
        }

    def guardar(self):
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setWindowTitle("Configuración")
        msg.setText("Guardado")
        espaciador = QSpacerItem(280, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
        msg_layout = msg.layout()
        msg_layout.addItem(espaciador, msg_layout.rowCount(), 0, 1, msg_layout.columnCount())

        etiqueta = msg.findChild(QLabel, "qt_msgbox_label")
        if etiqueta:
            etiqueta.setAlignment(Qt.AlignmentFlag.AlignCenter)

        msg.adjustSize()
        rect_msg = msg.frameGeometry()
        rect_msg.moveCenter(self.frameGeometry().center())
        msg.move(rect_msg.topLeft())

        msg.exec()
        self.accept()
