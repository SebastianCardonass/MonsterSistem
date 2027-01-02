"""Permisos por rol y aislamiento por tienda."""

from __future__ import annotations

from typing import Iterable, Optional, Set

from models import User
from utils.errors import ApiError
from utils.validations import parse_bool

# Permisos de módulo. Se usan para construir el menú y para autorizaciones
# generales; el backend SIEMPRE valida además rol y tienda en cada endpoint.
ROLE_PERMISSIONS: dict[str, Set[str]] = {
    "superadministrador": {
        "dashboard", "stores", "users", "catalog", "inventory", "inventory_view",
        "purchases", "purchases_used", "labels", "sales", "sales_cancel",
        "maintenance", "technicians", "repair_types", "loans", "cash", "reports",
        "history", "alerts", "audit", "settings", "devices", "debts", "warranties",
        "suppliers",
    },
    "administrador": {
        "dashboard", "users", "catalog", "inventory", "inventory_view",
        "purchases", "purchases_used", "labels", "sales", "sales_cancel",
        "maintenance", "technicians", "repair_types", "loans", "cash", "reports",
        "history", "alerts", "settings", "devices", "debts", "warranties",
        "suppliers",
    },
    "vendedor": {
        "dashboard", "sales", "catalog", "inventory_view", "purchases_used",
        "labels", "devices", "maintenance", "warranties", "alerts",
    },
}


def get_permissions(role: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, set()))


def has_permission(user: User, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(user.role, set())


def require_permission(user: User, permission: str) -> None:
    if not has_permission(user, permission):
        raise ApiError("No tienes permisos para realizar esta acción.", 403)


def require_any_permission(user: User, *permissions: str) -> None:
    if not any(has_permission(user, permission) for permission in permissions):
        raise ApiError("No tienes permisos para realizar esta acción.", 403)


def can_delete_devices(user: User) -> bool:
    """Borrar equipos: superadministrador, o administrador que él haya habilitado."""
    if user.role == "superadministrador":
        return True
    return user.role == "administrador" and bool(user.can_delete_devices)


def parse_skip_expense(user: User, data: dict) -> bool:
    """Montar inventario sin registrar gasto: solo el superadministrador."""
    skip = parse_bool(data.get("skip_expense"), False)
    if skip and user.role != "superadministrador":
        raise ApiError(
            "Solo el superadministrador puede montar inventario sin registrar gasto.", 403
        )
    return skip


def ensure_store_access(user: User, store_id: Optional[int]) -> None:
    """Superadmin accede a cualquier tienda; el resto solo a la propia."""
    if user.role == "superadministrador":
        return
    if store_id is None or int(store_id) != int(user.store_id or 0):
        raise ApiError("No tienes acceso a datos de otra tienda.", 403)


def resolve_store_filter(user: User, requested_store_id: Optional[int]) -> Optional[int]:
    """
    Devuelve el store_id que se debe filtrar.
    - None significa "todas las tiendas" (solo superadministrador).
    - Para roles de tienda siempre devuelve su propia tienda.
    """
    if user.role == "superadministrador":
        return requested_store_id
    if requested_store_id is not None and int(requested_store_id) != int(user.store_id or 0):
        raise ApiError("No tienes acceso a datos de otra tienda.", 403)
    return user.store_id


def ensure_same_store_or_superadmin(user: User, store_id: Optional[int]) -> None:
    ensure_store_access(user, store_id)


def allowed_store_ids(user: User, stores: Iterable[int]) -> list[int]:
    allowed = set(int(s) for s in stores)
    if user.role == "superadministrador":
        return sorted(allowed)
    if user.store_id is None or int(user.store_id) not in allowed:
        raise ApiError("No tienes acceso a datos de otra tienda.", 403)
    return [int(user.store_id)]
