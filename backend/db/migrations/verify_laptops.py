"""Verificación de portátiles (punto 11).

Cubre: la categoría Portátiles existe y se maneja como equipo (código LAP- en vez
de IMEI), la ficha técnica (procesador, RAM, almacenamiento, pulgadas y serial del
fabricante) se guarda y se devuelve en la API, la búsqueda la encuentra y las
marcas y modelos se pueden editar desde el sistema.

Rollback total: nada se persiste.
"""

import random
import re
from datetime import date

from sqlalchemy import select

from app import create_app
from database import get_session_factory
from models import Category, Store, User
from services import device_catalog_service, inventory_service, purchase_service
from services.device_identity import category_kind, serial_label
from utils.errors import ApiError

db = get_session_factory()()
errors = []
TAG = date.today().strftime("%m%d") + "QA"


def check(name, cond):
    print(("OK   " if cond else "FAIL ") + name)
    if not cond:
        errors.append(name)


def expect_error(name, fn, status):
    try:
        fn()
    except ApiError as exc:
        check(name + " (HTTP " + str(status) + ")", exc.status_code == status)
        return
    except Exception as exc:  # noqa: BLE001
        print("FAIL " + name + " -> " + type(exc).__name__ + ": " + str(exc))
        errors.append(name)
        return
    print("FAIL " + name + " -> no levantó error")
    errors.append(name)


_app = create_app()
_ctx = _app.test_request_context()
_ctx.push()

try:
    SUPER = db.scalars(select(User).where(User.role == "superadministrador")).first()
    store = db.scalars(
        select(Store).where(Store.deleted_at.is_(None)).order_by(Store.id)
    ).first()
    laptop_cat = None
    for cat in db.scalars(select(Category).where(Category.deleted_at.is_(None))):
        if category_kind(cat) == "laptop" and cat.control_type == "serializado":
            laptop_cat = cat
            break
    if SUPER is None or store is None or laptop_cat is None:
        raise SystemExit("Faltan datos base (superadministrador, tienda o categoría Portátiles).")

    check("la categoría de portátiles es la creada por el sistema", bool(laptop_cat.name))
    check("el portátil pertenece a la categoría 'laptop'", category_kind(laptop_cat) == "laptop")

    # ------------------------------------------------- catálogo editable (API)
    catalog = device_catalog_service.list_options(db, kind="laptop")
    check("el catálogo lista marcas", len(catalog["brands"]) > 0)
    check("el catálogo lista modelos", len(catalog["models"]) > 0)
    check("las marcas traen option_type", catalog["brands"][0]["option_type"] == "brand")
    check("los modelos traen su marca", bool(catalog["models"][0]["brand"]))

    brand_name = "QA Marca " + TAG
    brand = device_catalog_service.create_option(
        db, SUPER, {"kind": "laptop", "option_type": "brand", "name": brand_name}
    )
    check("se crea una marca nueva", brand["name"] == brand_name)
    check("la marca queda activa", brand["is_active"] is True)
    expect_error(
        "rechaza una marca duplicada",
        lambda: device_catalog_service.create_option(
            db, SUPER, {"kind": "laptop", "option_type": "brand", "name": brand_name.lower()}
        ),
        409,
    )
    expect_error(
        "exige marca para un modelo",
        lambda: device_catalog_service.create_option(
            db, SUPER, {"kind": "laptop", "option_type": "model", "name": "QA Modelo"}
        ),
        422,
    )
    expect_error(
        "rechaza un tipo de opción inválido",
        lambda: device_catalog_service.create_option(
            db, SUPER, {"kind": "laptop", "option_type": "color", "name": "Gris"}
        ),
        422,
    )

    model_name = "QA Modelo " + TAG
    model = device_catalog_service.create_option(
        db,
        SUPER,
        {"kind": "laptop", "option_type": "model", "brand": brand_name, "name": model_name},
    )
    check("se crea un modelo bajo su marca", model["brand"] == brand_name)
    scoped = device_catalog_service.list_options(db, kind="laptop", brand=brand_name)
    check("el filtro por marca deja solo esa marca", len(scoped["brands"]) == 1)
    check("el filtro por marca lista el modelo", len(scoped["models"]) == 1)
    check(
        "el modelo aparece bajo la marca correcta",
        scoped["models"][0]["name"] == model_name,
    )

    renamed = device_catalog_service.update_option(
        db, SUPER, model["id"], {"name": model_name + " Pro"}
    )
    check("el modelo se renombra", renamed["name"] == model_name + " Pro")
    off = device_catalog_service.update_option(
        db, SUPER, model["id"], {"is_active": False}
    )
    check("el modelo se desactiva", off["is_active"] is False)
    active_only = device_catalog_service.list_options(db, kind="laptop", brand=brand_name)
    check(
        "un modelo inactivo no aparece en el formulario",
        all(row["id"] != model["id"] for row in active_only["models"]),
    )
    with_inactive = device_catalog_service.list_options(
        db, kind="laptop", brand=brand_name, include_inactive=True
    )
    check(
        "el modelo inactivo se ve con inactivos",
        any(row["id"] == model["id"] for row in with_inactive["options"]),
    )
    device_catalog_service.update_option(db, SUPER, model["id"], {"is_active": True})
    device_catalog_service.delete_option(db, SUPER, model["id"])
    after_delete = device_catalog_service.list_options(db, kind="laptop", brand=brand_name)
    check("eliminar el modelo lo saca del catálogo", not after_delete["models"])

    # ---------------------------------------------------- equipo portátil nuevo
    serial_number = "SN" + TAG + "4471"
    device = inventory_service.create_device(
        db,
        SUPER,
        {
            "store_id": store.id,
            "category_id": laptop_cat.id,
            "brand": brand_name,
            "model": model_name,
            "color": "Gris espacial",
            "purchase_price": 2400000,
            "sale_price": 3100000,
            "condition": "nuevo",
            "serial_number": serial_number,
            "processor": "Intel Core i7 13ª gen",
            "ram_gb": 16,
            "storage_gb": 512,
            "screen_inches": 15.6,
            "sim_type": "fisica",
        },
    )
    check("el portátil se identifica con un código LAP-", bool(re.match(r"^LAP-\d{6}$", device["imei"])))
    check("la etiqueta del identificador es Código", serial_label(device["imei"]) == "Código")
    check("el portátil entra como equipo del inventario", device["status"] == "en_stock")
    check("guarda el serial del fabricante", device["serial_number"] == serial_number)
    check("guarda el procesador", device["processor"] == "Intel Core i7 13ª gen")
    check("guarda la RAM", device["ram_gb"] == 16)
    check("guarda el almacenamiento", device["storage_gb"] == 512)
    check("guarda las pulgadas", float(device["screen_inches"]) == 15.6)
    check("el portátil no usa SIM", device["sim_type"] is None)
    check("genera SKU propio", bool(device["sku"]))
    check("genera código de barras propio", bool(device["barcode"]))

    second = inventory_service.create_device(
        db,
        SUPER,
        {
            "store_id": store.id,
            "category_id": laptop_cat.id,
            "brand": brand_name,
            "model": model_name,
            "purchase_price": 1800000,
            "sale_price": 2400000,
            "condition": "nuevo",
        },
    )
    check("el segundo portátil recibe otro código", second["imei"] != device["imei"])
    check("el código sigue la secuencia LAP-", bool(re.match(r"^LAP-\d{6}$", second["imei"])))

    edited = inventory_service.update_device(
        db,
        SUPER,
        device["id"],
        {"processor": "AMD Ryzen 7", "ram_gb": 32, "screen_inches": 14.0},
    )
    check("se puede corregir el procesador", edited["processor"] == "AMD Ryzen 7")
    check("se puede corregir la RAM", edited["ram_gb"] == 32)
    check("se puede corregir la pantalla", float(edited["screen_inches"]) == 14.0)
    check("el modelo sin cambios se conserva", edited["model"] == model_name)

    found = inventory_service.list_devices(db, SUPER, store_id=store.id, search=serial_number)
    check("la búsqueda encuentra el portátil por su serial", any(row["id"] == device["id"] for row in found))
    by_code = inventory_service.list_devices(db, SUPER, store_id=store.id, search=device["imei"])
    check("la búsqueda encuentra el portátil por su código", any(row["id"] == device["id"] for row in by_code))

    expect_error(
        "rechaza pulgadas fuera de rango",
        lambda: inventory_service.create_device(
            db,
            SUPER,
            {
                "store_id": store.id,
                "category_id": laptop_cat.id,
                "brand": brand_name,
                "model": model_name,
                "screen_inches": 90,
                "purchase_price": 1000,
                "sale_price": 2000,
            },
        ),
        422,
    )

    # ----------------------------------------------------- compra de un portátil
    supplier = purchase_service.create_person(
        db,
        SUPER,
        {
            "first_name": "Proveedor",
            "last_name": "QA " + TAG,
            "document_number": "9" + "".join(random.choices("0123456789", k=9)),
            "phone": "3000000000",
            "store_id": store.id,
        },
    )
    purchase = purchase_service.create_used_purchase(
        db,
        SUPER,
        {
            "store_id": store.id,
            "person_id": supplier.id,
            "payment_method": "efectivo",
            "items": [
                {
                    "category_id": laptop_cat.id,
                    "brand": "Lenovo",
                    "model": "ThinkPad QA",
                    "purchase_price": 2200000,
                    "sale_price": 2900000,
                    "condition": "nuevo",
                    "serial_number": "TP" + TAG + "99",
                    "processor": "Intel Core i5",
                    "ram_gb": 8,
                    "storage_gb": 256,
                    "screen_inches": 14,
                }
            ],
        },
    )
    check("la compra registra el portátil", purchase["device_count"] == 1)
    bought = purchase["items"][0]["device"]
    check("el comprado entra con código LAP-", bool(re.match(r"^LAP-\d{6}$", bought["imei"])))
    check("el comprado guarda el procesador", bought["processor"] == "Intel Core i5")
    check("el comprado guarda la RAM", bought["ram_gb"] == 8)
    check("el comprado guarda el almacenamiento", bought["storage_gb"] == 256)
    check("el comprado guarda el serial", bought["serial_number"] == "TP" + TAG + "99")

    print("ERRORS:" + str(len(errors)))
finally:
    db.rollback()
    _ctx.pop()
    db.close()
