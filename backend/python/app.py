"""
MONSTER - Entrada de la aplicación Flask.

Ejecutar desde la raíz del proyecto:
    python backend/python/app.py

La API vive bajo /api/*. El frontend (HTML/CSS/JS) se sirve desde /frontend.
Jinja2 se reserva únicamente para las plantillas de impresión.
"""

from __future__ import annotations

import os
import secrets
import sys
from html import escape as html_escape
from io import BytesIO
from pathlib import Path

# Permite importar tanto backend/python/* como backend/routes/*
BACKEND_DIR = Path(__file__).resolve().parents[1]
PYTHON_DIR = Path(__file__).resolve().parent
for path in (str(BACKEND_DIR), str(PYTHON_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from flask import (
    Flask,
    g,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
)  # noqa: E402
from sqlalchemy.exc import IntegrityError, OperationalError  # noqa: E402
from sqlalchemy.exc import TimeoutError as PoolTimeoutError  # noqa: E402
from werkzeug.exceptions import HTTPException  # noqa: E402
from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402

from config import Config, FRONTEND_DIR, validate_config  # noqa: E402
from database import get_db, init_app as init_database  # noqa: E402
from routes import register_blueprints  # noqa: E402
from services import (  # noqa: E402
    device_photo_service,
    invoice_service,
    layaway_service,
    maintenance_service,
    sales_service,
    warranty_service,
)
from utils import photo_storage  # noqa: E402
from utils.auth import get_current_user  # noqa: E402
from utils.errors import ApiError  # noqa: E402
from utils.labels import payment_label  # noqa: E402
from utils.query import query_int  # noqa: E402
from utils.responses import fail, ok  # noqa: E402

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
PUBLIC_PAGES = {"login.html", "offline.html", "vitrina.html"}


def create_app() -> Flask:
    validate_config()

    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path="",
        template_folder=str(BACKEND_DIR / "templates"),
    )
    app.config.from_object(Config)
    # Fuerza revalidación de JS/CSS en cada carga (ETag/Last-Modified), para que
    # una versión cacheada del navegador no oculte cambios de la interfaz.
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    # Detrás de Nginx: respeta https, host y la IP real del cliente.
    if Config.FLASK_ENV == "production":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    @app.template_filter("cop")
    def cop_filter(value):
        try:
            number = float(value or 0)
        except (TypeError, ValueError):
            number = 0.0
        return "$ " + f"{number:,.0f}".replace(",", ".")

    @app.template_filter("payment_label")
    def payment_label_filter(value):
        return payment_label(value)

    init_database(app)
    register_blueprints(app)

    @app.before_request
    def watch_layaways():
        layaway_service.start_expiry_worker()

    # ------------------------------------------------------------------
    # CSRF double-submit para métodos que modifican estado.
    # El login queda exento porque todavía no existe cookie CSRF.
    # ------------------------------------------------------------------
    @app.before_request
    def csrf_protect():
        if request.method in SAFE_METHODS:
            return None
        if not request.path.startswith("/api/"):
            return None
        if request.endpoint == "auth.login":
            return None
        # Webhook de Telegram: llega del Worker sin cookies y va firmado con HMAC.
        if request.endpoint == "telegram.update":
            return None
        # Webhook de WhatsApp: llega de Meta sin cookies y firmado con el App Secret.
        if request.endpoint == "whatsapp.webhook":
            return None

        cookie_token = request.cookies.get(Config.CSRF_COOKIE_NAME)
        header_token = request.headers.get(Config.CSRF_HEADER_NAME)
        if not cookie_token or not header_token or not secrets.compare_digest(cookie_token, header_token):
            raise ApiError(
                "La sesión expiró o el token de seguridad no es válido. Recarga la página e intenta de nuevo.",
                403,
            )
        return None

    # ------------------------------------------------------------------
    # Una pestaña abierta antes de cambiar de tienda no puede leer ni guardar
    # en la nueva: el navegador envía la tienda que está mostrando.
    # ------------------------------------------------------------------
    @app.before_request
    def reject_stale_store():
        shown = request.headers.get("X-Store-Id")
        if not shown or not request.path.startswith("/api/") or request.path.startswith("/api/auth/"):
            return None
        user = get_current_user()
        if user is None or user.store_id is None or shown == str(user.store_id):
            return None
        raise ApiError(
            "La tienda activa cambió desde que abriste esta página. Recárgala para continuar.",
            409,
            {"store_changed": "Recarga la página."},
        )

    # ------------------------------------------------------------------
    # Evita saltarse el login pidiendo los archivos HTML directamente.
    # ------------------------------------------------------------------
    @app.before_request
    def protect_raw_html():
        if not request.path.startswith("/html/"):
            return None
        if get_current_user() is not None:
            return None
        if request.path.endswith(("/login.html", "/offline.html", "/vitrina.html")):
            return None
        return redirect("/login")

    # ------------------------------------------------------------------
    # Páginas HTML (estructura; la lógica vive en /js)
    # ------------------------------------------------------------------
    def _send_page(filename: str):
        if filename not in PUBLIC_PAGES and get_current_user() is None:
            return redirect("/login")
        response = make_response(send_from_directory(str(FRONTEND_DIR / "html"), filename))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response

    @app.get("/")
    def index():
        return _send_page("home.html")

    @app.get("/login")
    def login_page():
        return _send_page("login.html")

    @app.get("/home")
    def home_page():
        return _send_page("home.html")

    @app.get("/tiendas")
    def stores_page():
        return _send_page("stores.html")

    @app.get("/usuarios")
    def users_page():
        return _send_page("users.html")

    @app.get("/catalogo")
    def catalog_page():
        return _send_page("catalog.html")

    @app.get("/inventario")
    def inventory_page():
        return _send_page("inventory.html")

    @app.get("/compras-usados")
    def used_purchases_page():
        return _send_page("purchases.html")

    @app.get("/fotos-equipos")
    def device_photos_page():
        return _send_page("device_photos.html")

    @app.get("/vitrina/<token>")
    def vitrina_page(token: str):
        # Página pública: el token se valida en la API; aquí solo se sirve el HTML.
        response = _send_page("vitrina.html")
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/media/<path:key>")
    def local_media(key: str):
        # Fotos guardadas en UPLOADS_DIR mientras R2 no estaba configurado.
        actor = get_current_user()
        if actor is None:
            return redirect("/login")
        if not device_photo_service.local_photo_key_allowed(get_db(), actor, key):
            return _send_page("404.html"), 404
        path = photo_storage.local_file(key)
        if not path.is_file():
            return _send_page("404.html"), 404
        response = send_file(path, max_age=0)
        response.headers["Cache-Control"] = "private, max-age=86400"
        return response

    @app.get("/etiquetas")
    def labels_page():
        return _send_page("labels.html")

    @app.get("/ventas")
    def sales_page():
        return _send_page("sales.html")

    @app.get("/ventas/historial")
    def sales_history_page():
        return _send_page("sales_history.html")

    @app.get("/mantenimientos")
    def maintenance_page():
        return _send_page("maintenance.html")

    @app.get("/tecnicos")
    def technicians_page():
        return _send_page("technicians.html")

    @app.get("/prestamos")
    def loans_page():
        return _send_page("loans.html")

    @app.get("/deudas")
    def debts_page():
        return _send_page("debts.html")

    @app.get("/proveedores")
    def suppliers_page():
        return _send_page("suppliers.html")

    @app.get("/garantias")
    def warranties_page():
        return _send_page("warranties.html")

    @app.get("/dashboard")
    def dashboard_page():
        return _send_page("dashboard.html")

    @app.get("/caja")
    def cash_page():
        return _send_page("cash.html")

    @app.get("/reportes")
    def reports_page():
        return _send_page("reports.html")

    @app.get("/ventas/<int:sale_id>/comprobante")
    def sale_receipt(sale_id: int):
        actor = get_current_user()
        if actor is None:
            return redirect("/login")
        payload = sales_service.get_receipt_payload(
            get_db(), actor, sale_id, width_override=query_int("width")
        )
        response = make_response(render_template("receipt.html", **payload))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response

    @app.get("/apartados")
    def layaways_page():
        return _send_page("layaways.html")

    @app.get("/apartados/<int:layaway_id>/recibo")
    def layaway_receipt(layaway_id: int):
        actor = get_current_user()
        if actor is None:
            return redirect("/login")
        payload = layaway_service.get_receipt_payload(
            get_db(), actor, layaway_id, width_override=query_int("width")
        )
        response = make_response(render_template("layaway_receipt.html", **payload))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response

    @app.get("/garantias/<int:claim_id>/ticket")
    def warranty_ticket(claim_id: int):
        actor = get_current_user()
        if actor is None:
            return redirect("/login")
        payload = warranty_service.get_ticket_payload(
            get_db(), actor, claim_id, width_override=query_int("width")
        )
        response = make_response(render_template("warranty_ticket.html", **payload))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response

    @app.get("/ventas/<int:sale_id>/factura.pdf")
    def sale_invoice_pdf(sale_id: int):
        actor = get_current_user()
        if actor is None:
            return redirect("/login")
        payload = sales_service.get_receipt_payload(get_db(), actor, sale_id)
        pdf_bytes = invoice_service.build_sale_invoice(payload)
        response = send_file(
            BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=invoice_service.invoice_filename(payload["sale"]),
            max_age=0,
        )
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response

    @app.get("/mantenimientos/<int:order_id>/factura")
    def maintenance_invoice(order_id: int):
        actor = get_current_user()
        if actor is None:
            return redirect("/login")
        payload = maintenance_service.get_invoice_payload(get_db(), actor, order_id)
        response = make_response(render_template("maintenance_invoice.html", **payload))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response

    @app.get("/configuracion")
    def settings_page():
        return _send_page("settings.html")

    @app.get("/dispositivos")
    def devices_page():
        return _send_page("devices.html")

    @app.get("/dispositivos/prueba")
    def device_test_page():
        return _send_page("device_test.html")

    @app.get("/offline")
    def offline_page():
        response = _send_page("offline.html")
        response.headers["Cache-Control"] = "no-cache"
        return response

    # ------------------------------------------------------------------
    # PWA: manifiesto y service worker con cabeceras explícitas.
    # ------------------------------------------------------------------
    @app.get("/manifest.webmanifest")
    def pwa_manifest():
        response = make_response(
            send_from_directory(
                str(FRONTEND_DIR),
                "manifest.webmanifest",
                mimetype="application/manifest+json",
            )
        )
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/sw.js")
    def service_worker():
        response = make_response(
            send_from_directory(
                str(FRONTEND_DIR), "sw.js", mimetype="application/javascript"
            )
        )
        response.headers["Cache-Control"] = "no-cache"
        response.headers["Service-Worker-Allowed"] = "/"
        return response

    @app.get("/404")
    def not_found_page():
        return _send_page("404.html"), 404

    # ------------------------------------------------------------------
    # Manejo de errores en español
    # ------------------------------------------------------------------
    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        if not request.path.startswith("/api/"):
            if error.status_code == 401:
                return redirect("/login")
            body = (
                "<!DOCTYPE html><html lang=\"es\"><meta charset=\"utf-8\">"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                f"<title>Error {error.status_code}</title>"
                "<body style=\"font-family:system-ui,sans-serif;padding:32px;max-width:640px;margin:auto\">"
                f"<h1>{error.status_code}</h1><p>{html_escape(error.message)}</p>"
                "<p><a href=\"/home\">Volver al inicio</a></p></body></html>"
            )
            return make_response(body, error.status_code, {"Content-Type": "text/html; charset=utf-8"})
        return fail(error.message, error.status_code, error.errors)

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        if request.path.startswith("/api/"):
            messages = {
                400: "Solicitud inválida.",
                401: "Debes iniciar sesión.",
                403: "No tienes permisos para realizar esta acción.",
                404: "El recurso solicitado no existe.",
                405: "Método no permitido.",
                413: "El archivo es demasiado grande.",
                415: "Formato de contenido no soportado.",
            }
            return fail(messages.get(error.code, "Ocurrió un error en la solicitud."), error.code or 500)
        if error.code == 404:
            return _send_page("404.html"), 404
        return error

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(error: IntegrityError):
        if "db" in g:
            try:
                g.db.rollback()
            except Exception:
                pass
        app.logger.warning("Conflicto de integridad: %s", getattr(error, "orig", error))
        pgcode = getattr(getattr(error, "orig", None), "pgcode", None)
        messages = {
            "23505": "Ya existe un registro con esos datos.",
            "23503": "El registro está en uso o relacionado con otros datos.",
            "23514": "Los datos no cumplen una regla de validación.",
            "23502": "Falta un dato obligatorio.",
        }
        message = messages.get(
            pgcode, "No se pudo guardar por un conflicto con los datos existentes."
        )
        if request.path.startswith("/api/"):
            return fail(message, 409)
        return make_response(
            f"<h1>Conflicto</h1><p>{html_escape(message)}</p>",
            409,
            {"Content-Type": "text/html; charset=utf-8"},
        )

    @app.errorhandler(OperationalError)
    @app.errorhandler(PoolTimeoutError)
    def handle_database_error(error: OperationalError | PoolTimeoutError):
        if "db" in g:
            try:
                g.db.rollback()
            except Exception:
                pass
        original = getattr(error, "orig", error)
        pgcode = getattr(original, "pgcode", None)
        app.logger.warning(
            "Fallo de PostgreSQL en %s %s (tipo=%s, SQLSTATE=%s)",
            request.method,
            request.endpoint,
            type(original).__name__,
            pgcode,
        )
        message = "El servicio de base de datos no está disponible."
        if isinstance(error, PoolTimeoutError) or pgcode in {"55P03", "57014"}:
            message = "La base de datos tardó demasiado en responder."
        if request.method in SAFE_METHODS:
            message += " Intenta de nuevo en unos momentos."
        else:
            message += " Verifica si se guardó la operación antes de repetirla."
        if request.path.startswith("/api/"):
            return fail(message, 503)
        return make_response(
            f"<h1>Servicio no disponible</h1><p>{html_escape(message)}</p>",
            503,
            {"Content-Type": "text/html; charset=utf-8"},
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        app.logger.exception("Error no controlado: %s", error)
        if "db" in g:
            try:
                g.db.rollback()
            except Exception:
                pass
        if request.path.startswith("/api/"):
            return fail(
                "Ocurrió un error interno. Revisa la consola del servidor para más detalles.",
                500,
            )
        return make_response(
            "<h1>Error interno</h1><p>Revisa la consola del servidor.</p>",
            500,
            {"Content-Type": "text/html; charset=utf-8"},
        )

    # ------------------------------------------------------------------
    # Cabeceras de seguridad
    # ------------------------------------------------------------------
    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(self), microphone=(), geolocation=(), payment=()",
        )
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            f"img-src 'self' data: blob:{(' ' + photo_storage.public_origin()) if photo_storage.public_origin() else ''}; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none'; "
            "worker-src 'self'; "
            "manifest-src 'self'",
        )
        if Config.COOKIE_SECURE:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        # Los datos de la API nunca deben reutilizarse desde caché: la
        # configuración de etiquetas y el inventario cambian en caliente.
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=Config.DEBUG)
