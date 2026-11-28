"""Tokens de color y hoja de estilos de la app (tema oscuro único)."""

from pathlib import Path

import qtawesome as qta

# paleta (congelada en CLAUDE.md)
DARK_BG = "#0e1013"
PANEL_BG = "#15181d"
BORDER = "#262a31"
BLUE = "#3b82f6"
GREEN = "#22c55e"
ORANGE = "#f59e0b"
RED = "#ef4444"
TEXT_MUTED = "#9aa1ac"
TEXT_MAIN = "#e5e7eb"

COLOR_NIVEL = {"SUCCESS": GREEN, "OK": BLUE, "WARN": ORANGE, "INFO": TEXT_MUTED}  # ventana de logs


def estilo_flecha_combo(carpeta: Path) -> str:
    """QSS solo acepta imágenes de archivo: se guarda el ícono caret una vez en 'carpeta'.
    Requiere QApplication creada (por eso no va dentro de STYLE)."""
    ruta = carpeta / "caret-down.png"
    if not ruta.exists():
        qta.icon("ph.caret-down", color=TEXT_MUTED).pixmap(12, 12).save(str(ruta))
    return f"QComboBox::down-arrow {{ image: url({ruta.as_posix()}); width: 12px; height: 12px; margin-right: 8px; }}"


STYLE = f"""
QMainWindow, QDialog {{
    background-color: {DARK_BG};
}}
QLabel {{
    color: {TEXT_MAIN};
}}
QLabel[muted="true"] {{
    color: {TEXT_MUTED};
    font-size: 11px;
}}
QLineEdit {{
    background-color: #1c2027;
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    color: {TEXT_MAIN};
}}
QSpinBox {{
    background-color: #1c2027;
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    color: {TEXT_MAIN};
}}
QComboBox {{
    background-color: #1c2027;
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
    color: {TEXT_MAIN};
    min-width: 120px;
}}
QComboBox::drop-down {{
    border: none;
    width: 20px;
}}
QComboBox QAbstractItemView {{
    background-color: #1c2027;
    border: 1px solid {BORDER};
    color: {TEXT_MAIN};
    selection-background-color: {BLUE};
}}
QPushButton#spinBtn {{
    background-color: #1c2027;
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT_MAIN};
    padding: 4px;
}}
QPushButton#spinBtn:hover {{
    background-color: #232730;
}}
QPushButton#spinBtn:pressed {{
    background-color: {BLUE};
    color: white;
}}
QPushButton#accionFila {{
    background-color: #1c2027;
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT_MAIN};
    padding: 6px 12px;
}}
QPushButton#accionFila:hover {{
    background-color: #232730;
    border: 1px solid {BLUE};
}}
QPushButton#accionFila:disabled {{
    color: {TEXT_MUTED};
}}
QPushButton#accionFila:focus {{
    outline: none;
    border: 1px solid {BLUE};
}}
QPushButton#iniciar {{
    background-color: {BLUE};
    color: white;
    font-weight: bold;
    font-size: 14px;
    border-radius: 8px;
    padding: 6px 40px;
}}
QPushButton#iniciar:disabled {{
    background-color: #274268;
    color: #8ea3c2;
}}
QPushButton#guardar {{
    background-color: {BLUE};
    color: white;
    font-weight: bold;
    border-radius: 6px;
    padding: 10px;
}}
QPushButton#cambiarRuta {{
    background-color: transparent;
    color: {BLUE};
    border: 1px solid {BLUE};
    border-radius: 6px;
    padding: 6px 10px;
}}
QPushButton#gear {{
    background-color: transparent;
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT_MAIN};
    font-size: 16px;
}}
QFrame#logsPanel {{
    background-color: {PANEL_BG};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
QTextEdit#logs {{
    background-color: transparent;
    border: none;
    color: {TEXT_MAIN};
    font-family: Consolas, monospace;
    font-size: 12px;
}}
QFrame#resultadosPanel {{
    background-color: {PANEL_BG};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
QTreeWidget {{
    background-color: transparent;
    border: none;
    color: {TEXT_MAIN};
}}
QTreeWidget::item {{
    padding: 4px;
    height: 36px;
}}
QHeaderView::section {{
    background-color: {PANEL_BG};
    color: {TEXT_MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 4px;
    font-size: 13px;
}}
QPushButton#terminal {{
    background-color: transparent;
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT_MAIN};
    font-size: 16px;
}}
QPushButton#terminal:hover {{
    background-color: #1c2027;
}}
QPushButton#accion {{
    background-color: #1c2027;
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT_MAIN};
    padding: 8px 12px;
    text-align: center;
}}
QPushButton#accion:hover {{
    background-color: #232730;
    border-color: {BLUE};
}}
QPushButton#accion:disabled {{
    color: {TEXT_MUTED};
}}
QPushButton#seleccionados {{
    background-color: {GREEN};
    color: white;
    font-weight: bold;
    border-radius: 6px;
    padding: 8px 12px;
    text-align: center;
}}
QPushButton#seleccionados:hover {{
    background-color: #1ea854;
}}
QPushButton#seleccionados:disabled {{
    background-color: #1c3f2b;
    color: #7fa892;
}}
QCheckBox {{
    color: {TEXT_MAIN};
    spacing: 6px;
}}
QPushButton#seleccionar {{
    background-color: transparent;
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT_MAIN};
    padding: 6px 12px;
}}
QPushButton#seleccionar:hover {{
    border-color: {BLUE};
}}
QPushButton#seleccionar:checked {{
    background-color: {BLUE};
    color: white;
    border-color: {BLUE};
}}
QProgressBar {{
    background-color: #1c2027;
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT_MAIN};
    text-align: center;
    font-size: 11px;
}}
QProgressBar::chunk {{
    background-color: {BLUE};
    border-radius: 5px;
}}
QTabWidget::pane {{
    border: none;
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {TEXT_MUTED};
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 18px;
    font-size: 13px;
}}
QTabBar::tab:selected {{
    color: {TEXT_MAIN};
    border-bottom: 2px solid {BLUE};
}}
QTabBar::tab:hover:!selected {{
    color: {TEXT_MAIN};
}}
QToolTip {{
    background-color: #1c2027;
    color: {TEXT_MAIN};
    border: 1px solid {BORDER};
    padding: 4px 6px;
}}
"""
