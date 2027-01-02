"""Tiendas que puede manejar cada usuario.

Un administrador tiene una tienda principal (users.store_id) y puede tener
otras en user_stores. Siempre trabaja en una sola a la vez, la activa: todos
los permisos se validan contra user.store_id, que devuelve esa tienda.
"""

from __future__ import annotations

from typing import Iterator, Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from models import Store, User, UserStore
from utils.errors import ApiError


def extra_store_ids(db: Session, user: User) -> list[int]:
    if user.role != "administrador":
        return []
    return [
        int(store_id)
        for store_id in db.scalars(
            select(UserStore.store_id).where(
                UserStore.user_id == user.id, UserStore.store_id != user.home_store_id
            )
        )
    ]


def assigned_stores(db: Session, user: User) -> list[Store]:
    """Tiendas activas asignadas al usuario, con la principal primero."""
    if user.home_store_id is None:
        return []
    ids = [int(user.home_store_id), *extra_store_ids(db, user)]
    stores = db.scalars(
        select(Store)
        .where(Store.id.in_(ids), Store.deleted_at.is_(None), Store.is_active.is_(True))
        .order_by(Store.name)
    ).all()
    return sorted(stores, key=lambda store: store.id != user.home_store_id)


def activate_store(db: Session, user: User, store_id: Optional[int]) -> bool:
    """Pone la tienda como activa solo si está asignada al usuario."""
    if store_id is None or user.home_store_id is None:
        return False
    if int(store_id) == int(user.home_store_id):
        user._active_store_id = None
        return True
    if user.role != "administrador":
        return False
    if int(store_id) not in {store.id for store in assigned_stores(db, user)}:
        return False
    user._active_store_id = int(store_id)
    return True


def each_store(
    db: Session, user: User, only: Optional[int] = None
) -> Iterator[Optional[Store]]:
    """Repite una consulta en cada tienda del administrador (bots).

    Con una sola tienda, o para el superadministrador, da una única vuelta sin
    cambiar nada. `only` limita la consulta a una de sus tiendas.
    """
    stores = assigned_stores(db, user) if user.role == "administrador" else []
    if only is not None and only not in {store.id for store in stores}:
        raise ApiError("Ya no tienes acceso a ese local.", 403)
    if len(stores) < 2:
        yield None
        return
    previous = user._active_store_id
    try:
        for store in stores:
            if only is not None and store.id != only:
                continue
            user._active_store_id = store.id
            yield store
    finally:
        user._active_store_id = previous


def in_store(store_id: int):
    """Condición SQL: usuarios que tienen esa tienda, principal o adicional."""
    return or_(
        User.home_store_id == store_id,
        (User.role == "administrador")
        & User.id.in_(select(UserStore.user_id).where(UserStore.store_id == store_id)),
    )
