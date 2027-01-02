"""Cierre del día: estado por tienda y documento PDF descargable."""

from __future__ import annotations

import base64
import re
import unicodedata
from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO
from typing import Any, Optional
from zoneinfo import ZoneInfo

from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    HRFlowable,
    Image,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import Config
from models import CashClosing, CashMovement, CashOpening, Sale, SaleItem, Store, User
from services import settings_service
from services.cash_service import _method_portion, _parse_date, _sale_payable, _today
from services.invoice_service import (
    CONTENT_WIDTH,
    INK,
    LINE,
    MARGIN_BOTTOM,
    MARGIN_TOP,
    MARGIN_X,
    A4,
    SOFT,
    _money,
    _page_decorator,
    _styles,
    _text,
    mm,
)
from services.store_service import list_stores, resolve_store_for_actor
from utils.errors import ApiError
from utils.labels import payment_label
from utils.query import business_date_filters
from utils.serializers import aware, money

ZERO = Decimal("0.00")
MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def _dec(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _day_label(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]} {day.day} de {MONTHS[day.month - 1]} de {day.year}"


# ---------------------------------------------------------------------------
# Estado del cierre por tienda
# ---------------------------------------------------------------------------
def daily_closings(
    db: Session, actor: User, store_id: Optional[int], business_date: Optional[str]
) -> dict:
    """Cómo quedó la caja de una fecha en cada tienda que el actor puede ver."""
    scope = resolve_store_for_actor(db, actor, store_id)
    stores = [db.get(Store, scope)] if scope is not None else list_stores(db, actor)
    today = max(
        (_today(db, store) for store in stores), default=datetime.now(timezone.utc).date()
    )
    selected = _parse_date(business_date, "business_date", default=today)

    store_ids = [store.id for store in stores]
    opened = set(
        db.scalars(
            select(CashOpening.store_id).where(
                CashOpening.store_id.in_(store_ids), CashOpening.business_date == selected
            )
        )
    )
    closings = {
        closing.store_id: closing
        for closing in db.scalars(
            select(CashClosing).where(
                CashClosing.store_id.in_(store_ids), CashClosing.business_date == selected
            )
        )
    }

    rows = []
    for store in stores:
        closing = closings.get(store.id)
        closed = closing is not None and closing.status == "cerrada"
        if closed:
            status = "cerrada"
        elif closing is not None:
            status = "reabierta"
        else:
            status = "abierta" if store.id in opened else "sin_apertura"
        user = db.get(User, closing.user_id) if closed else None
        rows.append(
            {
                "store_id": store.id,
                "store_name": store.name,
                "status": status,
                "sales_total": money(closing.sales_total) if closed else None,
                "expected_cash": money(closing.expected_cash) if closed else None,
                "counted_cash": money(closing.counted_cash) if closed else None,
                "difference": money(closing.difference) if closed else None,
                "closed_at": aware(closing.closed_at).isoformat() if closed else None,
                "closed_by": user.full_name if user else None,
            }
        )
    return {
        "business_date": selected.isoformat(),
        "today": today.isoformat(),
        "is_today": selected == today,
        "stores": rows,
    }


# ---------------------------------------------------------------------------
# Datos del documento
# ---------------------------------------------------------------------------
def _cash_lines(closing: CashClosing, movements: list[CashMovement]) -> list[tuple[str, Decimal]]:
    """Del dinero inicial al esperado. Siempre suma el valor guardado al cerrar."""
    sales_in = other_in = refunds = other_out = ZERO
    for movement in movements:
        if movement.payment_method != "efectivo":
            continue
        amount = _dec(movement.amount)
        from_sale = movement.reference_type == "sale"
        if movement.movement_type == "ingreso":
            if from_sale:
                sales_in += amount
            else:
                other_in += amount
        elif from_sale:
            refunds += amount
        else:
            other_out += amount

    opening = _dec(closing.opening_amount)
    lines = [
        ("Dinero inicial (apertura)", opening),
        ("+ Ventas en efectivo", sales_in),
        ("+ Otros ingresos", other_in),
    ]
    if refunds:
        lines.append(("- Devoluciones por ventas anuladas", -refunds))
    lines.append(("- Egresos", -other_out))
    gap = _dec(closing.expected_cash) - (opening + sales_in + other_in - refunds - other_out)
    if gap:
        lines.append(("Otros ajustes", gap))
    return lines


def _collect(db: Session, store: Store, closing: CashClosing) -> dict:
    tz_name = store.timezone or Config.STORE_TIMEZONE
    day = closing.business_date
    closed_at = aware(closing.closed_at)

    movements = db.scalars(
        select(CashMovement)
        .where(CashMovement.store_id == store.id, CashMovement.business_date == day)
        .order_by(CashMovement.created_at, CashMovement.id)
    ).all()
    before = [row for row in movements if aware(row.created_at) <= closed_at]
    after = [row for row in movements if aware(row.created_at) > closed_at]

    sales = db.scalars(
        select(Sale)
        .where(
            Sale.store_id == store.id,
            Sale.deleted_at.is_(None),
            *business_date_filters(Sale.created_at, tz_name, day, day),
        )
        .order_by(Sale.created_at, Sale.id)
    ).all()
    completed = [sale for sale in sales if sale.status == "completada"]

    items: dict[int, list[SaleItem]] = {}
    if sales:
        for item in db.scalars(
            select(SaleItem)
            .where(SaleItem.sale_id.in_([sale.id for sale in sales]))
            .order_by(SaleItem.id)
        ):
            items.setdefault(item.sale_id, []).append(item)

    # La retoma es un equipo recibido, no dinero: _method_portion ya la excluye.
    trade_in = sum((_dec(sale.trade_in_total) for sale in completed), ZERO)
    deposits = sum((_dec(sale.deposit_total) for sale in completed), ZERO)
    methods = {}
    for method in ("efectivo", "transferencia", "tarjeta"):
        methods[method] = sum(
            (_method_portion(sale, method) for sale in completed), ZERO
        )

    user_ids = {row.user_id for row in movements} | {sale.user_id for sale in sales}
    user_ids.add(closing.user_id)
    users = {
        user.id: user.full_name
        for user in db.scalars(select(User).where(User.id.in_(user_ids)))
    }
    return {
        "tz": ZoneInfo(tz_name),
        "before": before,
        "after": after,
        "sales": sales,
        "completed": completed,
        "items": items,
        "methods": methods,
        "trade_in": trade_in,
        "deposits": deposits,
        "sales_total": sum((_sale_payable(sale) for sale in completed), ZERO),
        "debt_pending": sum((_dec(sale.debt_pending_total) for sale in completed), ZERO),
        "gifts": sum((_dec(sale.gift_total) for sale in completed), ZERO),
        "users": users,
    }


# ---------------------------------------------------------------------------
# Piezas del PDF
# ---------------------------------------------------------------------------
def _signed(value: Decimal) -> str:
    return ("- " if value < 0 else "") + _money(abs(value))


def _logo(data_uri: Optional[str]) -> Optional[Image]:
    if not data_uri or "," not in data_uri:
        return None
    try:
        raw = base64.b64decode(data_uri.split(",", 1)[1])
        width, height = ImageReader(BytesIO(raw)).getSize()
        scale = min(38 * mm / width, 18 * mm / height)
        return Image(BytesIO(raw), width=width * scale, height=height * scale, hAlign="LEFT")
    except Exception:  # un logo dañado no puede impedir descargar el cierre
        return None


def _amounts(title: str, lines: list, total: tuple, styles: dict, width: float) -> Table:
    data = [[Paragraph(_text(title), styles["store"]), ""]]
    data += [
        [
            Paragraph(_text(label), styles["total-label"]),
            Paragraph(_text(_signed(value)), styles["total-value"]),
        ]
        for label, value in lines
    ]
    data.append(
        [
            Paragraph(f"<b>{_text(total[0])}</b>", styles["small"]),
            Paragraph(_text(_signed(total[1])), styles["total-value"]),
        ]
    )
    table = Table(data, colWidths=[width - 30 * mm, 30 * mm])
    table.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (-1, 0)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
                ("BACKGROUND", (0, -1), (-1, -1), SOFT),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _side_by_side(left: Any, right: Any) -> Table:
    half = (CONTENT_WIDTH - 8 * mm) / 2
    table = Table([[left, "", right]], colWidths=[half, 8 * mm, half])
    table.setStyle(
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
    return table


def _result(closing: CashClosing, styles: dict) -> Table:
    difference = _dec(closing.difference)
    if difference == 0:
        label = "La caja cuadró"
    else:
        label = "Sobrante en caja" if difference > 0 else "Faltante en caja"
    cells = (
        ("Efectivo esperado", _money(closing.expected_cash)),
        ("Efectivo contado", _money(closing.counted_cash)),
        (label, _money(abs(difference))),
    )
    data = [
        [Paragraph(_text(name), styles["small-muted"]) for name, _ in cells],
        [
            Paragraph(f'<font size="15"><b>{_text(value)}</b></font>', styles["brand"])
            for _, value in cells
        ],
    ]
    table = Table(data, colWidths=[CONTENT_WIDTH / 3] * 3)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SOFT),
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("LINEBEFORE", (1, 0), (-1, -1), 0.5, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
                ("TOPPADDING", (0, 1), (-1, 1), 0),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 9),
            ]
        )
    )
    return table


def _rows_table(headers: list, rows: list, widths: list, styles: dict) -> Table:
    """Tabla con encabezado repetido; la última columna es el valor."""
    last = len(headers) - 1
    data = [
        [
            Paragraph(_text(name), styles["th-right" if index == last else "th"])
            for index, name in enumerate(headers)
        ]
    ]
    data += [
        [
            Paragraph(cell, styles["cell-right" if index == last else "small"])
            for index, cell in enumerate(row)
        ]
        for row in rows
    ]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), INK),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _sale_rows(data: dict, hour) -> list:
    rows = []
    for sale in data["sales"]:
        parts = []
        for item in data["items"].get(sale.id, []):
            text = _text(item.description)
            if int(item.quantity or 1) > 1:
                text = f"{item.quantity} x {text}"
            if item.is_gift:
                text += " (obsequio)"
            elif item.debt_pending:
                text += " (deuda pendiente)"
            parts.append(text)
        if _dec(sale.trade_in_total):
            parts.append(f"Retoma recibida: {_money(sale.trade_in_total)}")
        if _dec(sale.deposit_total):
            parts.append(f"Abono de apartado: {_money(sale.deposit_total)}")
        cancelled = sale.status != "completada"
        receipt = _text(sale.receipt_number)
        if sale.talonario_number:
            receipt += f"<br/>Talonario {_text(sale.talonario_number)}"
        rows.append(
            [
                hour(sale.created_at),
                receipt,
                "<br/>".join(parts) or "—",
                _text(data["users"].get(sale.user_id) or "—"),
                "Anulada" if cancelled else _text(payment_label(sale.payment_method)),
                f"<strike>{_money(_sale_payable(sale))}</strike>"
                if cancelled
                else _money(_sale_payable(sale)),
            ]
        )
    return rows


def _movement_rows(movements: list, data: dict, hour) -> list:
    return [
        [
            hour(row.created_at),
            "Ingreso" if row.movement_type == "ingreso" else "Egreso",
            _text(row.concept),
            _text(data["users"].get(row.user_id) or "—"),
            ("" if row.movement_type == "ingreso" else "- ") + _money(row.amount),
        ]
        for row in movements
    ]


def build_closing_pdf(
    db: Session, actor: User, store_id: Optional[int], business_date: Optional[str]
) -> tuple[bytes, str]:
    """Devuelve (pdf, nombre de archivo) del cierre guardado de una fecha."""
    resolved = resolve_store_for_actor(db, actor, store_id, required=True)
    store = db.get(Store, resolved)
    day = _parse_date(business_date, "business_date", default=_today(db, store))
    closing = db.scalars(
        select(CashClosing).where(
            CashClosing.store_id == store.id, CashClosing.business_date == day
        )
    ).first()
    if closing is None or closing.status != "cerrada":
        raise ApiError("Cierra la caja de esa fecha para descargar el cierre.", 409)

    data = _collect(db, store, closing)
    styles = _styles()

    def local(value: datetime) -> datetime:
        return aware(value).astimezone(data["tz"])

    def hour(value: datetime) -> str:
        return local(value).strftime("%H:%M")

    setting = lambda key: settings_service.effective_value(db, store.id, key)  # noqa: E731
    label = f"Cierre de caja {day.strftime('%d/%m/%Y')}"

    left = []
    logo = _logo(setting("ticket_logo"))
    if logo is not None:
        left += [logo, Spacer(1, 4)]
    left.append(Paragraph(_text(store.name), styles["store"]))
    legal_name, tax_id = setting("ticket_legal_name"), setting("ticket_tax_id")
    if legal_name:
        left.append(Paragraph(_text(legal_name), styles["small-muted"]))
    if tax_id:
        left.append(Paragraph("NIT: " + _text(tax_id), styles["small-muted"]))
    if store.address:
        left.append(Paragraph(_text(store.address), styles["small-muted"]))
    right = [
        Paragraph("Cierre de caja", styles["doc-title"]),
        Spacer(1, 5),
        Paragraph(_text(_day_label(day).capitalize()), styles["cell-right"]),
        Paragraph(
            _text(
                f"Cerrada por {data['users'].get(closing.user_id) or '—'}, "
                + local(closing.closed_at).strftime("%d/%m/%Y %H:%M")
            ),
            styles["cell-right"],
        ),
    ]

    half = (CONTENT_WIDTH - 8 * mm) / 2
    methods = data["methods"]
    sales_lines = [
        ("Efectivo", methods["efectivo"]),
        ("Transferencia", methods["transferencia"]),
        ("Tarjeta", methods["tarjeta"]),
    ]
    if data["trade_in"]:
        sales_lines.append(("Equipos recibidos en retoma", data["trade_in"]))
    if data["deposits"]:
        sales_lines.append(("Abonos de apartados", data["deposits"]))
    # Un desglose viejo incompleto no debe dar una suma que no cuadre.
    rest = data["sales_total"] - sum((value for _, value in sales_lines), ZERO)
    if rest:
        sales_lines.append(("Sin medio de pago detallado", rest))

    count = len(data["completed"])
    story: list = [
        _side_by_side(left, right),
        Spacer(1, 8),
        HRFlowable(width="100%", thickness=1.1, color=INK, spaceAfter=10),
        _result(closing, styles),
        Spacer(1, 12),
        _side_by_side(
            _amounts(
                "Efectivo en caja",
                _cash_lines(closing, data["before"]),
                ("Efectivo esperado", _dec(closing.expected_cash)),
                styles,
                half,
            ),
            _amounts(
                f"Ventas del día ({count})",
                sales_lines,
                ("Total vendido", data["sales_total"]),
                styles,
                half,
            ),
        ),
    ]

    notes = []
    if data["debt_pending"]:
        notes.append(
            f"Ventas con deuda pendiente, sin cobrar todavía: {_money(data['debt_pending'])}. "
            "No están en el total vendido."
        )
    if data["gifts"]:
        notes.append(f"Obsequios entregados: {_money(data['gifts'])}.")
    if _dec(closing.sales_total) != data["sales_total"]:
        notes.append(
            f"Al cerrar la caja el total vendido era {_money(closing.sales_total)}. "
            "Después hubo ventas anuladas o modificadas."
        )
    if closing.notes:
        notes.append(f"Notas del cierre: {closing.notes}")
    if closing.reopened_at and closing.reopen_reason:
        notes.append(f"La caja se reabrió antes de este cierre: {closing.reopen_reason}")
    if notes:
        story.append(Spacer(1, 10))
        story += [Paragraph(_text(note), styles["note"]) for note in notes]

    def section(title: str, table: Optional[Table], empty: str) -> None:
        story.append(Spacer(1, 14))
        # El título no se queda solo al final de la página.
        story.append(CondPageBreak(30 * mm))
        story.append(Paragraph(_text(title), styles["store"]))
        story.append(Spacer(1, 5))
        story.append(table or Paragraph(_text(empty), styles["small-muted"]))

    sale_rows = _sale_rows(data, hour)
    section(
        "Ventas",
        _rows_table(
            ["Hora", "Recibo", "Detalle", "Vendedor", "Pago", "Total"],
            sale_rows,
            [13 * mm, 29 * mm, CONTENT_WIDTH - 120 * mm, 30 * mm, 24 * mm, 24 * mm],
            styles,
        )
        if sale_rows
        else None,
        "No hubo ventas en esta fecha.",
    )

    movement_widths = [13 * mm, 18 * mm, CONTENT_WIDTH - 91 * mm, 34 * mm, 26 * mm]
    movement_headers = ["Hora", "Tipo", "Concepto", "Usuario", "Monto"]
    before_rows = _movement_rows(data["before"], data, hour)
    section(
        "Movimientos de efectivo",
        _rows_table(movement_headers, before_rows, movement_widths, styles)
        if before_rows
        else None,
        "No hubo entradas ni salidas de efectivo.",
    )
    if data["after"]:
        section(
            "Movimientos después del cierre (no incluidos en el cuadre)",
            _rows_table(
                movement_headers,
                _movement_rows(data["after"], data, hour),
                movement_widths,
                styles,
            ),
            "",
        )

    buffer = BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP,
        bottomMargin=MARGIN_BOTTOM,
        title=label,
        author=store.name,
    )
    frame = Frame(
        doc.leftMargin, doc.bottomMargin, doc.width, doc.height,
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
    )
    doc.addPageTemplates(
        [PageTemplate(id="closing", frames=[frame], onPage=_page_decorator(store.name, label, False))]
    )
    doc.build(story)

    plain = unicodedata.normalize("NFKD", store.name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-") or store.code
    return buffer.getvalue(), f"Cierre-{slug}-{day.isoformat()}.pdf"
