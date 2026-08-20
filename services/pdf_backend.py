"""Verlässlicher Zugriff auf die fpdf2-API.

PyFPDF (Paket ``fpdf``) und fpdf2 (Paket ``fpdf2``) belegen denselben
Python-Importnamen. Diese Prüfung verhindert, dass eine unvollständige oder
kollidierende Installation erst tief in der Dokumenterzeugung kryptisch
scheitert.
"""
from __future__ import annotations

import inspect
from typing import Any


class PdfBackendError(RuntimeError):
    """Die installierte PDF-Bibliothek erfüllt die fpdf2-Anforderungen nicht."""


def load_fpdf2() -> tuple[type[Any], Any, Any]:
    """Liefert fpdf2-Klassen oder eine konkrete, handlungsfähige Fehlermeldung."""
    try:
        from fpdf import FPDF
        from fpdf.enums import XPos, YPos
    except (ImportError, ModuleNotFoundError) as exc:
        raise PdfBackendError(
            "PDF-Erzeugung benötigt fpdf2. Entfernen Sie das veraltete Paket "
            "'fpdf' (PyFPDF) und installieren Sie danach 'fpdf2'."
        ) from exc

    required_parameters = {
        "cell": {"new_x", "new_y"},
        "multi_cell": {"new_x", "new_y"},
    }
    for method_name, required in required_parameters.items():
        method = getattr(FPDF, method_name, None)
        if method is None or not required.issubset(inspect.signature(method).parameters):
            raise PdfBackendError(
                "Inkompatible PDF-Bibliothek erkannt. Entfernen Sie das veraltete "
                "Paket 'fpdf' (PyFPDF) und installieren Sie 'fpdf2' erneut."
            )
    return FPDF, XPos, YPos
