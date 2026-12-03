"""Tokens de color, temas (claro / oscuro / sistema) y hoja de estilos de la app.

Los colores se leen siempre como C.<token> en el momento de pintar: al cambiar de tema,
aplicar_tema() reemplaza los valores de C y basta con repintar."""

from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

TEMAS = {
    "oscuro": {
        "fondo": "#0e1013",
        "panel": "#15181d",
        "campo": "#1c2027",
        "hover": "#232730",
        "borde": "#262a31",
        "texto": "#e5e7eb",
        "secundario": "#9aa1ac",
        "acento": "#3b82f6",
        "acento_apagado": "#274268",
        "exito": "#22c55e",
        "aviso": "#f59e0b",
        "error": "#ef4444",
    },
    "claro": {
        "fondo": "#f4f5f7",
        "panel": "#ffffff",
        "campo": "#ffffff",
        "hover": "#eef1f5",
        "borde": "#d8dce2",
        "texto": "#1f2328",
        "secundario": "#5b6470",
        "acento": "#2563eb",
        "acento_apagado": "#a8bff0",
        "exito": "#15803d",
        "aviso": "#b45309",
        "error": "#dc2626",
    },
}
OPCIONES_TEMA = {"sistema": "Igual que Windows", "claro": "Claro", "oscuro": "Oscuro"}


class _Paleta:
    """Colores del tema activo (atributos = claves de TEMAS)."""

    def __init__(self):
        self.nombre = "oscuro"
        self.__dict__.update(TEMAS["oscuro"])

    def nivel(self, nivel: str) -> str:
        """Color de cada nivel en la ventana de logs."""
        return {"SUCCESS": self.exito, "OK": self.acento, "WARN": self.aviso}.get(nivel, self.secundario)


C = _Paleta()


def icono(nombre: str, color: str | None = None):
    """Ícono Phosphor en el color del texto del tema activo (u otro color)."""
    return qta.icon(nombre, color=color or C.texto, color_disabled=C.secundario)


def resolver_tema(preferencia: str) -> str:
    """'sistema' → 'claro' u 'oscuro' según Windows; lo demás tal cual."""
    if preferencia in TEMAS:
        return preferencia
    esquema = QGuiApplication.styleHints().colorScheme()
    return "claro" if esquema == Qt.ColorScheme.Light else "oscuro"


def aplicar_tema(app: QApplication, preferencia: str, carpeta_recursos: Path):
    """Activa el tema en toda la app: paleta Qt (diálogos nativos, barras de scroll) y hoja de estilos."""
    nombre = resolver_tema(preferencia)
    C.nombre = nombre
    C.__dict__.update(TEMAS[nombre])

    app.setStyle("Fusion")
    paleta = QPalette()
    for rol, valor in (
        (QPalette.ColorRole.Window, C.fondo),
        (QPalette.ColorRole.Base, C.campo),
        (QPalette.ColorRole.AlternateBase, C.panel),
        (QPalette.ColorRole.Button, C.campo),
        (QPalette.ColorRole.WindowText, C.texto),
        (QPalette.ColorRole.Text, C.texto),
        (QPalette.ColorRole.ButtonText, C.texto),
        (QPalette.ColorRole.ToolTipBase, C.campo),
        (QPalette.ColorRole.ToolTipText, C.texto),
        (QPalette.ColorRole.PlaceholderText, C.secundario),
        (QPalette.ColorRole.Highlight, C.acento),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
    ):
        paleta.setColor(rol, QColor(valor))
    paleta.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(C.secundario))
    paleta.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(C.secundario))
    app.setPalette(paleta)
    app.setStyleSheet(_hoja() + _flecha_combo(carpeta_recursos))


def _flecha_combo(carpeta: Path) -> str:
    """QSS solo acepta imágenes de archivo: se guarda el caret del tema una vez en 'carpeta'."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"caret-down-{C.nombre}.png"
    if not ruta.exists():
        qta.icon("ph.caret-down", color=C.secundario).pixmap(12, 12).save(str(ruta))
    return f"QComboBox::down-arrow {{ image: url({ruta.as_posix()}); width: 12px; height: 12px; margin-right: 8px; }}"


def _hoja() -> str:
    """Botones: 'primario' (azul sólido), 'secundario' (con borde), 'icono' (cuadrado sin fondo),
    'toggle' (con borde, azul al marcarse). Paneles: 'panel' (borde y radio 8)."""
    return f"""
QMainWindow, QDialog {{ background-color: {C.fondo}; }}
QLabel {{ color: {C.texto}; }}
QLabel[muted="true"] {{ color: {C.secundario}; font-size: 11px; }}
QLineEdit, QComboBox {{
    background-color: {C.campo};
    border: 1px solid {C.borde};
    border-radius: 6px;
    padding: 6px 10px;
    color: {C.texto};
}}
QLineEdit:focus, QComboBox:focus {{ border-color: {C.acento}; }}
QComboBox {{ min-width: 120px; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background-color: {C.campo};
    border: 1px solid {C.borde};
    color: {C.texto};
    selection-background-color: {C.acento};
    selection-color: #ffffff;
}}
QPushButton {{ border-radius: 6px; color: {C.texto}; }}
QPushButton#primario {{
    background-color: {C.acento};
    color: #ffffff;
    font-weight: bold;
    border: none;
    padding: 8px 20px;
}}
QPushButton#primario:disabled {{ background-color: {C.acento_apagado}; }}
QPushButton#secundario, QPushButton#toggle {{
    background-color: {C.campo};
    border: 1px solid {C.borde};
    padding: 6px 12px;
}}
QPushButton#icono {{ background-color: transparent; border: 1px solid {C.borde}; }}
QPushButton#secundario:hover, QPushButton#icono:hover, QPushButton#toggle:hover {{
    background-color: {C.hover};
    border-color: {C.acento};
}}
QPushButton#secundario:disabled {{ color: {C.secundario}; }}
QPushButton#toggle:checked {{ background-color: {C.acento}; color: #ffffff; border-color: {C.acento}; }}
QPushButton:focus {{ outline: none; }}
QFrame#panel {{
    background-color: {C.panel};
    border: 1px solid {C.borde};
    border-radius: 8px;
}}
QTextEdit#logs {{
    background-color: transparent;
    border: none;
    color: {C.texto};
    font-family: Consolas, monospace;
    font-size: 12px;
}}
QTreeWidget {{ background-color: transparent; border: none; color: {C.texto}; }}
QTreeWidget::item {{ padding: 4px; height: 36px; }}
QTreeWidget::item:selected {{ background-color: {C.hover}; color: {C.texto}; }}
QHeaderView::section {{
    background-color: {C.panel};
    color: {C.secundario};
    border: none;
    border-bottom: 1px solid {C.borde};
    padding: 4px;
    font-size: 13px;
}}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle {{ background: {C.borde}; border-radius: 5px; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: {C.secundario}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QCheckBox {{ color: {C.texto}; spacing: 6px; }}
QProgressBar {{
    background-color: {C.campo};
    border: 1px solid {C.borde};
    border-radius: 6px;
    color: {C.texto};
    text-align: center;
    font-size: 11px;
}}
QProgressBar::chunk {{ background-color: {C.acento}; border-radius: 5px; }}
QTabWidget::pane {{ border: none; top: -1px; }}
QTabBar::tab {{
    background: transparent;
    color: {C.secundario};
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 18px;
    font-size: 13px;
}}
QTabBar::tab:selected {{ color: {C.texto}; border-bottom: 2px solid {C.acento}; }}
QTabBar::tab:hover:!selected {{ color: {C.texto}; }}
QToolTip {{
    background-color: {C.campo};
    color: {C.texto};
    border: 1px solid {C.borde};
    padding: 4px 6px;
}}
"""
