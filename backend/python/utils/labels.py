"""Etiquetas compartidas de los métodos de pago.

Las ventas mixtas y las transferencias múltiples guardan el desglose con claves
`transferencia`, `transferencia_1`, `transferencia_2`…, que deben leerse en español
en tickets, facturas y reportes.
"""

from __future__ import annotations

from typing import Any, Optional

PAYMENT_LABELS = {
    "efectivo": "Efectivo",
    "transferencia": "Transferencia",
    "tarjeta": "Tarjeta",
    "mixto": "Mixto",
}


def payment_label(value: Optional[Any]) -> str:
    text = str(value or "").strip().lower()
    if text.startswith("transferencia_"):
        suffix = text.split("_", 1)[1]
        if suffix.isdigit():
            return "Transferencia " + str(int(suffix))
    return PAYMENT_LABELS.get(text, text or "—")
