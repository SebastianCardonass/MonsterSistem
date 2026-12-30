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
> - **Servicio:** `systemctl status monster.service` (Gunicorn gthread, versión en `requirements-prod.txt`).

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
systemctl reload monster             # Recarga gradual de trabajadores
journalctl -u monster -f             # Ver logs en tiempo real
```

---

## 6. Procedimiento de Actualización Rápida (Deploy)

Para desplegar cambios de código, validar primero la carga de la aplicación y
recargar Gunicorn. Un cambio en la versión de Gunicorn requiere reiniciar el
servicio en una ventana de baja actividad.

### Paso 1: Generar paquete limpio en local
```powershell
cd C:\Users\jhoan\Desktop\Monster_sistema\proyecto-crud
tar --exclude="node_modules" --exclude=".git" --exclude="__pycache__" --exclude="*.pyc" --exclude=".env" --exclude=".venv" -czf deploy_update.tar.gz frontend backend
```

### Paso 2: Subir al VPS por SCP (puerto 39214)
```powershell
scp -P 39214 -i "$HOME\.ssh\monster_deploy" -o IdentitiesOnly=yes deploy_update.tar.gz root@186.64.113.78:/tmp/deploy_update.tar.gz
```

### Paso 3: Validar, aplicar y comprobar por HTTPS
```bash
ssh -p 39214 -i "$HOME\.ssh\monster_deploy" -o IdentitiesOnly=yes root@186.64.113.78 '
set -e
stage=$(mktemp -d /var/tmp/monster-deploy.XXXXXXXX)
tar --no-same-owner -xzf /tmp/deploy_update.tar.gz -C "$stage"
cp /srv/monster/wsgi.py "$stage/"
ln -s /srv/monster/.env "$stage/.env"
chown -R monster:monster "$stage"
runuser -u monster -- /srv/monster/.venv/bin/gunicorn --chdir "$stage" --check-config wsgi:app

tar --no-same-owner -xzf /tmp/deploy_update.tar.gz -C /srv/monster/
chown -R monster:monster /srv/monster/frontend /srv/monster/backend
systemctl reload monster
curl -fsS --retry 5 --retry-connrefused --retry-delay 1 --max-time 5 \
  --resolve monsterpos.xyz:443:127.0.0.1 https://monsterpos.xyz/api/health
systemctl is-active --quiet monster
rm -f /tmp/deploy_update.tar.gz
rm -rf -- "$stage"
'
```

Confirma desde fuera del VPS con `curl -fsS --max-time 10 https://monsterpos.xyz/api/health`.
Revisa que Gunicorn haya creado los nuevos trabajadores con
`journalctl -u monster --since '2 minutes ago' --no-pager`.

Al actualizar Gunicorn, instala la versión fijada en `requirements-prod.txt` en
el entorno virtual. Si instalas como root, usa `umask 022` durante la
instalación para que el usuario del servicio pueda leer el paquete. Desde
`/srv/monster`, ejecuta
`runuser -u monster -- /srv/monster/.venv/bin/gunicorn -c deploy/gunicorn.conf.py --check-config wsgi:app`
antes de usar `systemctl restart monster`. Repite las comprobaciones HTTPS
tras el reinicio.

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

## 9. Diagnóstico de disponibilidad

```bash
# Estado del VPS y registros del arranque anterior.
journalctl --list-boots
journalctl -b -1 -u monster -u nginx -u postgresql@16-main --no-pager -n 100
systemctl is-active monster nginx postgresql@16-main

# Comprueba Gunicorn y PostgreSQL directamente.
curl -fsS --max-time 10 http://127.0.0.1:8000/api/health

# Comprueba también Nginx y TLS desde el VPS.
curl -fsS --max-time 10 --resolve monsterpos.xyz:443:127.0.0.1 https://monsterpos.xyz/api/health
```

Si el VPS tampoco responde por SSH, consulta el [estado de OpenCloud](https://status.opencloud.host/).
Tras recuperar el acceso, comprueba si el arranque anterior terminó con un
apagado normal y revisa la hora de recuperación de PostgreSQL.

---

## Fotos de equipos (Cloudflare R2)

Las fotos que se suben en **Fotos de equipos** (`/fotos-equipos`) se guardan en
un bucket de Cloudflare R2; la base de datos solo guarda la llave y la URL de
cada foto (tabla `device_photos`).

1. En Cloudflare → R2, crea el bucket (por ejemplo `monster-fotos`) y actívale
   acceso público con un dominio propio (`fotos.monsterpos.xyz`) o el dominio
   `r2.dev`.
2. En R2 → *Manage API tokens*, crea un token con permiso **Object Read & Write**
   solo para ese bucket.
3. Agrega al `.env` del servidor:

   ```ini
   R2_ACCOUNT_ID=<id de la cuenta de Cloudflare>
   R2_ACCESS_KEY_ID=<access key del token>
   R2_SECRET_ACCESS_KEY=<secret del token>
   R2_BUCKET=monster-fotos
   R2_PUBLIC_URL=https://fotos.monsterpos.xyz
   ```

4. Aplica la migración y recarga el servicio:

   ```bash
   cd /srv/monster
   runuser -u monster -- .venv/bin/python backend/db/migrations/apply_migration.py backend/db/migrations/20261218_add_device_photos.sql
   systemctl reload monster
   ```

Sin las variables `R2_*` (desarrollo local) las fotos se guardan en `./uploads`
y se sirven desde `/media/...` solo con sesión iniciada.

### Avisos del teléfono (2026-12-21)

Agrega la columna `warnings` a `devices` (avisos de cámara, pantalla, batería
y Face ID). Se puede aplicar más de una vez sin error:

```bash
cd /srv/monster
runuser -u monster -- .venv/bin/python backend/db/migrations/apply_migration.py backend/db/migrations/20261221_add_device_warnings.sql
systemctl reload monster
```

### Administradores con varias tiendas (2026-12-30)

En *Usuarios*, el superadministrador marca en **También administra** las tiendas
adicionales de un administrador. Esa persona cambia de tienda con el selector de
la barra de arriba. Trabaja en una sola a la vez y no ve las que no tiene
asignadas.

Aplica la migración **antes** de recargar, porque el código nuevo consulta la
tabla `user_stores`:

```bash
cd /srv/monster
runuser -u monster -- .venv/bin/python backend/db/migrations/apply_migration.py backend/db/migrations/20261230_add_user_stores.sql
systemctl reload monster
```

### Bot de WhatsApp (2026-12-30)

Consultas para administradores: `/buscar`, `/inventario`, `/reporte`, `/cierre`
y `/cuadre`. Usa la API oficial de Meta. Los avisos automáticos siguen en
Telegram. Sin las variables `WHATSAPP_*` el bot queda apagado.

**1. En Meta**

1. En [Meta for Developers](https://developers.facebook.com/apps), crea una app
   con el caso de uso *Connect with customers through WhatsApp* y asóciala al
   portafolio comercial de la tienda.
2. En *API Setup*, agrega el número del bot. No puede estar activo en la app de
   WhatsApp. Copia el **Phone number ID**. Para una primera prueba sirve el
   número de prueba que da Meta.
3. En *App settings > Basic*, copia el **App Secret**.
4. En *Business Settings > System users*, crea un usuario, asígnale la app y la
   cuenta de WhatsApp con control total, y genera un token sin vencimiento con
   los permisos `whatsapp_business_messaging` y `whatsapp_business_management`.

**2. En el servidor**

Agrega al `.env` (nunca los envíes por chat ni los subas a Git):

```ini
WHATSAPP_NUMBER=573001234567
WHATSAPP_PHONE_NUMBER_ID=<Phone number ID>
WHATSAPP_ACCESS_TOKEN=<token del usuario del sistema>
WHATSAPP_APP_SECRET=<App Secret>
WHATSAPP_VERIFY_TOKEN=<texto largo inventado>
```

Con el código ya desplegado, aplica la migración y recarga:

```bash
cd /srv/monster
runuser -u monster -- .venv/bin/python backend/db/migrations/apply_migration.py backend/db/migrations/20261230_add_whatsapp.sql
systemctl reload monster
```

**3. Conectar y vincular**

1. En la app de Meta, abre *Use cases > Customize > Configuration*. En el
   webhook pon `https://monsterpos.xyz/api/whatsapp/webhook` y el mismo
   `WHATSAPP_VERIFY_TOKEN`. Suscribe el campo **messages**.
2. Publica la app (modo *Live*). En modo desarrollo Meta no envía todos los
   mensajes.
3. En MONSTER, abre *Configuración > WhatsApp*, pulsa **Vincular WhatsApp** y
   envía el mensaje que aparece escrito.

El bot no contesta a quien no esté vinculado. Si no responde, revisa
`journalctl -u monster | grep WhatsApp`: ahí queda el código de error de Meta.
