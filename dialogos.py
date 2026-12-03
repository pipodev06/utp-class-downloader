"""Ventanas secundarias: logs, configuración y la ventana de espera."""

import html
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from comun import boton, etiqueta_secundaria
from configuracion import resumir_carpeta
from estilos import OPCIONES_TEMA, C
from version import VERSION


class LogsWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Logs")
        self.resize(832, 546)

        layout = QVBoxLayout(self)
        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        self.texto = QTextEdit()
        self.texto.setObjectName("logs")
        self.texto.setReadOnly(True)
        panel_layout.addWidget(etiqueta_secundaria("Logs"))
        panel_layout.addWidget(self.texto)
        layout.addWidget(panel)

    def agregar(self, nivel: str, mensaje: str):
        self.texto.append(
            f'<span style="color:{C.nivel(nivel)}">[{nivel}]</span> '
            f'<span style="color:{C.texto}">{html.escape(mensaje)}</span>'
        )


class ConfiguracionDialog(QDialog):
    def __init__(self, parent=None, valores: dict | None = None):
        super().__init__(parent)
        valores = valores or {}
        self.setWindowTitle("Configuración")
        self.setFixedWidth(540)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        titulo = QLabel("Configuración")
        titulo.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        layout.addWidget(titulo)

        form = QFormLayout()
        form.setSpacing(10)

        self.utp_user = QLineEdit(valores.get("utp_user", ""))
        self.utp_user.setPlaceholderText("Código de alumno")

        fila_pass = QHBoxLayout()
        fila_pass.setSpacing(6)
        self.utp_pass = QLineEdit(valores.get("utp_pass", ""))
        self.utp_pass.setPlaceholderText("Contraseña (no se guarda)")
        self.utp_pass.setEchoMode(QLineEdit.EchoMode.Password)
        btn_ojo = boton(tipo="icono", icono_ph="ph.eye", tip="Mostrar u ocultar")
        btn_ojo.setCheckable(True)
        btn_ojo.toggled.connect(
            lambda visible: self.utp_pass.setEchoMode(
                QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
            )
        )
        fila_pass.addWidget(self.utp_pass, stretch=1)
        fila_pass.addWidget(btn_ojo)

        fila_ruta = QHBoxLayout()
        fila_ruta.setSpacing(6)
        self.base_dir = QLineEdit(valores.get("base_dir", str(Path.home() / "Documents" / "utp-class-downloader")))
        self.base_dir.setReadOnly(True)
        btn_ruta = boton(tipo="icono", icono_ph="ph.folder-open", tip="Elegir carpeta")
        btn_ruta.clicked.connect(self.elegir_ruta)
        fila_ruta.addWidget(self.base_dir, stretch=1)
        fila_ruta.addWidget(btn_ruta)

        self.zoom_workers = QComboBox()
        self.zoom_workers.addItems([str(n) for n in range(1, 9)])
        self.zoom_workers.setCurrentText(str(valores.get("zoom_workers", 4)))

        self.tema = QComboBox()
        for clave, texto in OPCIONES_TEMA.items():
            self.tema.addItem(texto, clave)
        self.tema.setCurrentIndex(max(0, self.tema.findData(valores.get("tema", "sistema"))))

        self.resumen_carpeta = etiqueta_secundaria()
        form.addRow("Usuario", self.utp_user)
        form.addRow("Contraseña", fila_pass)
        form.addRow("Carpeta", fila_ruta)
        form.addRow("", self.resumen_carpeta)
        form.addRow("En paralelo", self.zoom_workers)
        form.addRow("", etiqueta_secundaria("1 a 8 descargas a la vez (recomendado 4)"))
        form.addRow("Tema", self.tema)
        layout.addLayout(form)
        self._actualizar_resumen_carpeta()

        pie = QHBoxLayout()
        pie.addWidget(etiqueta_secundaria(f"Versión {VERSION}"))
        pie.addStretch()
        btn_guardar = boton("Guardar", "primario")
        btn_guardar.clicked.connect(self.accept)
        pie.addWidget(btn_guardar)
        layout.addLayout(pie)

    def elegir_ruta(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Elegir carpeta", self.base_dir.text())
        if carpeta:
            self.base_dir.setText(carpeta)
            self._actualizar_resumen_carpeta()

    def _actualizar_resumen_carpeta(self):
        """Muestra qué hay en la carpeta elegida, para notar al tiro si es la equivocada."""
        resumen = resumir_carpeta(self.base_dir.text())
        if resumen is None:
            texto, color = "La carpeta no existe", C.aviso
        elif not resumen["periodos"]:
            texto, color = "Sin descargas aquí (no hay carpetas de periodo como 2026-II)", C.aviso
        else:
            texto = (
                f"{resumen['archivos']} archivos · {resumen['videos']} videos · "
                f"periodos {', '.join(resumen['periodos'])}"
            )
            color = C.secundario
        self.resumen_carpeta.setText(texto)
        self.resumen_carpeta.setStyleSheet(f"color: {color};")

    def obtener_valores(self) -> dict:
        return {
            "utp_user": self.utp_user.text(),
            "utp_pass": self.utp_pass.text(),
            "base_dir": self.base_dir.text(),
            "zoom_workers": int(self.zoom_workers.currentText()),
            "tema": self.tema.currentData(),
        }


class DialogoCarga(QDialog):
    """Tarjeta de espera centrada sobre la ventana (sin marco) mientras dura un paso largo."""

    def __init__(self, parent: QWidget):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedWidth(380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        tarjeta = QFrame()
        tarjeta.setObjectName("panel")
        interior = QVBoxLayout(tarjeta)
        interior.setContentsMargins(24, 22, 24, 22)
        interior.setSpacing(12)
        self.titulo = QLabel()
        self.titulo.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self.titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detalle = etiqueta_secundaria()
        self.detalle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detalle.setWordWrap(True)
        barra = QProgressBar()
        barra.setRange(0, 0)  # indeterminada
        barra.setFixedHeight(8)
        barra.setTextVisible(False)
        interior.addWidget(self.titulo)
        interior.addWidget(self.detalle)
        interior.addWidget(barra)
        layout.addWidget(tarjeta)

    def mostrar(self, titulo: str, detalle: str = ""):
        self.titulo.setText(titulo)
        self.detalle.setText(detalle)
        self.adjustSize()
        padre = self.parentWidget()
        if padre is not None:
            geo = self.frameGeometry()
            geo.moveCenter(padre.frameGeometry().center())
            self.move(geo.topLeft())
        self.show()

    def reject(self):
        """Esc no la cierra: se cierra sola cuando termina el paso."""
