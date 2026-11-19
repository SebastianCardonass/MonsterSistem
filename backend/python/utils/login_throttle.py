"""Límite de intentos de inicio de sesión.

El contador vive en memoria del proceso. Con varios workers de Gunicorn el
límite efectivo se multiplica por el número de workers; es suficiente para una
instalación de una sola tienda y evita escribir en PostgreSQL en cada intento
fallido.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Deque, Optional

WINDOW_SECONDS = 15 * 60
MAX_FAILURES_PER_EMAIL = 5
MAX_FAILURES_PER_IP = 20
MAX_TRACKED_KEYS = 5000

_lock = threading.Lock()
_failures: dict[str, Deque[float]] = {}


def _email_key(email: str) -> str:
    return "email:" + email.strip().lower()


def _ip_key(ip: Optional[str]) -> Optional[str]:
    if not ip:
        return None
    return "ip:" + ip


def _prune(key: str, now: float) -> None:
    entries = _failures.get(key)
    if entries is None:
        return
    cutoff = now - WINDOW_SECONDS
    while entries and entries[0] <= cutoff:
        entries.popleft()
    if not entries:
        _failures.pop(key, None)


def _count(key: str, now: float) -> int:
    _prune(key, now)
    entries = _failures.get(key)
    return len(entries) if entries else 0


def _prune_all(now: float) -> None:
    for key in list(_failures):
        _prune(key, now)


def is_blocked(email: str, ip: Optional[str]) -> bool:
    now = time.monotonic()
    with _lock:
        if _count(_email_key(email), now) >= MAX_FAILURES_PER_EMAIL:
            return True
        ip_key = _ip_key(ip)
        return bool(ip_key and _count(ip_key, now) >= MAX_FAILURES_PER_IP)


def register_failure(email: str, ip: Optional[str]) -> None:
    now = time.monotonic()
    with _lock:
        if len(_failures) > MAX_TRACKED_KEYS:
            _prune_all(now)
        for key in (_email_key(email), _ip_key(ip)):
            if key:
                _failures.setdefault(key, deque()).append(now)


def reset(email: str) -> None:
    with _lock:
        _failures.pop(_email_key(email), None)
