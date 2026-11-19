"""Configuración de Gunicorn para MONSTER (2 GB de RAM)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

chdir = str(ROOT)
bind = "127.0.0.1:8000"

# 2 workers x 2 hilos: suficiente para una tienda y deja margen a PostgreSQL.
workers = 2
threads = 2
worker_class = "gthread"
worker_connections = 200

timeout = 60
graceful_timeout = 30
keepalive = 5

# Recicla workers para evitar fugas de memoria.
max_requests = 1000
max_requests_jitter = 100

accesslog = "-"
errorlog = "-"
loglevel = "info"

# Solo Nginx (127.0.0.1) puede enviar cabeceras de proxy.
forwarded_allow_ips = "127.0.0.1"
