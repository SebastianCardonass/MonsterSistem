"""Factura o comprobante de venta en PDF (A4) a partir del comprobante de una venta."""

from __future__ import annotations

import re
from io import BytesIO
from typing import Any, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from services.device_identity import serial_label
from utils.labels import payment_label

INK = colors.HexColor("#16171b")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#d7dae0")
SOFT = colors.HexColor("#f3f4f6")
BAND = colors.HexColor("#1b1c20")
RED = colors.HexColor("#e11d2e")
WHITE = colors.white

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN_X = 16 * mm
MARGIN_TOP = 14 * mm
MARGIN_BOTTOM = 20 * mm
CONTENT_WIDTH = PAGE_WIDTH - MARGIN_X * 2


def _money(value: Any) -> str:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        number = 0.0
    return "$ " + f"{number:,.0f}".replace(",", ".")


def _payment_label(value: Optional[str]) -> str:
    return payment_label(value)


def _text(value: Any) -> str:
    return escape(str(value if value is not None else ""))


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "brand": ParagraphStyle(
            "brand", fontName="Helvetica-Bold", fontSize=21, leading=23, textColor=INK
        ),
        "brand-sub": ParagraphStyle(
            "brand-sub", fontName="Helvetica-Bold", fontSize=7.5, leading=9,
            textColor=MUTED,
        ),
        "store": ParagraphStyle(
            "store", fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=INK
        ),
        "small": ParagraphStyle(
            "small", fontName="Helvetica", fontSize=8.4, leading=11, textColor=INK
        ),
        "small-muted": ParagraphStyle(
            "small-muted", fontName="Helvetica", fontSize=8.2, leading=10.8,
            textColor=MUTED,
        ),
        "doc-title": ParagraphStyle(
            "doc-title", fontName="Helvetica-Bold", fontSize=21, leading=24,
            textColor=INK, alignment=TA_RIGHT,
        ),
        "doc-sub": ParagraphStyle(
            "doc-sub", fontName="Helvetica-Bold", fontSize=7.2, leading=9,
            textColor=MUTED, alignment=TA_RIGHT,
        ),
        "meta-label": ParagraphStyle(
            "meta-label", fontName="Helvetica-Bold", fontSize=7, leading=9,
            textColor=MUTED, alignment=TA_RIGHT,
        ),
        "meta-value": ParagraphStyle(
            "meta-value", fontName="Helvetica-Bold", fontSize=8.4, leading=10.5,
            textColor=INK, alignment=TA_RIGHT,
        ),
        "band": ParagraphStyle(
            "band", fontName="Helvetica-Bold", fontSize=8.2, leading=10,
            textColor=WHITE,
        ),
        "band-dark": ParagraphStyle(
            "band-dark", fontName="Helvetica-Bold", fontSize=8.4, leading=10.5,
            textColor=WHITE,
        ),
        "th": ParagraphStyle(
            "th", fontName="Helvetica-Bold", fontSize=7.6, leading=9.5,
            textColor=WHITE, alignment=TA_LEFT,
        ),
        "th-right": ParagraphStyle(
            "th-right", fontName="Helvetica-Bold", fontSize=7.6, leading=9.5,
            textColor=WHITE, alignment=TA_RIGHT,
        ),
        "item": ParagraphStyle(
            "item", fontName="Helvetica", fontSize=8.6, leading=11, textColor=INK
        ),
        "serial": ParagraphStyle(
            "serial", fontName="Helvetica", fontSize=7.2, leading=9,
            textColor=MUTED,
        ),
        "cell-right": ParagraphStyle(
            "cell-right", fontName="Helvetica", fontSize=8.6, leading=11,
            textColor=INK, alignment=TA_RIGHT,
        ),
        "total-label": ParagraphStyle(
            "total-label", fontName="Helvetica", fontSize=8.6, leading=11,
            textColor=MUTED,
        ),
        "total-value": ParagraphStyle(
            "total-value", fontName="Helvetica-Bold", fontSize=8.8, leading=11,
            textColor=INK, alignment=TA_RIGHT,
        ),
        "grand-label": ParagraphStyle(
            "grand-label", fontName="Helvetica-Bold", fontSize=11.5, leading=14,
            textColor=INK,
        ),
        "grand-value": ParagraphStyle(
            "grand-value", fontName="Helvetica-Bold", fontSize=12.5, leading=15,
            textColor=RED, alignment=TA_RIGHT,
        ),
        "note": ParagraphStyle(
            "note", fontName="Helvetica", fontSize=8.2, leading=11, textColor=INK
        ),
        "footer-title": ParagraphStyle(
            "footer-title", fontName="Helvetica-Bold", fontSize=9.5, leading=12,
            textColor=INK, alignment=1,
        ),
        "footer": ParagraphStyle(
            "footer", fontName="Helvetica", fontSize=7.8, leading=10,
            textColor=MUTED, alignment=1,
        ),
    }


def _meta_block(sale: dict, customer_number: str, styles: dict) -> Table:
    rows = [
        ("FECHA", sale.get("created_local_label") or "—"),
        ("N° DE DOCUMENTO", sale.get("receipt_number") or "—"),
    ]
    if sale.get("talonario_number"):
        rows.append(("N° DE TALONARIO", sale["talonario_number"]))
    rows += [
        ("N° DE CLIENTE", customer_number),
        ("VENDEDOR", sale.get("user_name") or "—"),
    ]
    data = [
        [
            Paragraph(_text(label), styles["meta-label"]),
            Paragraph(_text(value), styles["meta-value"]),
        ]
        for label, value in rows
    ]
    table = Table(data, colWidths=[24 * mm, 36 * mm], hAlign="RIGHT")
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                ("BACKGROUND", (1, 0), (1, -1), SOFT),
                ("BOX", (1, 0), (1, -1), 0.5, LINE),
                ("INNERGRID", (1, 0), (1, -1), 0.5, LINE),
                ("TOPPADDING", (0, 0), (-1, -1), 2.2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
                ("LEFTPADDING", (1, 0), (1, -1), 4),
                ("RIGHTPADDING", (1, 0), (1, -1), 4),
                ("LEFTPADDING", (0, 0), (0, -1), 0),
                ("RIGHTPADDING", (0, 0), (0, -1), 4),
            ]
        )
    )
    return table


def _header(sale: dict, store: dict, payload: dict, styles: dict) -> Table:
    person = sale.get("person")
    customer_number = "—"
    if person:
        customer_number = person.get("document_number") or str(person.get("id") or "—")

    company_lines = [
        Paragraph(
            '<font size="21"><b>MONSTER</b></font> '
            '<font size="8.5" color="#6b7280">POS</font>',
            styles["brand"],
        ),
        Paragraph("PUNTO DE VENTA", styles["brand-sub"]),
        Spacer(1, 4),
        Paragraph(_text(store.get("name") or "MONSTER"), styles["store"]),
    ]
    for value in (store.get("address"),):
        if value:
            company_lines.append(Paragraph(_text(value), styles["small-muted"]))
    contact = []
    if store.get("phone"):
        contact.append("Tel. " + str(store["phone"]))
    if store.get("email"):
        contact.append(str(store["email"]))
    if contact:
        company_lines.append(Paragraph(_text(" · ".join(contact)), styles["small-muted"]))
    if payload.get("tax_id"):
        company_lines.append(
            Paragraph("NIT: " + _text(payload["tax_id"]), styles["small-muted"])
        )
    company_lines.append(
        Paragraph(_text(payload.get("tax_regime_label") or ""), styles["small-muted"])
    )

    title = payload.get("document_title") or "Recibo de garantía"
    right = [
        Paragraph(title.split(" ")[0].upper(), styles["doc-title"]),
        Paragraph(_text(title.partition(" ")[2].upper()), styles["doc-sub"]),
        Spacer(1, 5),
        _meta_block(sale, customer_number, styles),
    ]

    table = Table(
        [[company_lines, right]],
        colWidths=[CONTENT_WIDTH - 60 * mm, 60 * mm],
    )
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return table


def _customer_block(sale: dict, styles: dict) -> list:
    person = sale.get("person")
    band = Table(
        [[Paragraph("CLIENTE", styles["band-dark"])]],
        colWidths=[CONTENT_WIDTH],
    )
    band.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BAND),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )

    if person:
        name = person.get("full_name") or "—"
        lines = []
        document = " ".join(
            part for part in (person.get("document_type"), person.get("document_number")) if part
        )
        if document:
            lines.append("Documento: " + document)
        if person.get("phone"):
            lines.append("Teléfono: " + str(person["phone"]))
        if person.get("email"):
            lines.append("Correo: " + str(person["email"]))
        if person.get("address"):
            lines.append("Dirección: " + str(person["address"]))
        body = [Paragraph(_text(name), styles["store"])]
        for line in lines:
            body.append(Paragraph(_text(line), styles["small-muted"]))
    else:
        body = [
            Paragraph("Consumidor final", styles["store"]),
            Paragraph("Venta sin cliente registrado.", styles["small-muted"]),
        ]

    box = Table([[body]], colWidths=[CONTENT_WIDTH])
    box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SOFT),
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return [band, Spacer(1, 2), box]


def _items_table(sale: dict, styles: dict) -> Table:
    header = [
        Paragraph("DESCRIPCIÓN", styles["th"]),
        Paragraph("CANT.", styles["th-right"]),
        Paragraph("V. UNITARIO", styles["th-right"]),
        Paragraph("TOTAL", styles["th-right"]),
    ]
    data = [header]
    for item in sale.get("items") or []:
        description_text = item.get("description") or "—"
        description = [Paragraph(_text(description_text), styles["item"])]
        serial = item.get("imei") or item.get("sku")
        if serial and str(serial) not in description_text:
            prefix = serial_label(str(serial)) if item.get("imei") else "SKU"
            description.append(
                Paragraph(_text(f"{prefix} {serial}"), styles["serial"])
            )
        is_gift = bool(item.get("is_gift"))
        cust_discount = float(item.get("customer_discount") if "customer_discount" in item else item.get("discount") or 0)
        cust_unit_price = float(item.get("customer_unit_price") if "customer_unit_price" in item else item.get("unit_price") or 0)
        cust_line_total = float(item.get("customer_line_total") if "customer_line_total" in item else item.get("line_total") or 0)

        if is_gift:
            description.append(
                Paragraph(
                    '<font color="#16a34a"><b>OBSEQUIO (Sin costo)</b></font>',
                    styles["serial"],
                )
            )
            unit_price_text = "OBSEQUIO"
            line_total_text = "$ 0"
        else:
            if cust_discount > 0:
                description.append(
                    Paragraph(
                        '<font color="#e11d2e">Descuento -' + _text(_money(cust_discount)) + "</font>",
                        styles["serial"],
                    )
                )
            unit_price_text = _money(cust_unit_price)
            line_total_text = _money(cust_line_total)

        data.append(
            [
                description,
                Paragraph(_text(item.get("quantity") or 0), styles["cell-right"]),
                Paragraph(_text(unit_price_text), styles["cell-right"]),
                Paragraph(_text(line_total_text), styles["cell-right"]),
            ]
        )
    if len(data) == 1:
        data.append(
            [
                Paragraph("Sin ítems", styles["item"]),
                Paragraph("—", styles["cell-right"]),
                Paragraph("—", styles["cell-right"]),
                Paragraph("—", styles["cell-right"]),
            ]
        )

    table = Table(
        data,
        colWidths=[
            CONTENT_WIDTH - 18 * mm - 30 * mm - 30 * mm,
            18 * mm,
            30 * mm,
            30 * mm,
        ],
        repeatRows=1,
    )
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), BAND),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
        ("BOX", (0, 1), (-1, -1), 0.5, LINE),
    ]
    for row in range(2, len(data), 2):
        style.append(("BACKGROUND", (0, row), (-1, row), colors.HexColor("#fafafa")))
    table.setStyle(TableStyle(style))
    return table


def _totals_block(sale: dict, styles: dict) -> Table:
    rows = [("SUBTOTAL", _money(sale.get("subtotal")))]
    discount = float(sale.get("discount") or 0)
    if discount > 0:
        rows.append(("DESCUENTO", "-" + _money(discount)))
    gifts = float(sale.get("gift_total") or 0)
    if gifts > 0:
        rows.append(("OBSEQUIOS", "Cortesía ($ 0)"))
    pending = float(sale.get("debt_pending_total") or 0)
    trade_in = float(sale.get("trade_in_total") or 0)
    deposit = float(sale.get("deposit_total") or 0)
    data = [
        [
            Paragraph(_text(label), styles["total-label"]),
            Paragraph(_text(value), styles["total-value"]),
        ]
        for label, value in rows
    ]
    data.append(
        [
            Paragraph("TOTAL", styles["grand-label"]),
            Paragraph(_text(_money(sale.get("total"))), styles["grand-value"]),
        ]
    )
    if trade_in > 0:
        label_text = "RETOMA (USADO)"
        if sale.get("trade_in") and sale["trade_in"].get("summary"):
            label_text += f"<br/><font size='7' color='#64748b'>{_text(sale['trade_in']['summary'])}</font>"
        data.append(
            [
                Paragraph(label_text, styles["total-label"]),
                Paragraph(_text("-" + _money(trade_in)), styles["total-value"]),
            ]
        )
    if deposit > 0:
        data.append(
            [
                Paragraph(_text("ABONO DE APARTADO"), styles["total-label"]),
                Paragraph(_text("-" + _money(deposit)), styles["total-value"]),
            ]
        )
    if pending > 0:
        data.append(
            [
                Paragraph(_text("DEUDA PENDIENTE"), styles["total-label"]),
                Paragraph(_text("-" + _money(pending)), styles["total-value"]),
            ]
        )
    if trade_in > 0 or pending > 0 or deposit > 0:
        payable = float(sale.get("total") or 0) - pending - trade_in - deposit
        data.append(
            [
                Paragraph(_text("TOTAL A PAGAR"), styles["total-label"]),
                Paragraph(_text(_money(payable)), styles["total-value"]),
            ]
        )
    table = Table(data, colWidths=[40 * mm, 42 * mm], hAlign="RIGHT")
    style = [
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LINEABOVE", (0, -1), (-1, -1), 1.2, INK),
        ("TOPPADDING", (0, -1), (-1, -1), 6),
    ]
    table.setStyle(TableStyle(style))
    return table


def _payment_block(sale: dict, styles: dict) -> Table:
    rows = [("Forma de pago", _payment_label(sale.get("payment_method")))]
    for method, amount in (sale.get("payment_breakdown") or {}).items():
        rows.append((_payment_label(method), _money(amount)))
    data = [
        [
            Paragraph(_text(label), styles["small-muted"]),
            Paragraph(_text(value), styles["meta-value"]),
        ]
        for label, value in rows
    ]
    table = Table(data, colWidths=[40 * mm, 42 * mm], hAlign="RIGHT")
    table.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table


def _comments_box(sale: dict, warranty: str, styles: dict) -> Table:
    notes = (sale.get("notes") or "").strip()
    if not notes:
        notes = "Sin observaciones."
    header = Table(
        [[Paragraph("COMENTARIOS", styles["band"])]],
        colWidths=[CONTENT_WIDTH - 86 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#e6e8eb")),
                ("TEXTCOLOR", (0, 0), (-1, -1), INK),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    content = [Paragraph(_text(notes), styles["note"])]
    if warranty:
        content.append(Spacer(1, 4))
        content.append(Paragraph(_text(warranty), styles["serial"]))
    body = Table([[content]], colWidths=[CONTENT_WIDTH - 86 * mm])
    body.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    outer = Table([[header], [body]], colWidths=[CONTENT_WIDTH - 86 * mm])
    outer.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return outer


def _status_banner(sale: dict, styles: dict) -> Optional[Table]:
    if sale.get("status") != "anulada":
        return None
    reason = sale.get("cancellation_reason") or "Sin motivo registrado."
    table = Table(
        [[Paragraph("<b>VENTA ANULADA</b> · " + _text(reason), styles["band-dark"])]],
        colWidths=[CONTENT_WIDTH],
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), RED),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _page_decorator(store_name: str, label: str, cancelled: bool):
    def decorate(canvas, doc):
        canvas.saveState()
        if cancelled:
            canvas.saveState()
            canvas.setFillColor(RED)
            canvas.setFillAlpha(0.08)
            canvas.setFont("Helvetica-Bold", 110)
            canvas.translate(PAGE_WIDTH / 2, PAGE_HEIGHT / 2)
            canvas.rotate(32)
            canvas.drawCentredString(0, 0, "ANULADA")
            canvas.restoreState()
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.5)
        canvas.line(MARGIN_X, 14 * mm, PAGE_WIDTH - MARGIN_X, 14 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN_X, 9 * mm, f"{store_name} · {label}")
        canvas.drawRightString(PAGE_WIDTH - MARGIN_X, 9 * mm, f"Página {doc.page}")
        canvas.restoreState()

    return decorate


def build_sale_invoice(payload: dict) -> bytes:
    """Devuelve el PDF de la factura para el payload del comprobante."""
    sale = dict(payload["sale"])
    store = payload["store"]
    created_local = payload.get("created_local")
    if created_local is not None:
        sale["created_local_label"] = created_local.strftime("%d/%m/%Y %H:%M")
    styles = _styles()
    receipt = sale.get("receipt_number") or str(sale.get("id") or "")
    label = f"{payload.get('document_title') or 'Recibo de garantía'} {receipt}"
    cancelled = sale.get("status") == "anulada"
    warranty = payload.get("warranty_text") or ""
    if warranty and payload.get("warranty_label"):
        warranty = f"GARANTÍA: {payload['warranty_label']}. {warranty}"

    buffer = BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP,
        bottomMargin=MARGIN_BOTTOM,
        title=label,
        author=store.get("name") or "MONSTER",
        subject=payload.get("document_title") or "Recibo de garantía",
    )
    frame = Frame(
        doc.leftMargin,
        doc.bottomMargin,
        doc.width,
        doc.height,
        id="invoice",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    doc.addPageTemplates(
        [
            PageTemplate(
                id="invoice",
                frames=[frame],
                onPage=_page_decorator(
                    store.get("name") or "MONSTER", label, cancelled
                ),
            )
        ]
    )

    story: list = [_header(sale, store, payload, styles), Spacer(1, 8)]
    story.append(HRFlowable(width="100%", thickness=1.1, color=INK, spaceAfter=10))
    banner = _status_banner(sale, styles)
    if banner is not None:
        story.append(banner)
        story.append(Spacer(1, 8))
    story.extend(_customer_block(sale, styles))
    story.append(Spacer(1, 12))
    story.append(_items_table(sale, styles))
    story.append(Spacer(1, 12))

    left = _comments_box(sale, warranty, styles)
    right = [
        _totals_block(sale, styles),
        Spacer(1, 8),
        _payment_block(sale, styles),
    ]
    summary = Table(
        [[left, "", right]],
        colWidths=[CONTENT_WIDTH - 86 * mm, 4 * mm, 82 * mm],
    )
    summary.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(summary)
    story.append(Spacer(1, 16))
    story.append(Paragraph("¡Gracias por su compra!", styles["footer-title"]))
    contact = store.get("name") or "MONSTER"
    if store.get("phone"):
        contact += " · Tel. " + str(store["phone"])
    if store.get("email"):
        contact += " · " + str(store["email"])
    story.append(Paragraph(_text(contact), styles["footer"]))
    story.append(
        Paragraph(
            _text(
                f"{sale.get('item_count') or 0} ítem(s) · Documento generado por MONSTER POS"
            ),
            styles["footer"],
        )
    )

    doc.build(story)
    return buffer.getvalue()


def invoice_filename(sale: dict) -> str:
    base = str(sale.get("receipt_number") or sale.get("id") or "factura")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-") or "factura"
    return f"Venta-{safe}.pdf"
