"""WhatsApp: consultas de los administradores por la API oficial de Meta.

Flujo:
- Cada administrador vincula su WhatsApp desde Configuración: la app genera un
  código de un solo uso y un enlace wa.me con el mensaje «vincular <código>»
  ya escrito. Al enviarlo, ese WhatsApp queda atado a su usuario.
- Meta llama al webhook firmado con el App Secret. El webhook guarda el id del
  mensaje, responde de inmediato y la consulta se resuelve en otro hilo.
- Solo se responde a lo que escribe un administrador vinculado. A los demás no
  se les contesta, porque cada respuesta puede tener costo.
- Los avisos automáticos (ventas, garantías) siguen únicamente en Telegram.

Las búsquedas, el cuadre y los permisos son los mismos del bot de Telegram.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import unescape
from io import BytesIO
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config import Config
from database import _set_request_timeouts, get_session_factory
from models import Device, User, WhatsappLink, WhatsappMessage
from services import telegram_service as tg
from utils.errors import ApiError
from utils.serializers import aware
from utils.store_access import each_store

logger = logging.getLogger("monster.whatsapp")

GRAPH_URL = "https://graph.facebook.com"
REQUEST_TIMEOUT = 20
LINK_CODE_MINUTES = 15
MAX_CAPTION = 1024
# Meta reintenta hasta por 7 días. Una consulta vieja ya no le sirve a nadie.
MAX_MESSAGE_AGE = 60 * 60

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF = "application/pdf"

# clave de report_service -> (nombre en el menú, palabras que lo piden)
REPORTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "sales": ("Ventas", ("ventas", "venta")),
    "inventory": ("Inventario", ("inventario",)),
    "purchases": ("Compras", ("compras", "compra")),
    "maintenance": ("Mantenimientos", ("mantenimientos", "mantenimiento", "reparaciones")),
    "loans": ("Préstamos", ("prestamos", "préstamos", "prestamo", "préstamo")),
    "cash": ("Caja", ("caja", "cajas")),
    "personal_expenses": ("Gastos", ("gastos", "gasto")),
}
REPORT_WORDS = {word: key for key, (_, words) in REPORTS.items() for word in words}

HELP_TEXT = (
    "*Consultas de MONSTER*\n\n"
    "*/buscar iphone 13*\nEquipos y productos disponibles. También sirve el IMEI.\n\n"
    "*/inventario*\nEquipos y productos en existencia, en Excel.\n\n"
    "*/reporte*\nElige el reporte y los días, y te llega en Excel. "
    "También directo: /reporte ventas mes, /reporte caja 01/12 15/12.\n\n"
    "*/cierre*\nCierre de hoy en PDF. También /cierre ayer o /cierre 28/12.\n\n"
    "*/cuadre*\nVentas y caja de hoy, aunque no hayas cerrado.\n\n"
    "Escribe *menú* para escoger de una lista."
)

# Pocos hilos: cada consulta ocupa una conexión a la base de datos.
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="whatsapp")


# ---------------------------------------------------------------------------
# API de Meta
# ---------------------------------------------------------------------------
def is_configured() -> bool:
    return bool(
        Config.WHATSAPP_PHONE_NUMBER_ID
        and Config.WHATSAPP_ACCESS_TOKEN
        and Config.WHATSAPP_APP_SECRET
        and Config.WHATSAPP_NUMBER
    )


def _post(path: str, body: bytes, content_type: str) -> Optional[dict]:
    """Llama la API de Meta. Nunca lanza: devuelve None si falla."""
    request = Request(
        f"{GRAPH_URL}/{Config.WHATSAPP_API_VERSION}/{Config.WHATSAPP_PHONE_NUMBER_ID}/{path}",
        data=body,
        headers={
            "Authorization": f"Bearer {Config.WHATSAPP_ACCESS_TOKEN}",
            "Content-Type": content_type,
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            return json.load(response)
    except HTTPError as error:
        detail: Any = {}
        try:
            detail = json.load(error).get("error") or {}
        except (OSError, ValueError, AttributeError):
            pass
        logger.warning(
            "WhatsApp rechazó %s (HTTP %s, código %s): %s",
            path, error.code, detail.get("code"), detail.get("message"),
        )
    except (OSError, URLError, ValueError):
        logger.warning("No se pudo contactar WhatsApp para %s", path)
    return None


def _send(target: dict, message: dict) -> bool:
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        **target,
        **message,
    }
    return _post("messages", json.dumps(payload).encode("utf-8"), "application/json") is not None


def _target(phone: Optional[str], wa_user_id: Optional[str]) -> dict:
    """Meta puede ocultar el teléfono: en ese caso se responde al id de usuario."""
    return {"to": phone} if phone else {"recipient": wa_user_id}


def send_text(target: dict, text: str) -> bool:
    ok = True
    for chunk in tg._chunks(text):
        ok = _send(target, {"type": "text", "text": {"body": chunk, "preview_url": False}}) and ok
    return ok


def send_list(target: dict, body: str, button: str, sections: list[tuple[str, list]]) -> bool:
    return _send(
        target,
        {
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": body},
                "action": {
                    "button": button,
                    "sections": [
                        {"title": title, "rows": [{"id": key, "title": label} for key, label in rows]}
                        for title, rows in sections
                    ],
                },
            },
        },
    )


def send_document(target: dict, content: bytes, mimetype: str, filename: str, caption: str) -> bool:
    boundary = "monster-" + secrets.token_hex(16)
    head = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="messaging_product"\r\n\r\nwhatsapp\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {mimetype}\r\n\r\n"
    ).encode("utf-8")
    body = head + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    uploaded = _post("media", body, f"multipart/form-data; boundary={boundary}")
    if not uploaded or not uploaded.get("id"):
        return False
    return _send(
        target,
        {
            "type": "document",
            "document": {
                "id": uploaded["id"],
                "filename": filename,
                "caption": caption[:MAX_CAPTION],
            },
        },
    )


def _from_html(text: str) -> str:
    """Pasa los textos del bot de Telegram (HTML) al formato de WhatsApp."""
    for tag, mark in (("b", "*"), ("i", "_"), ("s", "~"), ("code", "`")):
        text = re.sub(rf"</?{tag}>", mark, text)
    return unescape(text)


# ---------------------------------------------------------------------------
# Vinculación desde la app
# ---------------------------------------------------------------------------
def _require_admin(actor: User) -> None:
    if actor.role not in tg.ADMIN_ROLES:
        raise ApiError("Solo los administradores pueden vincular WhatsApp.", 403)


def _link_for(db: Session, user_id: int) -> Optional[WhatsappLink]:
    return db.scalars(select(WhatsappLink).where(WhatsappLink.user_id == user_id)).first()


def link_status(db: Session, actor: User) -> dict:
    _require_admin(actor)
    link = _link_for(db, actor.id)
    linked = bool(link and link.linked_at)
    return {
        "configured": is_configured(),
        "linked": linked,
        "phone_ending": link.phone[-4:] if linked and link.phone else None,
        "linked_at": link.linked_at.isoformat() if linked else None,
        "scope": tg.scope_label(db, actor),
    }


def create_link_code(db: Session, actor: User) -> dict:
    _require_admin(actor)
    if not is_configured():
        raise ApiError("El bot de WhatsApp no está configurado en el servidor.", 503)
    link = _link_for(db, actor.id)
    if link is None:
        link = WhatsappLink(user_id=actor.id)
        db.add(link)
    code = secrets.token_hex(10)
    link.link_code = code
    link.code_expires_at = datetime.now(timezone.utc) + timedelta(minutes=LINK_CODE_MINUTES)
    link.updated_at = func.now()
    db.flush()
    return {
        "url": f"https://wa.me/{Config.WHATSAPP_NUMBER}?text={quote('vincular ' + code)}",
        "expires_in_minutes": LINK_CODE_MINUTES,
    }


def unlink(db: Session, actor: User) -> dict:
    _require_admin(actor)
    link = _link_for(db, actor.id)
    if link is not None:
        db.delete(link)
        db.flush()
    return link_status(db, actor)


def _allowed(user: Optional[User]) -> bool:
    return bool(
        user and user.is_active and user.deleted_at is None and user.role in tg.ADMIN_ROLES
    )


def _identity(phone: Optional[str], wa_user_id: Optional[str]):
    """El id de usuario manda. El teléfono solo cuenta si el vínculo no tiene id."""
    by_phone = (WhatsappLink.phone == phone) & WhatsappLink.wa_user_id.is_(None)
    if not wa_user_id:
        return WhatsappLink.phone == phone
    if not phone:
        return WhatsappLink.wa_user_id == wa_user_id
    return (WhatsappLink.wa_user_id == wa_user_id) | by_phone


def _linked_user(db: Session, phone: Optional[str], wa_user_id: Optional[str]) -> Optional[User]:
    user = db.scalars(
        select(User)
        .join(WhatsappLink, WhatsappLink.user_id == User.id)
        .where(WhatsappLink.linked_at.is_not(None), _identity(phone, wa_user_id))
    ).first()
    return user if _allowed(user) else None


def _link_sender(db: Session, phone: Optional[str], wa_user_id: Optional[str], code: str) -> str:
    link = db.scalars(
        select(WhatsappLink).where(WhatsappLink.link_code == code).with_for_update()
    ).first()
    now = datetime.now(timezone.utc)
    if link is None or link.code_expires_at is None or aware(link.code_expires_at) < now:
        return "El código no es válido o ya venció. Genera otro en MONSTER, en Configuración."
    user = db.get(User, link.user_id)
    if not _allowed(user):
        return "Este usuario no puede consultar MONSTER por WhatsApp."
    # Un WhatsApp solo puede pertenecer a un usuario: se libera de cualquier otro.
    for other in db.scalars(
        select(WhatsappLink).where(_identity(phone, wa_user_id), WhatsappLink.id != link.id)
    ).all():
        db.delete(other)
    db.flush()
    link.phone = phone
    link.wa_user_id = wa_user_id
    link.link_code = None
    link.code_expires_at = None
    link.linked_at = now
    link.updated_at = now
    db.flush()
    return f"✅ Listo, *{user.full_name}*. Este WhatsApp quedó vinculado a MONSTER.\n\n" + HELP_TEXT


# ---------------------------------------------------------------------------
# Webhook
# ---------------------------------------------------------------------------
def verify_challenge(mode: Optional[str], token: Optional[str]) -> bool:
    expected = Config.WHATSAPP_VERIFY_TOKEN
    return bool(
        expected
        and mode == "subscribe"
        and hmac.compare_digest(expected.encode("utf-8"), (token or "").encode("utf-8"))
    )


def verify_signature(body: bytes, signature: Optional[str]) -> bool:
    if not is_configured() or not signature:
        return False
    expected = "sha256=" + hmac.new(
        Config.WHATSAPP_APP_SECRET.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected.encode("utf-8"), signature.strip().encode("utf-8"))


def _seen(db: Session, message_id: str) -> bool:
    try:
        with db.begin_nested():
            db.add(WhatsappMessage(message_id=message_id))
            db.flush()
    except IntegrityError:
        return True
    return False


def _values(payload: dict):
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            number_id = str((value.get("metadata") or {}).get("phone_number_id") or "")
            if change.get("field") == "messages" and number_id == Config.WHATSAPP_PHONE_NUMBER_ID:
                yield value


def _message_text(message: dict) -> str:
    if message.get("type") == "text":
        return str((message.get("text") or {}).get("body") or "")
    if message.get("type") == "interactive":
        return str(((message.get("interactive") or {}).get("list_reply") or {}).get("id") or "")
    return ""


def receive(db: Session, payload: dict) -> list[dict]:
    """Registra los mensajes nuevos y devuelve los que hay que responder."""
    jobs = []
    for value in _values(payload):
        for status in value.get("statuses") or []:
            for error in status.get("errors") or []:
                logger.warning(
                    "WhatsApp no entregó una respuesta (código %s): %s",
                    error.get("code"), error.get("title"),
                )
        for message in value.get("messages") or []:
            message_id = str(message.get("id") or "")
            phone = str(message.get("from") or "") or None
            wa_user_id = str(message.get("from_user_id") or "") or None
            text = _message_text(message).strip()
            if not message_id or not text or not (phone or wa_user_id) or message.get("group_id"):
                continue
            try:
                age = time.time() - int(message.get("timestamp") or 0)
            except ValueError:
                continue
            if age > MAX_MESSAGE_AGE or _seen(db, message_id):
                continue
            jobs.append(
                {"id": message_id, "phone": phone, "wa_user_id": wa_user_id, "text": text}
            )
    if jobs:
        db.execute(
            WhatsappMessage.__table__.delete().where(
                WhatsappMessage.created_at < func.now() - timedelta(days=8)
            )
        )
    return jobs


def enqueue(jobs: list[dict]) -> None:
    for job in jobs:
        _executor.submit(_process, job)


def _process(job: dict) -> None:
    target = _target(job["phone"], job["wa_user_id"])
    db = get_session_factory()()
    event.listen(db, "after_begin", _set_request_timeouts)
    try:
        handle_message(db, job, target)
        db.commit()
    except ApiError as error:
        db.rollback()
        send_text(target, f"⚠️ {error.message}")
    except Exception:  # noqa: BLE001 - el hilo no tiene quién reciba el error
        db.rollback()
        logger.exception("Falló una consulta de WhatsApp")
        send_text(target, "⚠️ No pude completar la consulta. Intenta de nuevo en un momento.")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------
def handle_message(db: Session, job: dict, target: dict) -> None:
    text = job["text"]
    words = text.split()
    command = words[0].lower().lstrip("/")
    args = words[1:]

    if command == "vincular" and len(args) == 1:
        reply = _link_sender(db, job["phone"], job["wa_user_id"], args[0].lower()[:40])
        db.commit()
        send_text(target, reply)
        return

    actor = _linked_user(db, job["phone"], job["wa_user_id"])
    if actor is None:
        return

    # Marca como leído y muestra «escribiendo…» mientras se arma la respuesta.
    _post(
        "messages",
        json.dumps(
            {
                "messaging_product": "whatsapp",
                "status": "read",
                "message_id": job["id"],
                "typing_indicator": {"type": "text"},
            }
        ).encode("utf-8"),
        "application/json",
    )

    if command == "buscar" or (command == "inventario" and args):
        send_text(target, _from_html(tg.search_text(db, actor, " ".join(args))))
    elif command == "inventario":
        _send_report(db, actor, target, "inventory", None)
    elif command in ("reporte", "reportes"):
        _report_command(db, actor, target, [arg.lower() for arg in args])
    elif command in ("cierre", "cierres"):
        _closing_command(db, actor, target, [arg.lower() for arg in args])
    elif command == "cuadre":
        send_text(target, _from_html(tg.cuadre_text(db, actor)))
    elif command in ("ayuda", "help"):
        send_text(target, HELP_TEXT)
    else:
        _send_menu(target)


def _send_menu(target: dict) -> None:
    send_list(
        target,
        "¿Qué quieres consultar?\n\nPara ver equipos escribe, por ejemplo, */buscar iphone 13*.",
        "Ver opciones",
        [
            (
                "Cierre del día",
                [
                    ("/cierre hoy", "Cierre de hoy"),
                    ("/cierre ayer", "Cierre de ayer"),
                    ("/cuadre", "Cuadre de hoy"),
                ],
            ),
            ("Reportes en Excel", _report_rows()),
        ],
    )


def _report_rows() -> list[tuple[str, str]]:
    return [(f"/reporte {words[0]}", label) for label, words in REPORTS.values()]


def _parse_range(args: list[str], today: date) -> Optional[tuple[date, date]]:
    """Fechas escritas a mano. Sin año, una fecha futura es del año pasado."""
    start = tg._parse_day(args[0], today)
    end = tg._parse_day(args[1], today) if len(args) > 1 else start
    if start is None or end is None:
        return None
    if start > today and not re.search(r"\d{4}|[/-]\d+[/-]", args[0]):
        shifted = tg._parse_day(args[0], today.replace(year=today.year - 1, day=1))
        if shifted is None:
            return None
        if len(args) == 1:
            end = shifted
        elif end >= start:
            end = tg._parse_day(args[1], today.replace(year=today.year - 1, day=1)) or end
        start = shifted
    return (end, start) if start > end else (start, end)


def _report_command(db: Session, actor: User, target: dict, args: list[str]) -> None:
    report = REPORT_WORDS.get(args[0]) if args else None
    if report:
        args = args[1:]
    elif not args:
        send_list(target, "¿Qué reporte quieres descargar?", "Ver reportes", [("Reportes en Excel", _report_rows())])
        return
    else:
        report = "sales"

    if report == "inventory":
        _send_report(db, actor, target, report, None)
        return
    label, words = REPORTS[report]
    if not args:
        send_list(
            target,
            f"*{label}*: ¿de qué días?\n\nPara fechas exactas escribe, por ejemplo, "
            f"/reporte {words[0]} 01/12 15/12.",
            "Elegir días",
            [("Días", [(f"/reporte {words[0]} {key}", title) for key, title in tg.REPORT_OPTIONS])],
        )
        return

    today = tg._today_for(db, actor)
    preset = tg._preset_range(args[0], today)
    period = preset[:2] if preset else _parse_range(args, today)
    if period is None:
        send_text(target, f"No entendí el pedido. Escribe, por ejemplo, /reporte {words[0]} mes o /reporte {words[0]} 01/12 15/12.")
        return
    _send_report(db, actor, target, report, period)


def _inventory_xlsx(db: Session, actor: User, content: bytes) -> bytes:
    """El reporte de inventario solo detalla productos: agrega los equipos uno a uno."""
    from services.report_service import _safe_text

    stores = {store.id: store.name for store in tg._stores_for(db, actor)}
    devices = db.scalars(
        select(Device)
        .where(
            Device.store_id.in_(list(stores)),
            Device.status.in_(list(tg.DEVICE_STATUS_LABELS)),
            Device.deleted_at.is_(None),
        )
        .order_by(Device.brand, Device.model, Device.memory_gb, Device.sale_price)
    ).all()

    workbook = load_workbook(BytesIO(content))
    workbook.active.title = "Productos"
    sheet = workbook.create_sheet("Equipos", 0)
    workbook.active = 0
    columns = (
        ("Marca", 14), ("Modelo", 26), ("Memoria (GB)", 14), ("Color", 16), ("Condición", 12),
        ("Batería (%)", 12), ("Estado", 13), ("IMEI o código", 20), ("Precio", 14), ("Costo", 14),
        ("Avisos", 26), ("Tienda", 20),
    )
    sheet.append([name for name, _ in columns])
    for index, (_, width) in enumerate(columns, start=1):
        cell = sheet.cell(row=1, column=index)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="B31222")
        sheet.column_dimensions[cell.column_letter].width = width
    for device in devices:
        warnings = tg.warnings_text(device.warnings)
        if device.repair_pending:
            warnings = ", ".join(filter(None, [warnings, "pendiente de reparación"]))
        sheet.append(
            [
                _safe_text(device.brand or ""),
                _safe_text(device.model or ""),
                device.memory_gb,
                _safe_text(device.color or ""),
                tg.CONDITION_LABELS.get(device.condition, device.condition),
                device.battery_percent,
                tg.DEVICE_STATUS_LABELS[device.status],
                _safe_text(str(device.imei or "")),
                float(device.sale_price or 0),
                float(device.purchase_price or 0),
                warnings,
                stores[device.store_id],
            ]
        )
        for column in (9, 10):
            sheet.cell(row=sheet.max_row, column=column).number_format = "#,##0"
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _send_report(
    db: Session, actor: User, target: dict, report: str, period: Optional[tuple[date, date]]
) -> None:
    """Con varias tiendas asignadas envía un Excel por cada una."""
    for store in each_store(db, actor):
        _send_store_report(
            db, actor, target, report, period, f"-{store.code}" if store else ""
        )


def _send_store_report(
    db: Session,
    actor: User,
    target: dict,
    report: str,
    period: Optional[tuple[date, date]],
    suffix: str,
) -> None:
    from services import report_service

    today = tg._today_for(db, actor)
    start, end = period or (today, today)
    payload = report_service._build_report(
        db, actor, report,
        store_id=None, date_from=start.isoformat(), date_to=end.isoformat(), group_by="day",
    )
    when = f"Al {tg._day_label(today)}" if period is None else tg._range_label(start, end)
    lines = [f"📊 *{payload['title']}*", f"{payload['scope_label']} · {when}", ""]
    for item in payload["summary"]:
        value = item["value"]
        if item["key"] == "alert_days" or (not value and item["key"] != "total"):
            continue
        shown = tg._money(value) if item["format"] in ("money", "currency") else value
        lines.append(f"{item['label']}: {shown}")
    if not payload["rows"]:
        lines.append("No hay registros en estas fechas.")

    dates = start.isoformat() if start == end else f"{start.isoformat()}_{end.isoformat()}"
    label = REPORTS[report][0].replace("é", "e")
    content = report_service._xlsx_bytes(payload)
    if report == "inventory":
        content = _inventory_xlsx(db, actor, content)
    sent = send_document(target, content, XLSX, f"{label}{suffix}-{dates}.xlsx", "\n".join(lines))
    if not sent:
        raise ApiError("No pude enviar el archivo del reporte. Intenta de nuevo.", 502)


def _closing_command(db: Session, actor: User, target: dict, args: list[str]) -> None:
    today = tg._today_for(db, actor)
    if not args or args[0] == "hoy":
        day = today
    elif args[0] == "ayer":
        day = today - timedelta(days=1)
    else:
        period = _parse_range(args[:1], today)
        if period is None:
            send_text(target, "No entendí la fecha. Escribe, por ejemplo, /cierre ayer o /cierre 28/12.")
            return
        day = period[0]

    for _ in each_store(db, actor):
        _send_closings(db, actor, target, day, day == today)


def _send_closings(db: Session, actor: User, target: dict, day: date, is_today: bool) -> None:
    from services import closing_report_service

    result = closing_report_service.daily_closings(db, actor, None, day.isoformat())
    pending = []
    failed = False
    for store in result["stores"]:
        if store["status"] != "cerrada":
            reason = {
                "abierta": "la caja sigue abierta",
                "reabierta": "la caja se reabrió y falta cerrarla",
            }.get(store["status"], "no se abrió caja")
            pending.append(f"• {store['store_name']}: {reason}")
            continue
        content, filename = closing_report_service.build_closing_pdf(
            db, actor, store["store_id"], day.isoformat()
        )
        difference = store["difference"] or 0
        if not difference:
            balance = "✅ La caja cuadró"
        else:
            balance = f"⚠️ {'Sobrante' if difference > 0 else 'Faltante'}: {tg._money(abs(difference))}"
        caption = "\n".join(
            [
                f"🧾 *Cierre · {store['store_name']}*",
                tg._day_label(day),
                "",
                f"Total vendido: {tg._money(store['sales_total'])}",
                f"Efectivo esperado: {tg._money(store['expected_cash'])}",
                f"Efectivo contado: {tg._money(store['counted_cash'])}",
                balance,
            ]
        )
        failed = not send_document(target, content, PDF, filename, caption) or failed
    if failed:
        raise ApiError("No pude enviar el PDF del cierre. Intenta de nuevo.", 502)
    if pending:
        text = f"Sin cierre para descargar · {tg._day_label(day)}\n" + "\n".join(pending)
        if is_today:
            text += "\n\nPara ver cómo va el día escribe /cuadre."
        send_text(target, text)
    elif not result["stores"]:
        send_text(target, "No tienes una tienda asignada.")
