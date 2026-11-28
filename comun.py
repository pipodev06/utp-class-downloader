"""Utilidades que comparten los paneles."""

from datetime import datetime

from PySide6.QtWidgets import QComboBox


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


def fecha_corta(iso: str) -> str:
    """'2026-11-09T17:24' → '09/11 17:24'."""
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m %H:%M")
    except ValueError:
        return iso
