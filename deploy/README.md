---
up: "[[MONSTER]]"
tags:
  - monster
  - despliegue
  - produccion
  - devops
aliases:
  - Despliegue
  - Servidor
---

# Despliegue de MONSTER en Ubuntu 24.04 (OpenCloud VPS)

> [!abstract] Resumen de Producción
> - **Dominio:** `https://monsterpos.xyz` (con redirección forzada a HTTPS y HTTP/2).
> - **Servidor VPS:** IP `186.64.113.78` en OpenCloud (Ubuntu 24.04 LTS).
> - **Puerto SSH:** **`39214`** (el puerto estándar 22 está cerrado por firewall UFW).
> - **Llave de despliegue:** `$HOME\.ssh\monster_deploy` (usar siempre con `-o IdentitiesOnly=yes`).
> - **Directorio de la app:** `/srv/monster` (usuario y grupo `monster:monster`).
> - **Base de datos:** PostgreSQL 16 en base de datos `monster_db`.
> - **Servicio:** `systemctl status monster.service` (Gunicorn 23.0.0 gthread).

---

## 1. Conexión SSH al Servidor

> [!danger] Atención al Puerto y Llave SSH
> Para conectar al servidor de producción, se **DEBE** especificar el puerto `39214` y la llave correspondiente:

```bash
# Desde PowerShell / Bash en tu PC
ssh -p 39214 -i "$HOME\.ssh\monster_deploy" -o IdentitiesOnly=yes root@186.64.113.78
```

---

## 2. Configuración de DNS

En el proveedor de dominio (GoDaddy → Mis productos → Dominios → `monsterpos.xyz` → DNS):

| Tipo | Nombre | Valor | TTL |
|:---:|:---:|:---:|:---:|
| **A** | `@` | `186.64.113.78` | 600 s |
| **CNAME** | `www` | `monsterpos.xyz` | 1 hora |

Comprobación desde terminal:
```bash
nslookup monsterpos.xyz
nslookup www.monsterpos.xyz
```

---

## 3. Arquitectura del Servidor

```mermaid
graph TD
    Client["📱 Navegador Móvil / PWA"] -->|HTTPS / 443| Nginx["🌐 Nginx (Reverse Proxy)"]
    Nginx -->|Proxy pass 127.0.0.1:8000| Gunicorn["⚡ Gunicorn (monster.service)"]
    Gunicorn -->|WSGI| Flask["🐍 Flask App (/srv/monster)"]
    Flask -->|TCP 5432| Postgres[("🐘 PostgreSQL 16 (monster_db)")]
```

---

## 4. Estructura en el Servidor (`/srv/monster`)

```text
/srv/monster/
├── .env                     # Variables de entorno (chmod 600, monster:monster)
├── .venv/                   # Entorno virtual Python 3.12
├── backend/
│   ├── python/              # Lógica core, servicios, modelos SQLAlchemy
│   ├── routes/              # Blueprints REST de Flask (/api/*)
│   └── db/migrations/       # Scripts SQL de migraciones aplicadas
├── frontend/
│   ├── html/                # Plantillas HTML servidas
│   ├── css/                 # styles.css, theme.css («Bisel 2026»)
│   └── js/                  # app.js, shell.js, debts.js, suppliers.js...
├── deploy/                  # Configuraciones Nginx y Gunicorn
└── wsgi.py                  # Punto de entrada WSGI para Gunicorn
```

---

## 5. Servicio Systemd (`monster.service`)

Ubicación: `/etc/systemd/system/monster.service`

```ini
[Unit]
Description=MONSTER POS (Gunicorn)
After=network.target postgresql.service
Wants=postgresql.service

[Service]
Type=simple
User=monster
Group=monster
WorkingDirectory=/srv/monster
Environment=PYTHONUNBUFFERED=1
ExecStart=/srv/monster/.venv/bin/gunicorn -c /srv/monster/deploy/gunicorn.conf.py wsgi:app
ExecReload=/bin/kill -s HUP $MAINPID
Restart=always
RestartSec=3
KillSignal=SIGTERM
TimeoutStopSec=30

# Hardening
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true
UMask=0077

[Install]
WantedBy=multi-user.target
```

Comandos de control del servicio:
```bash
systemctl status monster --no-pager   # Estado en vivo
systemctl restart monster            # Reinicio de trabajadores
journalctl -u monster -f             # Ver logs en tiempo real
```

---

## 6. Procedimiento de Actualización Rápida (Deploy)

Para desplegar cambios de código desde tu PC hacia el VPS sin tiempo de inactividad:

### Paso 1: Generar paquete limpio en local
```powershell
cd C:\Users\jhoan\Desktop\Monster_sistema\proyecto-crud
tar --exclude="node_modules" --exclude=".git" --exclude="__pycache__" --exclude="*.pyc" --exclude=".env" --exclude=".venv" -czf deploy_update.tar.gz frontend backend
```

### Paso 2: Subir al VPS por SCP (puerto 39214)
```powershell
scp -P 39214 -i "$HOME\.ssh\monster_deploy" -o IdentitiesOnly=yes deploy_update.tar.gz root@186.64.113.78:/tmp/deploy_update.tar.gz
```

### Paso 3: Aplicar en el VPS y reiniciar servicio
```bash
ssh -p 39214 -i "$HOME\.ssh\monster_deploy" -o IdentitiesOnly=yes root@186.64.113.78 '
set -e
tar -xzf /tmp/deploy_update.tar.gz -C /srv/monster/
rm -f /tmp/deploy_update.tar.gz
chown -R monster:monster /srv/monster/frontend /srv/monster/backend
chmod 600 /srv/monster/.env || true
find /srv/monster/backend -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
/srv/monster/.venv/bin/python3 -m compileall -q /srv/monster/backend
systemctl restart monster
sleep 2
systemctl is-active --quiet monster && echo "¡Despliegue exitoso y activo!"
curl -s -k https://127.0.0.1/api/health
'
```

---

## 7. Respaldos de Base de Datos

Los respaldos automáticos se guardan en `/var/backups/monster/`:

```bash
# Respaldo manual en cualquier momento:
sudo -u postgres pg_dump -Fc monster_db > /var/backups/monster/manual-$(date +%Y%m%d-%H%M).dump

# Copiar respaldo al PC local:
scp -P 39214 -i "$HOME\.ssh\monster_deploy" -o IdentitiesOnly=yes root@186.64.113.78:/var/backups/monster/manual-XXXX.dump ./
```

---

## 8. Verificaciones Post-Deploy

- [x] Certificado SSL/TLS válido en `https://monsterpos.xyz`.
- [x] `/api/health` responde `{"ok": true, "data": {"status": "ok", "database": "connected"}}`.
- [x] Redirección automática a `/login` al entrar a cualquier ruta protegida sin sesión.
- [x] Pestañas de menú lateral agrupadas bajo el estándar 2026 («Bisel»): Operación, Inventario, Servicio, Administración.
- [x] Módulo `/proveedores` y `/deudas` accesibles para `administrador` y `superadministrador`.
- [x] Service worker PWA con caché restringido a assets estáticos (nunca cachea respuestas de API).
