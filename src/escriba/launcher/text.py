"""
Escriba — Lanzador: helpers de texto compartidos por los demás submódulos.
"""

from __future__ import annotations


def _truncate(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 1] + "…"
