"""
Modelos SQLAlchemy 2.x que reflejan backend/db/schema.sql.

No se declaran relaciones ORM para mantener las consultas explícitas y
predecibles. Las llaves foráneas y restricciones viven en PostgreSQL.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Computed,
    Date,
    DateTime,
    Identity,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def _id() -> Column:
    return Column(BigInteger, Identity(always=True), primary_key=True)


def _created_at() -> Column:
    return Column(DateTime(timezone=True), nullable=False, server_default=func.now())


def _updated_at() -> Column:
    return Column(DateTime(timezone=True), nullable=False, server_default=func.now())


def _deleted_at() -> Column:
    return Column(DateTime(timezone=True), nullable=True)


class Store(Base):
    __tablename__ = "stores"

    id = _id()
    name = Column(String(120), nullable=False)
    code = Column(String(10), nullable=False)
    address = Column(String(200))
    phone = Column(String(30))
    email = Column(String(150))
    timezone = Column(String(60), nullable=False, server_default="America/Bogota")
    is_active = Column(Boolean, nullable=False, server_default="true")
    # Lo activa el superadministrador: la tienda monta inventario sin gasto.
    inventory_without_expense = Column(
        Boolean, nullable=False, server_default="false", default=False
    )
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class User(Base):
    __tablename__ = "users"

    id = _id()
    # Tienda principal, la que está guardada en la base.
    home_store_id = Column("store_id", BigInteger)
    full_name = Column(String(150), nullable=False)
    email = Column(String(150), nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(String(25), nullable=False)
    phone = Column(String(30))
    is_active = Column(Boolean, nullable=False, server_default="true")
    can_personal_expenses = Column(Boolean, nullable=False, server_default="false")
    # Lo asigna el superadministrador; solo aplica a administradores.
    can_delete_devices = Column(Boolean, nullable=False, server_default="false", default=False)
    last_login_at = Column(DateTime(timezone=True))
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()

    # Tienda en la que trabaja ahora un administrador con varias tiendas. Vive
    # solo en memoria: la sesión la guarda en su JWT (ver utils/store_access.py).
    _active_store_id = None

    @hybrid_property
    def store_id(self):
        """Tienda activa. En consultas SQL es la tienda principal."""
        return self._active_store_id or self.home_store_id

    @store_id.inplace.setter
    def _store_id_setter(self, value):
        self.home_store_id = value

    @store_id.inplace.expression
    @classmethod
    def _store_id_expression(cls):
        return cls.home_store_id


class UserStore(Base):
    """Tienda adicional de un administrador."""

    __tablename__ = "user_stores"

    user_id = Column(BigInteger, primary_key=True, autoincrement=False)
    store_id = Column(BigInteger, primary_key=True, autoincrement=False)
    created_at = _created_at()


class Person(Base):
    __tablename__ = "people"

    id = _id()
    # Tienda dueña del cliente. NULL = proveedor compartido entre tiendas.
    store_id = Column(BigInteger)
    document_type = Column(String(5), nullable=False, server_default="CC")
    document_number = Column(String(20), nullable=False)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(150))
    phone = Column(String(30))
    address = Column(String(200))
    notes = Column(Text)
    is_supplier = Column(Boolean, nullable=False, server_default="false")
    is_customer = Column(Boolean, nullable=False, server_default="true")
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class Category(Base):
    __tablename__ = "categories"

    id = _id()
    name = Column(String(100), nullable=False)
    description = Column(Text)
    control_type = Column(String(20), nullable=False)
    allows_used = Column(Boolean, nullable=False, server_default="false")
    has_battery = Column(Boolean, nullable=False, server_default="false")
    has_memory = Column(Boolean, nullable=False, server_default="false")
    is_active = Column(Boolean, nullable=False, server_default="true")
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class CatalogProduct(Base):
    __tablename__ = "catalog_products"

    id = _id()
    category_id = Column(BigInteger, nullable=False)
    name = Column(String(150), nullable=False)
    brand = Column(String(80))
    sku = Column(String(60), nullable=False)
    barcode = Column(String(60), nullable=False)
    suggested_price = Column(Numeric(12, 2), nullable=False, server_default="0")
    cost = Column(Numeric(12, 2), nullable=False, server_default="0")
    attributes = Column(JSONB, nullable=False, server_default="{}")
    is_active = Column(Boolean, nullable=False, server_default="true")
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class Device(Base):
    __tablename__ = "devices"

    id = _id()
    imei = Column(String(15), nullable=False)
    category_id = Column(BigInteger, nullable=False)
    brand = Column(String(80), nullable=False)
    model = Column(String(120), nullable=False)
    color = Column(String(60))
    memory_gb = Column(Integer)
    battery_percent = Column(Integer)
    condition = Column(String(20), nullable=False)
    observations = Column(Text)
    purchase_price = Column(Numeric(12, 2), nullable=False, server_default="0")
    sale_price = Column(Numeric(12, 2), nullable=False, server_default="0")
    store_id = Column(BigInteger, nullable=False)
    status = Column(String(20), nullable=False, server_default="en_stock")
    repair_pending = Column(Boolean, nullable=False, server_default="false")
    repair_type_id = Column(BigInteger)
    sim_type = Column(String(10))
    debt_pending = Column(Boolean, nullable=False, server_default="false")
    # Inventario montado sin gasto: su costo no se descuenta del plante.
    skip_expense = Column(Boolean, nullable=False, server_default="false", default=False)
    # Costo de compra sin definir: queda en 0 hasta que se registre.
    cost_pending = Column(Boolean, nullable=False, server_default="false", default=False)
    # Parte de purchase_price que viene de mantenimientos ya descontados.
    repair_cost = Column(Numeric(12, 2), nullable=False, server_default="0")
    supplier_id = Column(BigInteger)
    supplier_name = Column(String(150))
    sku = Column(String(60))
    barcode = Column(String(60))
    serial_number = Column(String(120))
    processor = Column(String(120))
    ram_gb = Column(Integer)
    storage_gb = Column(Integer)
    screen_inches = Column(Numeric(4, 1))
    photos_requested_at = Column(DateTime(timezone=True))
    warnings = Column(ARRAY(Text), nullable=False, server_default="{}", default=list)
    created_by = Column(BigInteger)
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()
    deleted_by = Column(BigInteger)
    delete_reason = Column(Text)
    # El equipo existió y se perdió: su costo sigue descontado del plante.
    delete_keeps_expense = Column(Boolean, nullable=False, server_default="false", default=False)


class DevicePhoto(Base):
    __tablename__ = "device_photos"

    id = _id()
    device_id = Column(BigInteger, nullable=False)
    store_id = Column(BigInteger, nullable=False)
    object_key = Column(String(200), nullable=False)
    url = Column(Text, nullable=False)
    content_type = Column(String(40), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    uploaded_by = Column(BigInteger)
    created_at = _created_at()
    deleted_at = _deleted_at()


class VitrinaLink(Base):
    __tablename__ = "vitrina_links"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    token = Column(String(64), nullable=False)
    label = Column(String(80))
    created_by = Column(BigInteger)
    created_at = _created_at()
    revoked_at = Column(DateTime(timezone=True))
    last_viewed_at = Column(DateTime(timezone=True))
    view_count = Column(Integer, nullable=False, server_default="0")


class TelegramLink(Base):
    __tablename__ = "telegram_links"

    id = _id()
    user_id = Column(BigInteger, nullable=False)
    chat_id = Column(BigInteger)
    telegram_username = Column(String(64))
    link_code = Column(String(40))
    code_expires_at = Column(DateTime(timezone=True))
    linked_at = Column(DateTime(timezone=True))
    created_at = _created_at()
    updated_at = _updated_at()


class TelegramUpdate(Base):
    __tablename__ = "telegram_updates"

    update_id = Column(BigInteger, primary_key=True, autoincrement=False)
    created_at = _created_at()


class WhatsappLink(Base):
    __tablename__ = "whatsapp_links"

    id = _id()
    user_id = Column(BigInteger, nullable=False)
    wa_user_id = Column(String(160))
    phone = Column(String(20))
    link_code = Column(String(40))
    code_expires_at = Column(DateTime(timezone=True))
    linked_at = Column(DateTime(timezone=True))
    created_at = _created_at()
    updated_at = _updated_at()


class WhatsappMessage(Base):
    __tablename__ = "whatsapp_messages"

    message_id = Column(String(255), primary_key=True)
    created_at = _created_at()


class Setting(Base):
    __tablename__ = "settings"

    id = _id()
    store_id = Column(BigInteger)
    key = Column(String(80), nullable=False)
    value = Column(Text, nullable=False)
    description = Column(Text)
    created_at = _created_at()
    updated_at = _updated_at()


class InvoiceSequence(Base):
    __tablename__ = "invoice_sequences"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    prefix = Column(String(10), nullable=False)
    next_number = Column(BigInteger, nullable=False, server_default="1")
    updated_at = _updated_at()


class StockLevel(Base):
    __tablename__ = "stock_levels"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    catalog_product_id = Column(BigInteger, nullable=False)
    quantity = Column(Integer, nullable=False, server_default="0")
    min_quantity = Column(Integer, nullable=False, server_default="0")
    updated_at = _updated_at()

    __table_args__ = (UniqueConstraint("store_id", "catalog_product_id", name="stock_levels_unique"),)


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    catalog_product_id = Column(BigInteger, nullable=False)
    movement_type = Column(String(20), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_cost = Column(Numeric(12, 2))
    reason = Column(Text)
    reference_type = Column(String(30))
    reference_id = Column(BigInteger)
    user_id = Column(BigInteger)
    created_at = _created_at()


class Purchase(Base):
    __tablename__ = "purchases"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    purchase_type = Column(String(20), nullable=False)
    person_id = Column(BigInteger)
    user_id = Column(BigInteger, nullable=False)
    total = Column(Numeric(12, 2), nullable=False, server_default="0")
    payment_method = Column(String(20), nullable=False, server_default="efectivo")
    notes = Column(Text)
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class PurchaseItem(Base):
    __tablename__ = "purchase_items"

    id = _id()
    purchase_id = Column(BigInteger, nullable=False)
    device_id = Column(BigInteger)
    catalog_product_id = Column(BigInteger)
    description = Column(String(200), nullable=False)
    quantity = Column(Integer, nullable=False, server_default="1")
    unit_cost = Column(Numeric(12, 2), nullable=False, server_default="0")
    subtotal = Column(Numeric(12, 2), nullable=False, server_default="0")


class Sale(Base):
    __tablename__ = "sales"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    person_id = Column(BigInteger)
    receipt_number = Column(String(30), nullable=False)
    sequence_number = Column(BigInteger, nullable=False)
    subtotal = Column(Numeric(12, 2), nullable=False, server_default="0")
    discount = Column(Numeric(12, 2), nullable=False, server_default="0")
    total = Column(Numeric(12, 2), nullable=False, server_default="0")
    payment_method = Column(String(20), nullable=False)
    payment_breakdown = Column(JSONB, nullable=False, server_default="{}")
    talonario_number = Column(String(30))
    gift_total = Column(Numeric(12, 2), nullable=False, server_default="0")
    debt_pending_total = Column(Numeric(12, 2), nullable=False, server_default="0")
    trade_in_total = Column(Numeric(12, 2), nullable=False, server_default="0")
    trade_in_purchase_id = Column(BigInteger)
    layaway_id = Column(BigInteger)
    deposit_total = Column(Numeric(12, 2), nullable=False, server_default="0")
    status = Column(String(20), nullable=False, server_default="completada")
    cancellation_reason = Column(Text)
    cancelled_by = Column(BigInteger)
    cancelled_at = Column(DateTime(timezone=True))
    notes = Column(Text)
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class SaleItem(Base):
    __tablename__ = "sale_items"

    id = _id()
    sale_id = Column(BigInteger, nullable=False)
    device_id = Column(BigInteger)
    catalog_product_id = Column(BigInteger)
    description = Column(String(200), nullable=False)
    quantity = Column(Integer, nullable=False, server_default="1")
    unit_price = Column(Numeric(12, 2), nullable=False, server_default="0")
    discount = Column(Numeric(12, 2), nullable=False, server_default="0")
    line_total = Column(Numeric(12, 2), nullable=False, server_default="0")
    is_gift = Column(Boolean, nullable=False, server_default="false")
    gift_value = Column(Numeric(12, 2), nullable=False, server_default="0")
    gift_deduction = Column(Numeric(12, 2), nullable=False, server_default="0")
    debt_pending = Column(Boolean, nullable=False, server_default="false")


class Technician(Base):
    __tablename__ = "technicians"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    name = Column(String(150), nullable=False)
    phone = Column(String(30))
    is_active = Column(Boolean, nullable=False, server_default="true")
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class RepairType(Base):
    __tablename__ = "repair_types"

    id = _id()
    name = Column(String(150), nullable=False)
    default_hours = Column(Numeric(5, 2), nullable=False, server_default="24")
    description = Column(Text)
    is_active = Column(Boolean, nullable=False, server_default="true")
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class MaintenanceOrder(Base):
    __tablename__ = "maintenance_orders"

    id = _id()
    device_id = Column(BigInteger)
    store_id = Column(BigInteger, nullable=False)
    technician_id = Column(BigInteger, nullable=False)
    repair_type_id = Column(BigInteger, nullable=False)
    comment = Column(Text)
    estimated_hours = Column(Numeric(6, 2), nullable=False)
    sent_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    due_at = Column(DateTime(timezone=True), nullable=False)
    returned_at = Column(DateTime(timezone=True))
    cost = Column(Numeric(12, 2), nullable=False, server_default="0")
    notes = Column(Text)
    status = Column(String(20), nullable=False, server_default="en_servicio")
    contacted_at = Column(DateTime(timezone=True))
    contact_note = Column(Text)
    postponed_until = Column(DateTime(timezone=True))
    is_external = Column(Boolean, nullable=False, server_default="false")
    customer_name = Column(String(150))
    customer_phone = Column(String(30))
    customer_document = Column(String(30))
    external_brand = Column(String(80))
    external_model = Column(String(120))
    external_color = Column(String(60))
    external_serial = Column(String(120))
    serial_kind = Column(String(20), nullable=False, server_default="imei")
    customer_charge = Column(Numeric(12, 2), nullable=False, server_default="0")
    payment_method = Column(String(20))
    cash_movement_id = Column(BigInteger)
    cost_source = Column(String(10))
    cost_movement_id = Column(BigInteger)
    warranty_intake = Column(Boolean, nullable=False, server_default="false")
    added_to_inventory = Column(Boolean, nullable=False, server_default="false")
    created_by = Column(BigInteger, nullable=False)
    created_at = _created_at()
    updated_at = _updated_at()


class Loan(Base):
    __tablename__ = "loans"

    id = _id()
    loan_type = Column(String(20), nullable=False)
    origin_store_id = Column(BigInteger, nullable=False)
    destination_store_id = Column(BigInteger)
    person_id = Column(BigInteger)
    status = Column(String(25), nullable=False, server_default="pendiente_recepcion")
    loan_date = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    due_date = Column(DateTime(timezone=True))
    term_days = Column(Integer)
    total = Column(Numeric(12, 2), nullable=False, server_default="0")
    paid_at = Column(DateTime(timezone=True))
    payment_method = Column(String(20))
    payment_breakdown = Column(JSONB, nullable=False, server_default="{}")
    sale_id = Column(BigInteger)
    confirmed_by = Column(BigInteger)
    confirmed_at = Column(DateTime(timezone=True))
    returned_at = Column(DateTime(timezone=True))
    requested_by = Column(BigInteger, nullable=False)
    notes = Column(Text)
    created_at = _created_at()
    updated_at = _updated_at()


class LoanItem(Base):
    __tablename__ = "loan_items"

    id = _id()
    loan_id = Column(BigInteger, nullable=False)
    device_id = Column(BigInteger)
    catalog_product_id = Column(BigInteger)
    quantity = Column(Integer, nullable=False, server_default="1")
    unit_price = Column(Numeric(12, 2), nullable=False, server_default="0")
    unit_cost = Column(Numeric(12, 2), nullable=False, server_default="0")
    settlement_status = Column(String(20), nullable=False, server_default="no_aplica")
    sale_id = Column(BigInteger)
    notes = Column(Text)


class DeviceEvent(Base):
    __tablename__ = "device_events"

    id = _id()
    device_id = Column(BigInteger, nullable=False)
    store_id = Column(BigInteger)
    user_id = Column(BigInteger)
    person_id = Column(BigInteger)
    event_type = Column(String(30), nullable=False)
    description = Column(Text, nullable=False)
    purchase_id = Column(BigInteger)
    sale_id = Column(BigInteger)
    maintenance_order_id = Column(BigInteger)
    loan_id = Column(BigInteger)
    event_metadata = Column("metadata", JSONB, nullable=False, server_default="{}")
    created_at = _created_at()


class CashOpening(Base):
    __tablename__ = "cash_openings"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    business_date = Column(Date, nullable=False)
    opening_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    notes = Column(Text)
    opened_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at = _created_at()


class CashClosing(Base):
    __tablename__ = "cash_closings"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    business_date = Column(Date, nullable=False)
    opening_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    sales_cash = Column(Numeric(12, 2), nullable=False, server_default="0")
    sales_transfer = Column(Numeric(12, 2), nullable=False, server_default="0")
    sales_card = Column(Numeric(12, 2), nullable=False, server_default="0")
    sales_mixed = Column(Numeric(12, 2), nullable=False, server_default="0")
    sales_total = Column(Numeric(12, 2), nullable=False, server_default="0")
    other_income = Column(Numeric(12, 2), nullable=False, server_default="0")
    expenses = Column(Numeric(12, 2), nullable=False, server_default="0")
    expected_cash = Column(Numeric(12, 2), nullable=False, server_default="0")
    counted_cash = Column(Numeric(12, 2), nullable=False, server_default="0")
    difference = Column(Numeric(12, 2), Computed("counted_cash - expected_cash", persisted=True))
    notes = Column(Text)
    status = Column(String(20), nullable=False, server_default="cerrada")
    reopened_by = Column(BigInteger)
    reopened_at = Column(DateTime(timezone=True))
    reopen_reason = Column(Text)
    closed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at = _created_at()
    updated_at = _updated_at()


class CashMovement(Base):
    __tablename__ = "cash_movements"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    business_date = Column(Date, nullable=False)
    movement_type = Column(String(20), nullable=False)
    concept = Column(String(200), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    payment_method = Column(String(20), nullable=False, server_default="efectivo")
    reference_type = Column(String(30))
    reference_id = Column(BigInteger)
    created_at = _created_at()


class Debt(Base):
    __tablename__ = "debts"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    device_id = Column(BigInteger)
    catalog_product_id = Column(BigInteger)
    purchase_id = Column(BigInteger)
    creditor_person_id = Column(BigInteger)
    creditor_name = Column(String(150), nullable=False)
    description = Column(String(200), nullable=False)
    total_amount = Column(Numeric(12, 2), nullable=False)
    paid_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    balance = Column(
        Numeric(12, 2),
        Computed("total_amount - paid_amount", persisted=True),
    )
    due_date = Column(Date)
    notes = Column(Text)
    created_by = Column(BigInteger)
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class DebtPayment(Base):
    __tablename__ = "debt_payments"

    id = _id()
    debt_id = Column(BigInteger, nullable=False)
    store_id = Column(BigInteger, nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    payment_method = Column(String(20), nullable=False, server_default="efectivo")
    notes = Column(Text)
    cash_movement_id = Column(BigInteger)
    user_id = Column(BigInteger, nullable=False)
    created_at = _created_at()


class StoreCapital(Base):
    """Plante de trabajo fijado por el administrador para una tienda."""

    __tablename__ = "store_capital"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    capital_type = Column(String(20), nullable=False, server_default="equipos")
    base_amount = Column(Numeric(12, 2), nullable=False)
    fixed_by = Column(BigInteger)
    fixed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    notes = Column(Text)
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class CapitalMovement(Base):
    __tablename__ = "capital_movements"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    capital_type = Column(String(20), nullable=False, server_default="equipos")
    movement_type = Column(String(20), nullable=False)
    concept = Column(String(200), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    reference_type = Column(String(30))
    reference_id = Column(BigInteger)
    user_id = Column(BigInteger, nullable=False)
    created_at = _created_at()


class PersonalExpense(Base):
    __tablename__ = "personal_expenses"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    description = Column(String(200), nullable=False)
    observation = Column(Text)
    amount = Column(Numeric(12, 2), nullable=False)
    expense_date = Column(Date, nullable=False, server_default=func.current_date())
    affects_plante = Column(Boolean, nullable=False, server_default="false")
    capital_type = Column(String(20), nullable=False, server_default="equipos")
    cash_movement_id = Column(BigInteger)
    expense_type = Column(String(20), nullable=False, server_default="gasto")
    creditor_name = Column(String(150))
    paid_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    due_date = Column(Date)
    status = Column(String(20), nullable=False, server_default="pendiente")
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class PersonalExpensePayment(Base):
    __tablename__ = "personal_expense_payments"

    id = _id()
    expense_id = Column(BigInteger, nullable=False)
    store_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    payment_method = Column(String(20), nullable=False, server_default="efectivo")
    payment_date = Column(Date, nullable=False, server_default=func.current_date())
    notes = Column(Text)
    created_at = _created_at()


class DebtClosing(Base):
    __tablename__ = "debt_closings"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    business_date = Column(Date, nullable=False)
    total_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    paid_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    pending_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    notes = Column(Text)
    status = Column(String(20), nullable=False, server_default="cuadrada")
    closed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at = _created_at()
    updated_at = _updated_at()


class CodeSequence(Base):
    __tablename__ = "code_sequences"

    code_type = Column(String(20), primary_key=True)
    next_number = Column(BigInteger, nullable=False, server_default="1")
    updated_at = _updated_at()


class DeviceCatalogOption(Base):
    __tablename__ = "device_catalog_options"

    id = _id()
    kind = Column(String(20), nullable=False, server_default="laptop")
    option_type = Column(String(20), nullable=False)
    brand = Column(String(80))
    name = Column(String(120), nullable=False)
    is_active = Column(Boolean, nullable=False, server_default="true")
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class WarrantyClaim(Base):
    __tablename__ = "warranty_claims"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    claim_number = Column(String(30), nullable=False)
    sale_id = Column(BigInteger)
    sale_item_id = Column(BigInteger)
    device_id = Column(BigInteger, nullable=False)
    person_id = Column(BigInteger)
    customer_name = Column(String(150), nullable=False)
    reported_fault = Column(String(300), nullable=False)
    repair_type_id = Column(BigInteger)
    is_pre_system = Column(Boolean, nullable=False, server_default="false")
    status = Column(String(20), nullable=False, server_default="recibida")
    outcome = Column(String(20))
    replacement_device_id = Column(BigInteger)
    credit_value = Column(Numeric(12, 2), nullable=False, server_default="0")
    exchange_value = Column(Numeric(12, 2), nullable=False, server_default="0")
    difference = Column(
        Numeric(12, 2),
        Computed("GREATEST(exchange_value - credit_value, 0)", persisted=True),
    )
    payment_method = Column(String(20))
    payment_breakdown = Column(JSONB, nullable=False, server_default="{}")
    cash_movement_id = Column(BigInteger)
    warranty_days = Column(Integer, nullable=False, server_default="365")
    warranty_expires_on = Column(Date)
    notes = Column(Text)
    received_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    resolved_at = Column(DateTime(timezone=True))
    closed_at = Column(DateTime(timezone=True))
    # Cobro al cliente por daño atribuible a su uso (aparte de la diferencia).
    charge_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    charge_reason = Column(String(300))
    charge_payment_method = Column(String(20))
    charge_payment_breakdown = Column(JSONB, nullable=False, server_default="{}")
    charged_at = Column(DateTime(timezone=True))
    charged_by = Column(BigInteger)
    # Quién responde por el daño y, si es el local, de dónde salió el arreglo.
    responsible = Column(String(12))
    local_cost = Column(Numeric(12, 2), nullable=False, server_default="0")
    local_cost_source = Column(String(10))
    local_cost_at = Column(DateTime(timezone=True))
    local_cost_by = Column(BigInteger)
    created_by = Column(BigInteger, nullable=False)
    created_at = _created_at()
    updated_at = _updated_at()
    deleted_at = _deleted_at()


class Layaway(Base):
    """Equipo apartado con un abono durante una semana."""

    __tablename__ = "layaways"

    id = _id()
    store_id = Column(BigInteger, nullable=False)
    device_id = Column(BigInteger, nullable=False)
    person_id = Column(BigInteger, nullable=False)
    agreed_price = Column(Numeric(12, 2), nullable=False)
    deposit_amount = Column(Numeric(12, 2), nullable=False)
    payment_method = Column(String(20), nullable=False)
    payment_breakdown = Column(JSONB, nullable=False, server_default="{}")
    trade_in_description = Column(String(200))
    trade_in_value = Column(Numeric(12, 2), nullable=False, server_default="0")
    notes = Column(Text)
    status = Column(String(20), nullable=False, server_default="activo")
    expires_at = Column(DateTime(timezone=True), nullable=False)
    sale_id = Column(BigInteger)
    closed_at = Column(DateTime(timezone=True))
    closed_by = Column(BigInteger)
    close_reason = Column(String(300))
    created_by = Column(BigInteger, nullable=False)
    created_at = _created_at()
    updated_at = _updated_at()


class AlertState(Base):
    __tablename__ = "alerts_state"

    id = _id()
    user_id = Column(BigInteger, nullable=False)
    alert_type = Column(String(30), nullable=False)
    alert_key = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False, server_default="pendiente")
    note = Column(Text)
    postponed_until = Column(DateTime(timezone=True))
    created_at = _created_at()
    updated_at = _updated_at()


class UserDevice(Base):
    __tablename__ = "user_devices"

    id = _id()
    user_id = Column(BigInteger, nullable=False)
    device_type = Column(String(20), nullable=False)
    display_name = Column(String(120), nullable=False)
    connection_type = Column(String(20), nullable=False)
    device_key = Column(String(200), nullable=False)
    vendor_id = Column(Integer)
    product_id = Column(Integer)
    serial_number = Column(String(120))
    device_metadata = Column("metadata", JSONB, nullable=False, server_default="{}")
    last_connected_at = Column(DateTime(timezone=True))
    last_tested_at = Column(DateTime(timezone=True))
    created_at = _created_at()
    updated_at = _updated_at()


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = _id()
    user_id = Column(BigInteger)
    store_id = Column(BigInteger)
    action = Column(String(60), nullable=False)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(BigInteger)
    details = Column(JSONB, nullable=False, server_default="{}")
    ip_address = Column(String(45))
    created_at = _created_at()
