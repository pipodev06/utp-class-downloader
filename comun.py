"""Utilidades y componentes que comparten la ventana y los paneles."""

from datetime import datetime

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QComboBox, QLabel, QPushButton, QWidget

from estilos import icono


def boton(texto: str = "", tipo: str = "secundario", icono_ph: str = "", tip: str = "", tam: int = 16) -> QPushButton:
    """Botón con el estilo de la hoja (tipo = primario | secundario | icono | toggle).
    El nombre del ícono queda en la propiedad 'icono' para volver a pintarlo al cambiar de tema."""
    btn = QPushButton(texto)
    btn.setObjectName(tipo)
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if icono_ph:
        btn.setProperty("icono", icono_ph)
        btn.setIcon(icono(icono_ph, "#ffffff" if tipo == "primario" else None))
        btn.setIconSize(QSize(tam, tam))
    if tipo == "icono":
        btn.setFixedSize(34, 34)
    if tip:
        btn.setToolTip(tip)
    return btn


def etiqueta_secundaria(texto: str = "") -> QLabel:
    """Texto en el tono secundario (11 px)."""
    label = QLabel(texto)
    label.setProperty("muted", "true")
    return label


def refrescar_iconos(raiz: QWidget):
    """Vuelve a pintar los íconos de los botones creados con boton() (tras cambiar el tema)."""
    for btn in raiz.findChildren(QPushButton):
        nombre = btn.property("icono")
        if nombre:
            btn.setIcon(icono(nombre, "#ffffff" if btn.objectName() == "primario" else None))


def ordenar_periodos(combo: QComboBox):
    """Deja 'Todos' primero y los periodos del más reciente al más antiguo ('Otros' al final)."""
    actual = combo.currentText()
    periodos = sorted(
        (combo.itemText(i) for i in range(1, combo.count())),
        key=lambda p: (p[:1].isdigit(), p),
        reverse=True,
    )
    combo.blockSignals(True)
    combo.clear()
    combo.addItems(["Todos", *periodos])
    combo.setCurrentText(actual)
    combo.blockSignals(False)


def reiniciar_combo(combo: QComboBox):
    """Deja el combo de periodo solo con 'Todos', sin disparar el repintado."""
    combo.blockSignals(True)
    combo.clear()
    combo.addItem("Todos")
    combo.blockSignals(False)


def fecha_corta(iso: str) -> str:
    """'2026-11-09T17:24' → '09/11 17:24'."""
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m %H:%M")
    except ValueError:
        return iso
