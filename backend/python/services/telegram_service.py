"""Telegram: avisos a los administradores y comandos /cuadre y /reporte.

Flujo:
- Cada administrador (o superadministrador) vincula su chat privado desde
  Configuración: la app genera un código de un solo uso y un enlace
  https://t.me/<bot>?start=<código>. Al pulsar Iniciar, Telegram envía
  "/start <código>" y el chat queda atado a ese usuario.
- Los avisos (venta, garantía, compra de usados) se arman dentro del request
  y se envían en un hilo aparte para no demorar ni romper la operación.
- El webhook del bot lo atiende el Worker de Cloudflare (monitor /status). El
  Worker reenvía aquí el resto de comandos firmados con HMAC-SHA256, usando
  el token del bot como clave, así que no hace falta otro secreto compartido.
- Superadministrador recibe avisos de todas las tiendas; administrador solo
  de la suya. Los vendedores no pueden vincular Telegram.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html import escape
from typing import Any, Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from sqlalchemy import Date, false, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config import Config
from models import (
    CatalogProduct,
    Device,
    StockLevel,
    Purchase,
    Sale,
    SaleItem,
    Store,
    TelegramLink,
    TelegramUpdate,
    User,
)
from utils.errors import ApiError
from utils.labels import payment_label
from utils.query import business_date_filters
from utils.serializers import aware
from utils.store_access import assigned_stores, each_store, in_store
from utils.validations import DEVICE_WARNING_LABELS

logger = logging.getLogger("monster.telegram")

ADMIN_ROLES = ("superadministrador", "administrador")
LINK_CODE_MINUTES = 15
MAX_MESSAGE = 3900  # Telegram admite 4096 caracteres; se deja margen.
REQUEST_TIMEOUT = 8
MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
WEEKDAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")

REPORT_OPTIONS = (
    ("hoy", "Hoy"),
    ("ayer", "Ayer"),
    ("7d", "Últimos 7 días"),
    ("semana", "Esta semana"),
    ("mes", "Este mes"),
    ("mesant", "Mes anterior"),
    ("30d", "Últimos 30 días"),
)
ALL_STORES = "t"  # en los botones: todos los locales del administrador
ASK_DAYS_TEXT = (
    "📅 ¿De qué días quieres el reporte?\n"
    "Para un rango exacto escribe, por ejemplo, <code>/reporte 2026-12-01 2026-12-15</code>."
)
CONDITION_LABELS = {"nuevo": "Nuevo", "usado": "Usado", "recibido": "Usado", "exhibicion": "Exhibición"}
WARRANTY_STATUS_LABELS = {
    "recibida": "Recibida",
    "en_reparacion": "En reparación",
    "lista": "Lista",
    "entregado": "Entregado",
    "cambiado": "Cambiado",
    "anulado": "Anulado",
}

_bot_username_cache: Optional[str] = None


# ---------------------------------------------------------------------------
# Envío
# ---------------------------------------------------------------------------
def is_configured() -> bool:
    return bool(re.fullmatch(r"\d+:[A-Za-z0-9_-]+", Config.TELEGRAM_BOT_TOKEN or ""))


def _api(method: str, payload: dict) -> Optional[dict]:
    """Llama la Bot API. Nunca lanza: devuelve None si falla."""
    if not is_configured():
        return None
    request = Request(
        f"https://api.telegram.org/bot{Config.TELEGRAM_BOT_TOKEN}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            body = json.load(response)
    except HTTPError as error:
        # No se registra la URL: contiene el token.
        logger.warning("Telegram rechazó %s (HTTP %s)", method, error.code)
        return None
    except (OSError, URLError, ValueError):
        logger.warning("No se pudo contactar Telegram para %s", method)
        return None
    if body.get("ok") is not True:
        logger.warning("Telegram no confirmó %s", method)
        return None
    return body


def _chunks(text: str) -> list[str]:
    """Parte un mensaje largo por líneas sin cortar etiquetas HTML."""
    if len(text) <= MAX_MESSAGE:
        return [text]
    parts: list[str] = []
    current = ""
    for line in text.split("\n"):
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > MAX_MESSAGE and current:
            parts.append(current)
            current = line
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def send_message(chat_id: int, text: str, reply_markup: Optional[dict] = None) -> bool:
    ok = True
    chunks = _chunks(text)
    for index, chunk in enumerate(chunks):
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup and index == len(chunks) - 1:
            payload["reply_markup"] = reply_markup
        ok = _api("sendMessage", payload) is not None and ok
    return ok


def _send_background(chat_ids: Iterable[int], text: str) -> None:
    targets = sorted(set(int(chat) for chat in chat_ids))
    if not targets or not is_configured():
        return

    def run() -> None:
        for chat_id in targets:
            send_message(chat_id, text)

    threading.Thread(target=run, name="telegram-notify", daemon=True).start()


def bot_username() -> Optional[str]:
    global _bot_username_cache
    if Config.TELEGRAM_BOT_USERNAME:
        return Config.TELEGRAM_BOT_USERNAME
    if _bot_username_cache is None:
        body = _api("getMe", {})
        if body:
            _bot_username_cache = (body.get("result") or {}).get("username")
    return _bot_username_cache


# ---------------------------------------------------------------------------
# Formato
# ---------------------------------------------------------------------------
def _e(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=False)


def _money(value: Any) -> str:
    try:
        number = Decimal(str(value or 0))
    except Exception:  # noqa: BLE001 - valor no numérico
        number = Decimal("0")
    sign = "-" if number < 0 else ""
    return f"{sign}$ " + f"{abs(number):,.0f}".replace(",", ".")


def _day_label(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]} {day.year}"


def _short_day(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]}"


def _time_label(value: Optional[str | datetime], tz_name: str) -> str:
    if not value:
        return ""
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    local = aware(moment).astimezone(ZoneInfo(tz_name))
    hour = local.hour % 12 or 12
    suffix = "a. m." if local.hour < 12 else "p. m."
    return f"{local.day} {MONTHS[local.month - 1]} {local.year}, {hour}:{local.minute:02d} {suffix}"


def _store_tz(store_name_or_id: Any, db: Session) -> str:
    store = db.get(Store, store_name_or_id) if isinstance(store_name_or_id, int) else None
    return (store.timezone if store else None) or Config.STORE_TIMEZONE


def _person_line(person: Optional[dict]) -> Optional[str]:
    if not person:
        return None
    parts = [f"<b>{_e(person.get('full_name'))}</b>"]
    if person.get("document_number"):
        parts.append(f"{_e(person.get('document_type') or 'CC')} {_e(person['document_number'])}")
    if person.get("phone"):
        parts.append(f"Tel. {_e(person['phone'])}")
    return " · ".join(parts)


def _device_specs(device: dict) -> str:
    specs = []
    if device.get("memory_gb"):
        specs.append(f"{device['memory_gb']} GB")
    if device.get("color"):
        specs.append(str(device["color"]))
    if device.get("condition"):
        specs.append(CONDITION_LABELS.get(device["condition"], str(device["condition"])))
    if device.get("battery_percent") is not None:
        specs.append(f"batería {device['battery_percent']}%")
    return " · ".join(_e(spec) for spec in specs)


def _breakdown_text(method: str, breakdown: dict) -> str:
    label = payment_label(method)
    if breakdown:
        parts = [f"{payment_label(key)} {_money(value)}" for key, value in breakdown.items()]
        return f"{_e(label)} ({_e(', '.join(parts))})"
    return _e(label)


# ---------------------------------------------------------------------------
# Destinatarios
# ---------------------------------------------------------------------------
def _admin_chats(db: Session, store_id: Optional[int]) -> list[int]:
    rows = db.execute(
        select(TelegramLink.chat_id)
        .join(User, User.id == TelegramLink.user_id)
        .where(
            TelegramLink.chat_id.is_not(None),
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            or_(
                User.role == "superadministrador",
                (User.role == "administrador") & in_store(store_id)
                if store_id is not None
                else false(),
            ),
        )
    ).all()
    return [int(chat_id) for (chat_id,) in rows]


def _notify(db: Session, store_id: Optional[int], text: str) -> None:
    """Nunca debe romper la operación que ya quedó guardada."""
    try:
        if not is_configured():
            return
        _send_background(_admin_chats(db, store_id), text)
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo preparar el aviso de Telegram")


# ---------------------------------------------------------------------------
# Avisos
# ---------------------------------------------------------------------------
def _sale_cost(db: Session, sale_id: int) -> Decimal:
    rows = db.execute(
        select(SaleItem, Device.purchase_price, CatalogProduct.cost)
        .outerjoin(Device, Device.id == SaleItem.device_id)
        .outerjoin(CatalogProduct, CatalogProduct.id == SaleItem.catalog_product_id)
        .where(SaleItem.sale_id == sale_id)
    ).all()
    cost = Decimal("0")
    for item, device_cost, product_cost in rows:
        if item.debt_pending:
            continue
        if item.device_id is not None:
            cost += Decimal(str(device_cost or 0))
        else:
            cost += Decimal(str(product_cost or 0)) * int(item.quantity or 0)
    return cost


def sale_message(db: Session, sale: dict) -> str:
    tz_name = _store_tz(sale.get("store_id"), db)
    total = Decimal(str(sale.get("total") or 0))
    debt = Decimal(str(sale.get("debt_pending_total") or 0))
    trade_in = Decimal(str(sale.get("trade_in_total") or 0))
    deposit = Decimal(str(sale.get("deposit_total") or 0))
    payable = total - debt - trade_in - deposit

    lines = [
        f"🛒 <b>Venta realizada</b> · {_e(sale.get('store_name'))}",
        f"Remisión <b>{_e(sale.get('receipt_number'))}</b>"
        + (f" · Talonario {_e(sale['talonario_number'])}" if sale.get("talonario_number") else ""),
        f"Fecha: {_e(_time_label(sale.get('created_at'), tz_name))}",
        f"Vendedor: {_e(sale.get('user_name') or '—')}",
    ]
    buyer = _person_line(sale.get("person"))
    lines.append(f"Cliente: {buyer}" if buyer else "Cliente: venta de mostrador")

    lines.append("")
    lines.append("<b>Productos</b>")
    for item in sale.get("items") or []:
        qty = int(item.get("quantity") or 1)
        name = _e(item.get("description"))
        if qty > 1:
            name = f"{qty} × {name}"
        if item.get("imei") and str(item.get("imei")) not in str(item.get("description") or ""):
            name += f" · {_e(item.get('serial_label') or 'IMEI')} {_e(item['imei'])}"
        if item.get("is_gift"):
            detail = f"obsequio ({_money(item.get('gift_value'))})"
        elif item.get("debt_pending"):
            detail = f"{_money(item.get('line_total'))} · <i>pendiente (deuda)</i>"
        else:
            detail = _money(item.get("customer_line_total", item.get("line_total")))
            discount = Decimal(str(item.get("customer_discount", item.get("discount")) or 0))
            if discount > 0:
                detail += f" (desc. {_money(discount)})"
        lines.append(f"• {name} — {detail}")

    lines.append("")
    lines.append(f"Subtotal: {_money(sale.get('subtotal'))}")
    if Decimal(str(sale.get("discount") or 0)) > 0:
        lines.append(f"Descuento: {_money(sale.get('discount'))}")
    if Decimal(str(sale.get("gift_total") or 0)) > 0:
        lines.append(f"Obsequios: {_money(sale.get('gift_total'))}")
    if debt > 0:
        lines.append(f"Deuda pendiente (no cobrada): {_money(debt)}")
    if trade_in > 0:
        lines.append(f"Retoma recibida: {_money(trade_in)}")
    if deposit > 0:
        lines.append(f"Abono de apartado: {_money(deposit)}")
    lines.append(f"<b>Total de la venta: {_money(total)}</b>")
    lines.append(f"<b>Cobrado: {_money(payable)}</b>")
    lines.append(
        "Pago: " + _breakdown_text(sale.get("payment_method") or "", sale.get("payment_breakdown") or {})
    )

    trade = sale.get("trade_in")
    if trade:
        specs = _device_specs(trade)
        lines.append(
            f"🔁 Retoma: {_e(trade.get('brand'))} {_e(trade.get('model'))}"
            + (f" · {specs}" if specs else "")
            + f" · IMEI {_e(trade.get('imei'))} por {_money(trade.get('purchase_price'))}"
        )

    if sale.get("id"):
        cost = _sale_cost(db, int(sale["id"]))
        if cost > 0:
            profit = payable + trade_in + deposit - cost
            lines.append(f"Costo: {_money(cost)} · Utilidad estimada: {_money(profit)}")
    if sale.get("notes"):
        lines.append(f"Notas: {_e(sale['notes'])}")
    return "\n".join(lines)


def notify_sale(db: Session, sale: dict) -> None:
    try:
        text = sale_message(db, sale)
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo armar el aviso de venta")
        return
    _notify(db, sale.get("store_id"), text)


def sale_cancelled_message(db: Session, sale: dict) -> str:
    tz_name = _store_tz(sale.get("store_id"), db)
    lines = [
        f"❌ <b>Venta anulada</b> · {_e(sale.get('store_name'))}",
        f"Remisión <b>{_e(sale.get('receipt_number'))}</b> por {_money(sale.get('total'))}",
        f"Anulada por: {_e(sale.get('cancelled_by_name') or '—')}"
        f" · {_e(_time_label(sale.get('cancelled_at'), tz_name))}",
    ]
    if sale.get("cancellation_reason"):
        lines.append(f"Motivo: {_e(sale['cancellation_reason'])}")
    return "\n".join(lines)


def notify_sale_cancelled(db: Session, sale: dict) -> None:
    try:
        text = sale_cancelled_message(db, sale)
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo armar el aviso de anulación")
        return
    _notify(db, sale.get("store_id"), text)


def warranty_message(db: Session, claim: dict, *, exchange: bool = False) -> str:
    tz_name = _store_tz(claim.get("store_id"), db)
    device = claim.get("device") or {}
    specs = _device_specs(device)
    title = "🔄 <b>Cambio de equipo por garantía</b>" if exchange else "🛠️ <b>Nueva garantía</b>"
    lines = [
        f"{title} · {_e(claim.get('store_name'))}",
        f"Reclamo <b>{_e(claim.get('claim_number'))}</b>"
        f" · {_e(WARRANTY_STATUS_LABELS.get(claim.get('status'), claim.get('status')))}",
        f"Fecha: {_e(_time_label(claim.get('updated_at') if exchange else claim.get('created_at'), tz_name))}",
        f"Registró: {_e(claim.get('created_by_name') or '—')}",
    ]
    customer = _person_line(claim.get("person"))
    if customer:
        lines.append(f"Cliente: {customer}")
    elif claim.get("customer_name"):
        lines.append(f"Cliente: <b>{_e(claim['customer_name'])}</b>")
    lines.append(
        f"Equipo: {_e(device.get('brand'))} {_e(device.get('model'))}"
        + (f" · {specs}" if specs else "")
    )
    if device.get("imei"):
        lines.append(f"{_e(claim.get('device_serial_label') or 'IMEI')}: {_e(device['imei'])}")
    if claim.get("sale_receipt_number"):
        lines.append(f"Venta original: {_e(claim['sale_receipt_number'])}")
    elif claim.get("is_pre_system"):
        lines.append("Venta original: anterior al sistema")
    if claim.get("warranty_expires_on"):
        expires = date.fromisoformat(str(claim["warranty_expires_on"])[:10])
        lines.append(f"Garantía vigente hasta: {_e(_day_label(expires))}")
    lines.append(f"Falla reportada: {_e(claim.get('reported_fault') or '—')}")
    if claim.get("repair_type_name"):
        lines.append(f"Reparación: {_e(claim['repair_type_name'])}")
    if exchange:
        replacement = claim.get("replacement") or {}
        lines.append(
            f"Equipo entregado: {_e(replacement.get('brand'))} {_e(replacement.get('model'))}"
            + (f" · IMEI {_e(replacement['imei'])}" if replacement.get("imei") else "")
        )
        lines.append(
            f"Valor reconocido: {_money(claim.get('credit_value'))}"
            f" · Valor del nuevo: {_money(claim.get('exchange_value'))}"
        )
        difference = Decimal(str(claim.get("difference") or 0))
        if difference:
            lines.append(
                f"Diferencia: {_money(difference)} · "
                + _breakdown_text(claim.get("payment_method") or "", claim.get("payment_breakdown") or {})
            )
    if claim.get("notes"):
        lines.append(f"Notas: {_e(claim['notes'])}")
    return "\n".join(lines)


def notify_warranty(db: Session, claim: dict, *, exchange: bool = False) -> None:
    try:
        text = warranty_message(db, claim, exchange=exchange)
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo armar el aviso de garantía")
        return
    _notify(db, claim.get("store_id"), text)


def used_purchase_message(db: Session, purchase: dict) -> str:
    tz_name = _store_tz(purchase.get("store_id"), db)
    lines = [
        f"📲 <b>Compra de usado</b> · {_e(purchase.get('store_name'))}",
        f"Fecha: {_e(_time_label(purchase.get('created_at'), tz_name))}",
        f"Registró: {_e(purchase.get('user_name') or '—')}",
    ]
    seller = _person_line(purchase.get("person"))
    if seller:
        lines.append(f"Vendedor del equipo: {seller}")
    lines.append("")
    for item in purchase.get("items") or []:
        device = item.get("device") or {}
        if device:
            specs = _device_specs(device)
            line = f"• {_e(device.get('brand'))} {_e(device.get('model'))}"
            if specs:
                line += f" · {specs}"
            if device.get("imei"):
                line += f" · IMEI {_e(device['imei'])}"
            line += f"\n   Costo {_money(item.get('unit_cost'))}"
            if device.get("sale_price"):
                line += f" · Precio de venta {_money(device['sale_price'])}"
            if device.get("repair_pending"):
                line += " · <i>pendiente de reparación</i>"
            if device.get("warnings"):
                line += f"\n   ⚠️ Avisos: {_e(warnings_text(device['warnings']))}"
            if device.get("observations"):
                line += f"\n   Obs.: {_e(device['observations'])}"
        else:
            line = f"• {_e(item.get('description'))} — {_money(item.get('subtotal'))}"
        lines.append(line)
    lines.append("")
    lines.append(f"<b>Total pagado: {_money(purchase.get('total'))}</b>")
    lines.append(f"Pago: {_e(payment_label(purchase.get('payment_method')).capitalize())}")
    if Decimal(str(purchase.get("debt_total") or 0)) > 0:
        lines.append(f"Quedó debiendo: {_money(purchase.get('debt_total'))}")
    if purchase.get("notes"):
        lines.append(f"Notas: {_e(purchase['notes'])}")
    return "\n".join(lines)


def notify_used_purchase(db: Session, purchase: dict) -> None:
    try:
        text = used_purchase_message(db, purchase)
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo armar el aviso de compra de usado")
        return
    _notify(db, purchase.get("store_id"), text)


# ---------------------------------------------------------------------------
# Vinculación desde la app
# ---------------------------------------------------------------------------
def _require_admin(actor: User) -> None:
    if actor.role not in ADMIN_ROLES:
        raise ApiError("Solo los administradores pueden vincular Telegram.", 403)


def _link_for(db: Session, user_id: int) -> Optional[TelegramLink]:
    return db.scalars(select(TelegramLink).where(TelegramLink.user_id == user_id)).first()


def scope_label(db: Session, actor: User) -> str:
    if actor.role == "superadministrador":
        return "Todas las tiendas"
    stores = assigned_stores(db, actor)
    if len(stores) < 2:
        return "Tu tienda"
    return "Tus tiendas: " + ", ".join(store.name for store in stores)


def link_status(db: Session, actor: User) -> dict:
    _require_admin(actor)
    link = _link_for(db, actor.id)
    linked = bool(link and link.chat_id)
    return {
        "configured": is_configured(),
        "linked": linked,
        "telegram_username": link.telegram_username if linked else None,
        "linked_at": link.linked_at.isoformat() if linked and link.linked_at else None,
        "scope": scope_label(db, actor),
    }


def create_link_code(db: Session, actor: User) -> dict:
    _require_admin(actor)
    if not is_configured():
        raise ApiError(
            "El bot de Telegram no está configurado en el servidor (falta TELEGRAM_BOT_TOKEN).",
            503,
        )
    username = bot_username()
    if not username:
        raise ApiError("No se pudo consultar el bot de Telegram. Intenta de nuevo.", 503)
    link = _link_for(db, actor.id)
    if link is None:
        link = TelegramLink(user_id=actor.id)
        db.add(link)
    code = secrets.token_urlsafe(18)
    link.link_code = code
    link.code_expires_at = datetime.now(timezone.utc) + timedelta(minutes=LINK_CODE_MINUTES)
    link.updated_at = func.now()
    db.flush()
    return {
        "url": f"https://t.me/{username}?start={code}",
        "bot_username": username,
        "expires_in_minutes": LINK_CODE_MINUTES,
    }


def unlink(db: Session, actor: User) -> dict:
    _require_admin(actor)
    link = _link_for(db, actor.id)
    if link is not None:
        chat_id = link.chat_id
        db.delete(link)
        db.flush()
        if chat_id:
            _send_background([chat_id], "🔕 Este chat se desvinculó de MONSTER. Ya no recibirás avisos.")
    return link_status(db, actor)


def send_test(db: Session, actor: User) -> dict:
    _require_admin(actor)
    link = _link_for(db, actor.id)
    if not link or not link.chat_id:
        raise ApiError("Primero vincula tu Telegram.", 409)
    sent = send_message(
        int(link.chat_id),
        f"👋 Prueba de MONSTER para <b>{_e(actor.full_name)}</b>. Los avisos llegan a este chat.",
    )
    if not sent:
        raise ApiError("Telegram no confirmó el mensaje de prueba.", 502)
    return {"sent": True}


# ---------------------------------------------------------------------------
# Webhook (reenviado por el Worker)
# ---------------------------------------------------------------------------
def verify_signature(body: bytes, signature: Optional[str]) -> bool:
    if not is_configured() or not signature:
        return False
    expected = hmac.new(
        Config.TELEGRAM_BOT_TOKEN.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


def _seen(db: Session, update_id: int) -> bool:
    try:
        with db.begin_nested():
            db.add(TelegramUpdate(update_id=update_id))
            db.flush()
    except IntegrityError:
        return True
    # Limpieza ocasional: Telegram no reintenta después de 24 horas.
    if update_id % 50 == 0:
        db.execute(
            TelegramUpdate.__table__.delete().where(
                TelegramUpdate.created_at < func.now() - timedelta(days=2)
            )
        )
    return False


def _linked_user(db: Session, chat_id: int) -> Optional[User]:
    row = db.execute(
        select(User)
        .join(TelegramLink, TelegramLink.user_id == User.id)
        .where(
            TelegramLink.chat_id == chat_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            User.role.in_(ADMIN_ROLES),
        )
    ).scalars().first()
    return row


HELP_TEXT = (
    "<b>Comandos de MONSTER</b>\n"
    "/cuadre — cuadre de hoy: ventas, pagos y caja\n"
    "/reporte — reporte de ventas; elige los días con los botones\n"
    "/reporte 2026-12-01 2026-12-15 — rango exacto (también 01/12 15/12)\n"
    "/buscar iphone 14 — equipos y productos disponibles que coincidan, con sus avisos\n"
    "/status — estado del servidor\n"
    "/ayuda — esta ayuda\n\n"
    "Los avisos de ventas, garantías y compras de usados llegan solos."
)

NOT_LINKED_TEXT = (
    "Este chat no está vinculado a un administrador de MONSTER.\n"
    "Entra a MONSTER → Configuración → Telegram y pulsa «Vincular Telegram»."
)


def _link_chat(db: Session, chat: dict, sender: dict, code: str) -> str:
    link = db.scalars(
        select(TelegramLink).where(TelegramLink.link_code == code).with_for_update()
    ).first()
    now = datetime.now(timezone.utc)
    if link is None or link.code_expires_at is None or aware(link.code_expires_at) < now:
        return "El enlace de vinculación no es válido o ya venció. Genera uno nuevo desde Configuración."
    user = db.get(User, link.user_id)
    if user is None or not user.is_active or user.deleted_at is not None or user.role not in ADMIN_ROLES:
        return "Este usuario no puede recibir avisos de MONSTER."
    chat_id = int(chat["id"])
    # Un chat solo puede pertenecer a un usuario: se libera de cualquier otro.
    for other in db.scalars(
        select(TelegramLink).where(TelegramLink.chat_id == chat_id, TelegramLink.id != link.id)
    ).all():
        db.delete(other)
    db.flush()
    link.chat_id = chat_id
    link.telegram_username = (sender.get("username") or "")[:64] or None
    link.link_code = None
    link.code_expires_at = None
    link.linked_at = now
    link.updated_at = now
    db.flush()
    if user.role == "superadministrador":
        scope = "todas las tiendas"
    else:
        scope = "tus tiendas" if len(assigned_stores(db, user)) > 1 else "tu tienda"
    return (
        f"✅ Listo, <b>{_e(user.full_name)}</b>. Este chat quedó vinculado a MONSTER.\n"
        f"Recibirás avisos de ventas, garantías y compras de usados de {scope}.\n\n" + HELP_TEXT
    )


def _store_keyboard(
    db: Session, actor: User, prefix: str, suffix: str = "", *, include_all: bool = True
) -> Optional[dict]:
    """Un botón por local del administrador. None si solo tiene uno.

    El botón envía «prefijo:<id de la tienda>», o «prefijo:t» para todos.
    """
    stores = assigned_stores(db, actor) if actor.role == "administrador" else []
    if len(stores) < 2:
        return None
    options = [(f"🏬 {store.name}", str(store.id)) for store in stores]
    if include_all:
        options.append(("Ambos locales" if len(stores) == 2 else "Todos los locales", ALL_STORES))
    rows = [
        [{"text": label, "callback_data": f"{prefix}:{key}{suffix}"}] for label, key in options
    ]
    # Telegram rechaza el mensaje completo si un botón pasa de 64 bytes.
    if any(len(row[0]["callback_data"].encode("utf-8")) > 64 for row in rows):
        return None
    return {"inline_keyboard": rows}


def _parse_store(key: str) -> Optional[int]:
    """Tienda elegida en un botón; None es todas."""
    if key == ALL_STORES:
        return None
    if not key.isascii() or not key.isdigit():
        raise ApiError("Ese botón ya no es válido. Escribe el comando otra vez.", 400)
    return int(key)


def _report_keyboard(store_key: str = "") -> dict:
    suffix = f":{store_key}" if store_key else ""
    buttons = [
        {"text": label, "callback_data": f"rep:{key}{suffix}"} for key, label in REPORT_OPTIONS
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return {"inline_keyboard": rows}


def _parse_day(token: str, today: date) -> Optional[date]:
    token = token.strip()
    try:
        return date.fromisoformat(token)
    except ValueError:
        pass
    match = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", token)
    if not match:
        return None
    day, month = int(match.group(1)), int(match.group(2))
    year = int(match.group(3)) if match.group(3) else today.year
    if year < 100:
        year += 2000
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _preset_range(key: str, today: date) -> Optional[tuple[date, date, str]]:
    if key == "hoy":
        return today, today, "Hoy"
    if key == "ayer":
        day = today - timedelta(days=1)
        return day, day, "Ayer"
    if key == "7d":
        return today - timedelta(days=6), today, "Últimos 7 días"
    if key == "30d":
        return today - timedelta(days=29), today, "Últimos 30 días"
    if key == "semana":
        return today - timedelta(days=today.weekday()), today, "Esta semana"
    if key == "mes":
        return today.replace(day=1), today, "Este mes"
    if key == "mesant":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end, "Mes anterior"
    return None


def _today_for(db: Session, actor: User) -> date:
    tz_name = Config.STORE_TIMEZONE
    if actor.store_id:
        store = db.get(Store, actor.store_id)
        tz_name = (store.timezone if store else None) or tz_name
    return db.execute(select(func.timezone(tz_name, func.now()).cast(Date))).scalar_one()


def _range_label(start: date, end: date) -> str:
    if start == end:
        return _day_label(start)
    return f"del {_short_day(start)} al {_day_label(end)}"


def _summary_value(report: dict, key: str) -> Any:
    for entry in report.get("summary") or []:
        if entry.get("key") == key:
            return entry.get("value")
    return 0


def _stores_for(db: Session, actor: User) -> list[Store]:
    if actor.role == "superadministrador":
        return list(
            db.scalars(
                select(Store)
                .where(Store.deleted_at.is_(None), Store.is_active.is_(True))
                .order_by(Store.name)
            ).all()
        )
    store = db.get(Store, actor.store_id) if actor.store_id else None
    return [store] if store else []


def sales_report_text(db: Session, actor: User, start: date, end: date, title: str) -> str:
    from services import report_service

    date_from, date_to = start.isoformat(), end.isoformat()
    report = report_service.sales_report(
        db, actor, store_id=None, date_from=date_from, date_to=date_to, group_by="user"
    )
    value = lambda key: _summary_value(report, key)  # noqa: E731

    lines = [
        f"📊 <b>Reporte de ventas · {_e(title)}</b>",
        f"{_e(report.get('scope_label'))} · {_e(_range_label(start, end))}",
        "",
        f"Ventas: <b>{value('sales_count')}</b> · Ítems: {value('items_count')}",
        f"<b>Total vendido: {_money(value('total'))}</b>",
        f"Efectivo: {_money(value('cash'))}",
        f"Transferencia: {_money(value('transfer'))}",
        f"Tarjeta: {_money(value('card'))}",
    ]
    if value("trade_in_total"):
        lines.append(f"Equipos recibidos en retoma: {_money(value('trade_in_total'))}")
    if value("mixed"):
        lines.append(f"(De esto, pago mixto: {_money(value('mixed'))})")
    if value("discount"):
        lines.append(f"Descuentos: {_money(value('discount'))}")
    if value("gift_total"):
        lines.append(f"Obsequios: {_money(value('gift_total'))}")
    if value("debt_pending_total"):
        lines.append(f"Deuda pendiente (no cobrada): {_money(value('debt_pending_total'))}")
    if value("sales_count"):
        lines.append(f"Ticket promedio: {_money(value('average_ticket'))}")
    lines.append(f"Costo estimado: {_money(value('cost'))}")
    lines.append(f"<b>Utilidad estimada: {_money(value('profit'))}</b>")
    if value("cancelled_count"):
        lines.append(f"Anuladas: {value('cancelled_count')} ({_money(value('cancelled_total'))})")

    stores = _stores_for(db, actor)
    if actor.role == "superadministrador" and len(stores) > 1:
        lines += ["", "<b>Por tienda</b>"]
        for store in stores:
            store_report = report_service.sales_report(
                db, actor, store_id=store.id, date_from=date_from, date_to=date_to, group_by="payment"
            )
            count = _summary_value(store_report, "sales_count")
            lines.append(
                f"• {_e(store.name)} — {count} ventas · {_money(_summary_value(store_report, 'total'))}"
            )

    if report.get("rows"):
        lines += ["", "<b>Por vendedor</b>"]
        for row in report["rows"]:
            lines.append(f"• {_e(row['user_name'])} — {row['count']} ventas · {_money(row['total'])}")

    products = report_service.sales_report(
        db, actor, store_id=None, date_from=date_from, date_to=date_to, group_by="product"
    )
    if products.get("rows"):
        lines += ["", "<b>Lo más vendido</b>"]
        for row in products["rows"][:8]:
            lines.append(f"• {row['quantity']} × {_e(row['description'])} — {_money(row['total'])}")

    if start != end:
        daily = report_service.sales_report(
            db, actor, store_id=None, date_from=date_from, date_to=date_to, group_by="day"
        )
        if daily.get("rows"):
            lines += ["", "<b>Por día</b>"]
            for row in daily["rows"][-31:]:
                day = date.fromisoformat(row["date"])
                lines.append(f"• {_e(_day_label(day))} — {row['count']} ventas · {_money(row['total'])}")

    purchases = _used_purchases_total(db, actor, start, end)
    if purchases["count"]:
        lines += [
            "",
            f"Compras de usados: {purchases['count']} por {_money(purchases['total'])}",
        ]
    return "\n".join(lines)


def _used_purchases_total(db: Session, actor: User, start: date, end: date) -> dict:
    count = 0
    total = Decimal("0")
    for store in _stores_for(db, actor):
        tz_name = store.timezone or Config.STORE_TIMEZONE
        row = db.execute(
            select(func.count(Purchase.id), func.coalesce(func.sum(Purchase.total), 0)).where(
                Purchase.store_id == store.id,
                Purchase.purchase_type == "usado",
                Purchase.deleted_at.is_(None),
                *business_date_filters(Purchase.created_at, tz_name, start, end),
            )
        ).one()
        count += int(row[0] or 0)
        total += Decimal(str(row[1] or 0))
    return {"count": count, "total": total}


def cuadre_text(db: Session, actor: User, only: Optional[int] = None) -> str:
    """Cuadre de hoy. Con varias tiendas asignadas, uno completo por cada una."""
    return "\n\n".join(_cuadre_text(db, actor) for _ in each_store(db, actor, only))


def _cuadre_text(db: Session, actor: User) -> str:
    from services import cash_service

    today = _today_for(db, actor)
    parts = [sales_report_text(db, actor, today, today, "Cuadre de hoy").replace(
        "📊 <b>Reporte de ventas · Cuadre de hoy</b>", "🧾 <b>Cuadre del día</b>", 1
    )]

    for store in _stores_for(db, actor):
        store_today = db.execute(
            select(func.timezone(store.timezone or Config.STORE_TIMEZONE, func.now()).cast(Date))
        ).scalar_one()
        current = cash_service._build_current(db, store, store_today)
        totals = current["totals"]
        lines = ["", f"💵 <b>Caja · {_e(store.name)}</b>"]
        if current["opening"] is None:
            lines.append("La caja no se ha abierto hoy.")
        else:
            state = "cerrada" if current["can_reopen"] else "abierta"
            lines.append(f"Estado: {state}")
            lines.append(f"Base: {_money(totals['opening'])}")
            lines.append(f"Entradas en efectivo: {_money(totals['income'])}")
            lines.append(f"Salidas en efectivo: {_money(totals['expenses'])}")
            lines.append(f"<b>Efectivo esperado: {_money(totals['expected_cash'])}</b>")
            if totals.get("counted_cash") is not None:
                lines.append(f"Contado al cierre: {_money(totals['counted_cash'])}")
                difference = totals.get("difference") or 0
                mark = "✅" if not difference else "⚠️"
                lines.append(f"{mark} Diferencia: {_money(difference)}")

        sales = db.scalars(
            select(Sale)
            .where(
                Sale.store_id == store.id,
                Sale.deleted_at.is_(None),
                *business_date_filters(
                    Sale.created_at, store.timezone or Config.STORE_TIMEZONE, store_today, store_today
                ),
            )
            .order_by(Sale.created_at)
        ).all()
        if sales:
            sellers = {
                user.id: user.full_name
                for user in db.scalars(
                    select(User).where(User.id.in_({sale.user_id for sale in sales}))
                ).all()
            }
            tz = ZoneInfo(store.timezone or Config.STORE_TIMEZONE)
            lines.append("")
            lines.append(f"<b>Ventas de hoy · {_e(store.name)}</b>")
            for sale in sales:
                local = aware(sale.created_at).astimezone(tz)
                hour = local.hour % 12 or 12
                when = f"{hour}:{local.minute:02d} {'a. m.' if local.hour < 12 else 'p. m.'}"
                payable = (
                    Decimal(str(sale.total or 0))
                    - Decimal(str(sale.debt_pending_total or 0))
                    - Decimal(str(getattr(sale, "trade_in_total", 0) or 0))
                    - Decimal(str(sale.deposit_total or 0))
                )
                body = (
                    f"{when} {_e(sale.receipt_number)} — {_money(payable)}"
                    f" · {_e(payment_label(sale.payment_method))}"
                    f" · {_e(sellers.get(sale.user_id, '—'))}"
                )
                if sale.status == "anulada":
                    body = f"<s>{body}</s> (anulada)"
                lines.append(f"• {body}")
        parts.append("\n".join(lines))
    return "\n".join(parts)


DEVICE_STATUS_LABELS = {
    "en_stock": "En stock",
    "apartado": "Apartado",
    "en_servicio": "En servicio",
    "prestado": "Prestado",
}
DEVICE_STATUS_ICONS = {"en_stock": "🟢", "apartado": "🔖", "en_servicio": "🛠", "prestado": "🤝"}
DEVICE_KIND_ICONS = {"TAB": "📟", "REL": "⌚", "LAP": "💻"}
SEARCH_DEVICE_LIMIT = 20
SEARCH_PRODUCT_LIMIT = 15
SECTION_RULE = "━━━━━━━━━━━━━━━"
ITEM_RULE = "┄┄┄┄┄┄┄┄┄┄"


def warnings_text(warnings: Optional[Iterable[str]]) -> str:
    """«cámara, pantalla» a partir de la lista guardada en el equipo."""
    labels = [
        DEVICE_WARNING_LABELS.get(code, code).replace("Aviso de ", "")
        for code in (warnings or [])
    ]
    return ", ".join(labels)


def _device_icon(imei: Optional[str]) -> str:
    return DEVICE_KIND_ICONS.get(str(imei or "")[:3], "📱")


def _search_device_block(number: int, device: Device, store_name: Optional[str]) -> str:
    """Un equipo por bloque, con cada dato en su propia línea."""
    title = f"<b>{number}. {_device_icon(device.imei)} {_e(device.brand)} {_e(device.model)}</b>"
    specs = [
        f"{device.memory_gb} GB" if device.memory_gb else None,
        device.color or None,
    ]
    specs_text = " · ".join(_e(spec) for spec in specs if spec)
    lines = [title + (f" · {specs_text}" if specs_text else "")]

    status = DEVICE_STATUS_LABELS.get(device.status, device.status)
    state = [f"{DEVICE_STATUS_ICONS.get(device.status, '•')} {_e(status)}"]
    if device.condition:
        state.append(_e(CONDITION_LABELS.get(device.condition, device.condition)))
    if device.battery_percent is not None:
        state.append(f"🔋 {device.battery_percent}%")
    if device.sim_type:
        state.append("SIM " + ("física" if device.sim_type == "fisica" else "digital"))
    lines.append("   " + " · ".join(state))

    label = "Código" if str(device.imei or "")[:3] in DEVICE_KIND_ICONS else "IMEI"
    lines.append(f"   🔢 {label} <code>{_e(device.imei)}</code>")
    lines.append(
        f"   💰 Precio <b>{_money(device.sale_price)}</b> · Costo {_money(device.purchase_price)}"
    )
    warnings = warnings_text(device.warnings)
    if warnings:
        lines.append(f"   ⚠️ <b>Avisos: {_e(warnings)}</b>")
    if device.repair_pending:
        lines.append("   🔧 Pendiente de reparación")
    if store_name:
        lines.append(f"   🏬 {_e(store_name)}")
    return "\n".join(lines)


def _like_terms(text: str) -> list[str]:
    terms = [term for term in re.split(r"\s+", text.strip()) if term][:6]
    return ["%" + term.replace("\\", "").replace("%", "").replace("_", "\\_") + "%" for term in terms]


def search_text(db: Session, actor: User, query: str, only: Optional[int] = None) -> str:
    query = (query or "").strip()[:80]
    if len(query) < 2:
        return "Escribe qué buscas, por ejemplo: <code>/buscar iphone 14</code> o los últimos dígitos del IMEI."
    # Un administrador con varias tiendas busca en todas a la vez.
    stores = {
        store.id: store
        for _ in each_store(db, actor, only)
        for store in _stores_for(db, actor)
    }
    if not stores:
        return "No tienes una tienda asignada."
    terms = _like_terms(query)

    # Los números cortos (12, 128) solo se buscan en marca, modelo, color y
    # memoria; los códigos (IMEI, SKU) solo con 4 dígitos o más, para que
    # "iphone 12" no traiga equipos cuyo IMEI contiene 12.
    words = [term for term in re.split(r"\s+", query) if term][:6]

    def matches(text_fields, code_fields):
        text_hay = func.concat_ws(" ", *text_fields)
        code_hay = func.concat_ws(" ", *code_fields)
        conditions = []
        for word, term in zip(words, terms):
            if word.isdigit() and len(word) >= 4:
                conditions.append(text_hay.ilike(term) | code_hay.ilike(term))
            elif word.isdigit():
                # Número corto: palabra completa ("12" no coincide con "128").
                conditions.append(text_hay.op("~*")(r"\m" + word + r"\M"))
            elif any(ch.isdigit() for ch in word):
                conditions.append(text_hay.ilike(term) | code_hay.ilike(term))
            else:
                conditions.append(text_hay.ilike(term))
        return conditions

    device_filters = [
        Device.store_id.in_(list(stores)),
        Device.status.in_(list(DEVICE_STATUS_LABELS)),
        *matches(
            (Device.brand, Device.model, Device.color,
             func.concat(Device.memory_gb, "gb"), func.concat(Device.memory_gb, " gb"),
             func.array_to_string(Device.warnings, " ")),
            (Device.imei, Device.sku, Device.serial_number, Device.barcode),
        ),
    ]
    if hasattr(Device, "deleted_at"):
        device_filters.append(Device.deleted_at.is_(None))
    device_total = db.execute(select(func.count(Device.id)).where(*device_filters)).scalar_one()
    devices = db.scalars(
        select(Device)
        .where(*device_filters)
        .order_by(
            (Device.status != "en_stock"), Device.brand, Device.model, Device.memory_gb, Device.sale_price
        )
        .limit(SEARCH_DEVICE_LIMIT)
    ).all()

    product_filters = [
        StockLevel.store_id.in_(list(stores)),
        StockLevel.quantity > 0,
        CatalogProduct.is_active.is_(True),
        *matches((CatalogProduct.brand, CatalogProduct.name), (CatalogProduct.sku, CatalogProduct.barcode)),
    ]
    if hasattr(CatalogProduct, "deleted_at"):
        product_filters.append(CatalogProduct.deleted_at.is_(None))
    product_query = (
        select(CatalogProduct, StockLevel)
        .join(StockLevel, StockLevel.catalog_product_id == CatalogProduct.id)
        .where(*product_filters)
    )
    product_total = db.execute(
        select(func.count()).select_from(product_query.subquery())
    ).scalar_one()
    products = db.execute(
        product_query.order_by(CatalogProduct.name).limit(SEARCH_PRODUCT_LIMIT)
    ).all()

    place = f" en {_e(stores[only].name)}" if only is not None else ""
    if not device_total and not product_total:
        return f"🔎 No encontré nada disponible para «{_e(query)}»{place}."

    many_stores = len(stores) > 1
    lines = [
        f"🔎 <b>Búsqueda: {_e(query)}</b>{place}",
        f"{device_total} equipos · {product_total} productos",
    ]
    if devices:
        lines += ["", SECTION_RULE, f"📱 <b>EQUIPOS ({device_total})</b>", SECTION_RULE]
        for number, device in enumerate(devices, start=1):
            if number > 1:
                lines.append(ITEM_RULE)
            store_name = stores[device.store_id].name if many_stores else None
            lines.append(_search_device_block(number, device, store_name))
        if device_total > len(devices):
            lines += ["", f"…y {device_total - len(devices)} equipos más. Escribe algo más preciso para ver menos."]
    if products:
        lines += ["", SECTION_RULE, f"📦 <b>PRODUCTOS ({product_total})</b>", SECTION_RULE]
        for number, (product, level) in enumerate(products, start=1):
            if number > 1:
                lines.append(ITEM_RULE)
            name = f"{product.brand} {product.name}".strip() if product.brand else product.name
            lines.append(f"<b>{number}. {_e(name)}</b>")
            detail = f"   📦 {int(level.quantity)} und · 💰 <b>{_money(product.suggested_price)}</b>"
            lines.append(detail)
            if many_stores:
                lines.append(f"   🏬 {_e(stores[level.store_id].name)}")
        if product_total > len(products):
            lines += ["", f"…y {product_total - len(products)} productos más."]
    return "\n".join(lines)


def _reply(chat_id: int, text: str, reply_markup: Optional[dict] = None) -> None:
    send_message(chat_id, text, reply_markup)


def _handle_report_command(db: Session, actor: User, chat_id: int, args: list[str]) -> None:
    today = _today_for(db, actor)
    if not args:
        stores = _store_keyboard(db, actor, "rs")
        if stores:
            _reply(chat_id, "📊 ¿De qué local quieres el reporte?", stores)
        else:
            _reply(chat_id, ASK_DAYS_TEXT, _report_keyboard())
        return
    preset = _preset_range(args[0].lower(), today)
    if preset:
        start, end, title = preset
    else:
        start = _parse_day(args[0], today)
        end = _parse_day(args[1], today) if len(args) > 1 else start
        if start is None or end is None:
            _reply(chat_id, "No entendí las fechas. Usa <code>/reporte 2026-12-01 2026-12-15</code> o <code>/reporte 01/12 15/12</code>.")
            return
        if start > end:
            start, end = end, start
        title = _range_title(start, end)
    stores = _store_keyboard(db, actor, f"rr:{start.isoformat()}:{end.isoformat()}")
    if stores:
        _reply(chat_id, f"📊 Reporte {_e(_range_label(start, end))}. ¿De qué local?", stores)
        return
    _send_report(db, actor, chat_id, start, end, title)


def _range_title(start: date, end: date) -> str:
    return "Rango personalizado" if start != end else "Día"


def _handle_button(db: Session, actor: User, chat_id: int, data: str) -> None:
    """Botones de los mensajes. La tienda se vuelve a validar en cada toque."""
    action, _, value = data.partition(":")
    if action == "cua":
        _reply(chat_id, cuadre_text(db, actor, _parse_store(value)))
    elif action == "bus":
        store_key, _, query = value.partition(":")
        _reply(chat_id, search_text(db, actor, query, _parse_store(store_key)))
    elif action == "rs":
        only = _parse_store(value)
        for _ in each_store(db, actor, only):
            break  # solo valida que el local siga asignado
        name = "todos tus locales" if only is None else db.get(Store, only).name
        _reply(chat_id, f"🏬 <b>{_e(name)}</b>\n{ASK_DAYS_TEXT}", _report_keyboard(value))
    elif action == "rep":
        # Los botones enviados antes de existir los locales no traen tienda.
        key, _, store_key = value.partition(":")
        preset = _preset_range(key, _today_for(db, actor))
        if preset:
            _send_report(db, actor, chat_id, *preset, _parse_store(store_key or ALL_STORES))
    elif action == "rr":
        parts = value.split(":")
        try:
            start, end = date.fromisoformat(parts[0]), date.fromisoformat(parts[1])
            store_key = parts[2]
        except (ValueError, IndexError):
            return
        _send_report(
            db, actor, chat_id, start, end, _range_title(start, end), _parse_store(store_key)
        )


def _send_report(
    db: Session,
    actor: User,
    chat_id: int,
    start: date,
    end: date,
    title: str,
    only: Optional[int] = None,
) -> None:
    try:
        text = "\n\n".join(
            sales_report_text(db, actor, start, end, title)
            for _ in each_store(db, actor, only)
        )
    except ApiError as error:
        text = f"⚠️ {_e(error.message)}"
    _reply(chat_id, text)


def handle_update(db: Session, update: dict) -> None:
    update_id = update.get("update_id")
    if not isinstance(update_id, int) or _seen(db, update_id):
        return

    callback = update.get("callback_query")
    if isinstance(callback, dict):
        message = callback.get("message") or {}
        chat = message.get("chat") or {}
        _api("answerCallbackQuery", {"callback_query_id": callback.get("id")})
        if chat.get("type") != "private":
            return
        chat_id = int(chat["id"])
        actor = _linked_user(db, chat_id)
        if actor is None:
            _reply(chat_id, NOT_LINKED_TEXT)
            return
        try:
            _handle_button(db, actor, chat_id, str(callback.get("data") or ""))
        except ApiError as error:
            _reply(chat_id, f"⚠️ {_e(error.message)}")
        return

    message = update.get("message")
    if not isinstance(message, dict):
        return
    chat = message.get("chat") or {}
    text = message.get("text")
    if chat.get("type") != "private" or not isinstance(text, str):
        return
    chat_id = int(chat["id"])
    tokens = text.strip().split()
    if not tokens:
        return
    command = tokens[0].split("@", 1)[0].lower()
    args = tokens[1:]

    if command == "/start" and args:
        _reply(chat_id, _link_chat(db, chat, message.get("from") or {}, args[0][:64]))
        return

    actor = _linked_user(db, chat_id)
    if actor is None:
        _reply(chat_id, NOT_LINKED_TEXT)
        return

    if command == "/cuadre":
        stores = _store_keyboard(db, actor, "cua")
        if stores:
            _reply(chat_id, "🧾 ¿De qué local quieres el cuadre de hoy?", stores)
        else:
            _reply(chat_id, cuadre_text(db, actor))
    elif command == "/reporte":
        _handle_report_command(db, actor, chat_id, args)
    elif command == "/buscar":
        query = " ".join(args)
        text = search_text(db, actor, query)
        # Responde con todos los locales y deja botones para ver solo uno.
        stores = None
        if "<b>Búsqueda:" in text:
            stores = _store_keyboard(db, actor, "bus", f":{query}", include_all=False)
        _reply(chat_id, text, stores)
    elif command == "/status":
        _reply(chat_id, "🟢 MONSTER está operativo: la aplicación y la base de datos responden.")
    elif command in ("/start", "/ayuda", "/help"):
        _reply(chat_id, HELP_TEXT)
    else:
        _reply(chat_id, "No conozco ese comando.\n\n" + HELP_TEXT)
