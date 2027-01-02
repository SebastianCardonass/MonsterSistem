"""Registro de blueprints de la API."""

from __future__ import annotations

from .alerts import alerts_bp
from .auth import auth_bp
from .cash import cash_bp
from .catalog import catalog_bp
from .capital import capital_bp
from .dashboard import dashboard_bp
from .debts import debts_bp
from .device_catalog import device_catalog_bp
from .device_photos import device_photos_bp
from .devices import devices_bp
from .health import health_bp
from .inventory import inventory_bp
from .labels import labels_bp
from .layaways import layaways_bp
from .loans import loans_bp
from .maintenance import maintenance_bp, repair_types_bp, technicians_bp
from .purchases import people_bp, purchases_bp
from .reports import reports_bp
from .sales import sales_bp
from .settings import settings_bp
from .stores import stores_bp
from .telegram import telegram_bp
from .users import users_bp
from .vitrina import vitrina_bp
from .warranties import warranties_bp
from .whatsapp import whatsapp_bp


def register_blueprints(app) -> None:
    app.register_blueprint(auth_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(stores_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(device_catalog_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(capital_bp)
    app.register_blueprint(people_bp)
    app.register_blueprint(purchases_bp)
    app.register_blueprint(labels_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(layaways_bp)
    app.register_blueprint(maintenance_bp)
    app.register_blueprint(technicians_bp)
    app.register_blueprint(repair_types_bp)
    app.register_blueprint(loans_bp)
    app.register_blueprint(debts_bp)
    app.register_blueprint(warranties_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(cash_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(devices_bp)
    app.register_blueprint(device_photos_bp)
    app.register_blueprint(vitrina_bp)
    app.register_blueprint(telegram_bp)
    app.register_blueprint(whatsapp_bp)
