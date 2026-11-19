---
up: "[[MONSTER]]"
tags:
  - monster
  - tecnico
aliases:
  - Contexto
updated: 2026-11-19
---

# MONSTER — Contexto completo del proyecto

> Documento de traspaso para cualquier persona o IA que necesite entender,
> ejecutar o modificar el proyecto sin releer todo el código.
>
> Revisión del repositorio: **19 de noviembre de 2026**. La rama `main` está
> publicada en GitLab. El código versionado incluye retoma en el POS, proveedor
> por equipo, garantías de ventas previas al sistema y abonos a deudas del negocio.
> [[docs/OPERACION_ACTUAL|Cambios recientes y verificación]] conecta cada flujo
> con su implementación y su migración. Para el servidor, consultar
> [[deploy/README|Guía de despliegue]] y el historial de §18. El estado del VPS
> y de su base de datos quedó pendiente de verificación en esta revisión.

---

## 1. Qué es MONSTER

MONSTER es un sistema de gestión para tiendas de celulares. Cubre:

- Inventario de equipos serializados por IMEI o por código interno
  (`TAB-`/`REL-`) y productos por cantidad.
- Catálogo de categorías y productos.
- Compras de equipos usados y de mercancía.
- Directorio de proveedores mayoristas (`/proveedores`) y deudas asociadas.
- Deudas por objeto de inventario, con abonos individuales y total general.
- Etiquetas con código de barras CODE128.
- Punto de venta (POS), comprobantes térmicos e historial.
- Mantenimientos técnicos y reparaciones pendientes.
- Garantías: reclamos sobre equipos vendidos, ticket de recibo imprimible y
  cambio por otro equipo del inventario valorando ambos a costo de compra.
- Préstamos entre tiendas y préstamos a personas (ventas a crédito).
- Caja diaria: apertura, movimientos, cierre y reapertura.
- Reportes y exportaciones CSV/XLSX.
- Alertas de mantenimientos vencidos y préstamos sin devolver.
- Auditoría de operaciones sensibles.
- PWA instalable con página offline.

El sistema es **mobile-first**, pensado para iPhone y para operar en mostrador.
La interfaz visible está en **español**; el código, rutas y nombres de tablas
están en **inglés `snake_case`**.

### Estado actual

| Fase | Alcance | Estado |
| --- | --- | --- |
| 1 | Base, autenticación, roles, tiendas, usuarios | Completada |
| 2 | Catálogo, inventario, compras usados, etiquetas | Completada |
| 3 | Ventas, comprobante, historial, anulaciones | Completada |
| 4 | Mantenimientos, técnicos, préstamos, alertas | Completada |
| 5 | Dashboard, caja, reportes y exportaciones | Completada |
| 6 | PWA, impresión 58/80 mm, configuración, contrato de UI | Completada (pendiente confirmación) |
| 6.1 | Dispositivos por usuario: impresora térmica, etiquetas y escáner | Completada (pendiente confirmación) |
| 6.2 | Deudas por objeto: acreedores, abonos individuales y total general | Completada (pendiente confirmación) |
| 7 | Puesta en producción: hardening, Gunicorn + Nginx, BD limpia | Completada (2026-11-01) |
| 7.1 | Identidad de equipos: IMEI opcional, códigos TAB-/REL- y reingreso | Completada (2026-11-01) |
| 7.2 | Garantías: reclamos, ticket de recibo y cambio por equipo del inventario | Completada (2026-11-02, desplegada en producción) |
| 7.3 | Proveedores (`/proveedores`), integración con Deudas y separación estricta Clientes vs Proveedores | Completada (2026-11-05, desplegada en producción) |

Ajustes posteriores a la Fase 5 ya incluidos: **reparación pendiente** en
equipos usados y **etiqueta inmediata** al ingresar un equipo o producto.
Ajuste posterior a la Fase 6: **configuración de dispositivos por usuario**
(`/dispositivos`) con detección WebUSB/Web Serial/WebHID, selección, prueba de
impresión y prueba de escáner.

Rediseño de interfaz **2026.2 «Bisel»** (2026-10-28): capa `theme.css` sobre
`styles.css`, marca nueva, inicio reestructurado, dashboard y PWA. Ver §10.4.

Corrección de **campos numéricos y totales** (2026-10-30): sin flechitas
nativas, total de compras de usados y de préstamos calculado en vivo, montos
redondeados a pesos enteros y modales alineados a la paleta. Ver §14.28-14.30.

Rediseño del **login** (2026-10-31): la pantalla de acceso usa la misma
estructura que la app (barra superior negra, riel de marca, superficie de papel
y tarjeta con borde de un pixel). Ver §10.3.

Módulo de **Deudas** (2026-10-31): cuentas por pagar ligadas a un dispositivo,
un producto o un objeto libre. Cada deuda tiene acreedor vinculado o libre,
saldo propio, abonos individuales y total general. Solo `administrador` y
`superadministrador`. Ver §8.14 y §9.17.

Puesta en producción (2026-11-01): se retiraron las credenciales demo del login,
se bloqueó el acceso directo a `/html/*.html`, se añadieron límite de intentos de
login, revocación de JWT al cambiar contraseña, manejo de errores de PostgreSQL,
sanitización de exportaciones y un paquete de despliegue con Gunicorn, systemd,
Nginx, HTTPS y respaldos. Ver §6 y §18.

Identidad de equipos (2026-11-01): el ingreso de inventario y las compras de
usados buscan el IMEI/código mientras se escribe y rellenan la ficha con los
datos del equipo anterior. Tablets y relojes pueden guardarse sin IMEI: el
sistema genera un código secuencial `TAB-000001` / `REL-000001` en
`devices.imei`, que sirve para búsqueda, escaneo, etiquetas, ventas y
comprobantes. Un equipo `vendido` que vuelve se reactiva sobre la misma fila
(historial intacto) en lugar de duplicarse. La lógica vive en
`services/device_identity.py`. Ver §8.3, §8.4 y §14.42-14.45.

Módulo de **Garantías** (2026-11-02): el vendedor o el administrador recibe un
equipo ya vendido en esta tienda, imprime un **ticket de recibo en garantía**
con radicado `GAR-<código tienda>-<secuencia>` y el equipo **vuelve al
inventario** (`en_stock`) marcado como **pendiente de reparación**, de modo que
aparece en Mantenimientos → pendientes. El reclamo puede avanzar
`recibida → en_reparacion → lista → entregado` o cerrarse con **cambio por un
equipo del inventario**: ambos lados se valoran por su **costo de compra**
(`purchase_price`, nunca el precio de venta) y **solo se cobra la diferencia
positiva**; si el equipo entregado cuesta igual o menos, no se cobra ni se
devuelve nada. La diferencia se registra con su método de pago (efectivo,
transferencia, tarjeta o mixto) y genera un **ingreso en caja** referenciado al
reclamo. La cobertura es **365 días** por defecto, editable en Configuración.
Acceso: `superadministrador`, `administrador` y `vendedor`; el vendedor no ve
costos de compra. Ver §8.15, §9.18, §11.5 y §18.10.

El código y las notas de la bóveda se versionan juntos en GitLab. Ver §2.6.

---

## 2. Rutas y comandos de trabajo

Raíz del proyecto:

```text
C:\Users\jhoan\Desktop\Monster_sistema\proyecto-crud
```

El directorio padre (`Monster_sistema`) solo contiene la carpeta del proyecto.
Todos los comandos de esta guía se ejecutan **desde la raíz del proyecto**.

| Recurso | Valor |
| --- | --- |
| Python | 3.11.3 |
| Node.js | 24.x (solo para `node --check`) |
| PostgreSQL | 16.x |
| Entorno virtual | `.venv\` |
| Backend | Flask 3.0.3 + SQLAlchemy 2.0.36 + psycopg2-binary 2.9.10 + ReportLab 4.2.5 |
| Frontend | HTML + CSS + JavaScript vanilla + SweetAlert2 |
| Plantillas | Jinja2 para el comprobante de venta, el ticket de garantía y la factura de mantenimiento (`backend/templates/`) |
| PDF | Factura A4 generada con ReportLab (`services/invoice_service.py`) |

### 2.1 Instalación desde cero

```powershell
# 1. Crear la base y el usuario en PostgreSQL (como superusuario)
psql -U postgres -h localhost
```

```sql
CREATE ROLE monster_user WITH LOGIN PASSWORD 'monster_pass_2026' CREATEDB;
CREATE DATABASE monster_db OWNER monster_user ENCODING 'UTF8';
\q
```

```powershell
# 2. Entorno virtual e instalación
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. Configuración
Copy-Item .env.example .env
# Edita .env y cambia SECRET_KEY por una clave larga y aleatoria.

# 4. Crear tablas y datos demo (DESTRUCTIVO: recrea todas las tablas)
.\.venv\Scripts\python.exe backend\db\init_db.py

# 5. Levantar Flask
.\.venv\Scripts\python.exe backend\python\app.py
```

Abrir <http://127.0.0.1:5000/login>.

Verificación rápida:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

### 2.2 Comandos útiles

```powershell
# Solo datos demo, sin recrear tablas
.\.venv\Scripts\python.exe backend\db\init_db.py --seed-only --skip-create

# Solo esquema, sin seed
.\.venv\Scripts\python.exe backend\db\init_db.py --no-seed

# Sintaxis Python
.\.venv\Scripts\python.exe -m compileall -q backend

# Sintaxis JavaScript
Get-ChildItem frontend\js\*.js | ForEach-Object { node --check $_.FullName }

# Validar JSON
Get-ChildItem json\*.json | ForEach-Object {
  .\.venv\Scripts\python.exe -c "import json,sys; json.load(open(sys.argv[1], encoding='utf-8'))" $_.FullName
}
```

### 2.3 Base de datos de pruebas

Existe una base separada `monster_test` para pruebas de regresión:

```powershell
$env:DATABASE_URL='postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_test'
.\.venv\Scripts\python.exe backend\db\init_db.py --seed-only --skip-create
```

La base de desarrollo es `monster_db`. **Nunca** ejecutes `init_db.py` sin
`--seed-only` sobre una base con datos reales: `schema.sql` elimina y recrea
todas las tablas.

### 2.4 Credenciales demo

| Rol | Correo | Contraseña | Tienda |
| --- | --- | --- | --- |
| Superadministrador | `superadmin@monster.test` | `Super123*` | — |
| Administrador | `admin1@monster.test` | `Admin123*` | Monster Centro (`CEN`) |
| Administrador | `admin2@monster.test` | `Admin123*` | Monster Norte (`NOR`) |
| Vendedor | `vendedor1@monster.test` | `Vende123*` | Monster Centro |
| Vendedor | `vendedor2@monster.test` | `Vende123*` | Monster Norte |

Las contraseñas se guardan con **bcrypt** (rounds 12). El seed ya trae los
hashes; no se guardan en texto plano.

Estas credenciales **solo existen si se ejecuta `seed.sql`** (desarrollo). El
despliegue de producción usa `init_db.py --production` y crea el administrador
con `backend/db/create_admin.py`; la tabla anterior no aplica en producción.

### 2.5 Comandos de producción (servidor Ubuntu)

Para una instalación nueva, confirmar que `DATABASE_URL` apunta a una base
vacía antes de ejecutar `init_db.py --production`. Para actualizar una base
en uso, seguir el flujo de migraciones de §7.4.

```bash
cd /srv/monster
.venv/bin/python backend/db/init_db.py --production   # recrea tablas, sin seed
.venv/bin/python backend/db/create_admin.py           # crea tienda + administrador
sudo systemctl restart monster
sudo journalctl -u monster -n 50 --no-pager
```

`create_admin.py` lee `ADMIN_*` y `STORE_*` del entorno o pregunta la contraseña
de forma interactiva. Nunca imprime la contraseña. El flujo completo de
servidor está en §18 y en `deploy/README.md`.

### 2.6 Repositorio GitLab y bóveda

El remoto `origin` es [MonsterPos en GitLab](https://gitlab.com/jhoansebastianc680/monsterpos).
El primer commit del proyecto (`fe18ea8`) y el commit inicial remoto
(`9d3cdfd`) se integraron en `87c9ae4`, que quedó publicado en `main`.
En Obsidian, abrir la raíz del clon como bóveda y entrar por [[MONSTER]].

```powershell
git status -sb
git fetch origin
git log --oneline --left-right main...origin/main
```

Si el remoto solo está adelantado y el árbol está limpio, actualizar con
`git pull --ff-only`. Si ambos lados tienen commits propios, revisar el log y
decidir cómo integrarlos antes de enviar cambios. Revisar `git diff --cached`
antes de confirmar un commit. `.gitignore` excluye `.env`, `.venv/`,
`.obsidian/`, `backups/`, `scratch/`, `exports/` y `monster_update.tar.gz`.
El push publica código y documentación. El proceso de despliegue del VPS
está en [[deploy/README|Guía de despliegue]].

---

## 3. Mapa de archivos

```text
proyecto-crud/
├── .env                         # Configuración local (NO versionar)
├── .env.example                 # Plantilla de configuración
├── .env.production.example      # Plantilla para el servidor (chmod 600)
├── .gitignore
├── README.md                    # Guía humana del proyecto
├── context.md                   # Este documento
├── requirements.txt
├── requirements-prod.txt        # requirements + Gunicorn
├── wsgi.py                      # Entrada de Gunicorn (`wsgi:app`)
├── .venv/                       # Entorno virtual (NO versionar)
│
├── deploy/
│   ├── README.md                # Guía de despliegue Ubuntu 24.04 + Nginx
│   ├── gunicorn.conf.py         # 2 workers × 2 hilos, 127.0.0.1:8000
│   ├── monster.service          # Unidad systemd endurecida
│   └── nginx-monster.conf       # Reverse proxy, gzip, caché PWA
│
├── backend/
│   ├── db/
│   │   ├── schema.sql           # Esquema autoritativo (destructivo)
│   │   ├── seed.sql             # Datos demo
│   │   ├── init_db.py           # Creador de BD + schema + seed
│   │   ├── create_admin.py      # Bootstrap de producción (tienda + admin)
│   │   ├── README_DB.md         # PostgreSQL, Docker, backups
│   │   └── migrations/          # Migraciones incrementales puntuales
│   │       ├── 20261027_add_repair_pending.sql
│   │       ├── 20261027_add_loan_terms.sql
│   │       ├── 20261027_add_user_devices.sql
│   │       ├── 20261031_add_debts.sql
│   │       ├── 20261101_device_internal_codes.sql
│   │       ├── 20261101_device_sim_debt_pending.sql
│   │       ├── 20261102_add_warranties.sql
│   │       ├── 20261102_add_sale_talonario.sql
│   │       ├── apply_migration.py   # Aplica un .sql statement por statement
│   │       └── verify_*.py          # Verificaciones con rollback total
│   │
│   ├── python/
│   │   ├── app.py               # Fábrica Flask, páginas, PWA, CSRF, headers
│   │   ├── config.py            # Lectura de .env y validaciones
│   │   ├── database.py          # Engine y sesión SQLAlchemy por request
│   │   ├── models.py            # Modelos SQLAlchemy (espejo de schema.sql)
│   │   ├── services/            # Lógica de negocio (una por módulo)
│   │   │   ├── device_identity.py # IMEI/código, secuencia TAB-/REL- y reingreso
│   │   │   └── warranty_service.py # Reclamos, vigencia, cambio y ticket
│   │   └── utils/               # Auth, permisos, errores, respuestas, etc.
│   │       └── login_throttle.py # Límite de intentos de login en memoria
│   │
│   ├── routes/                  # Blueprints de la API
│   │   ├── __init__.py          # Registro de blueprints
│   │   ├── auth.py, health.py, stores.py, users.py
│   │   ├── catalog.py, inventory.py, purchases.py, labels.py
│   │   ├── sales.py, maintenance.py, loans.py
│   │   ├── dashboard.py, cash.py, reports.py, alerts.py
│   │   └── settings.py, devices.py, debts.py, warranties.py
│   │
│   └── templates/
│       ├── receipt.html         # Ticket térmico de venta
│       └── warranty_ticket.html # Ticket de recibo en garantía (58/80 mm)
│
├── frontend/
│   ├── html/                    # 23 páginas HTML
│   ├── css/
│   │   ├── styles.css           # Estilos principales
│   │   ├── loginplantilla.css
│   │   └── SweetAlert.css
│   ├── js/                      # app.js compartido + un JS por página
│   ├── icons/                   # Iconos PWA
│   ├── favicon.svg
│   ├── manifest.webmanifest
│   └── sw.js                    # Service worker
│
├── docs/
│   ├── UI_CONTRACT.md           # Contrato de API, roles, DOM y data-*
│   ├── PHASE1_TESTS.md ... PHASE6_TESTS.md
│   └── ...
│
└── json/
    ├── label_sizes.json         # Tamaños/campos de etiqueta (se lee en runtime)
    ├── settings.json            # Referencia de configuración (no runtime)
    └── repair_types.json        # Referencia de tipos de reparación (no runtime)
```

> `json/settings.json` y `json/repair_types.json` son documentación de apoyo.
> La configuración real vive en la tabla `settings`; los tipos de reparación
> reales viven en la tabla `repair_types` y se cargan con el seed.
> Solo `json/label_sizes.json` se lee en tiempo de ejecución.

---

## 4. Arquitectura

### 4.1 Capas del backend

```text
routes/*.py       → valida sesión, permisos, parámetros y responde JSON
services/*.py     → reglas de negocio y consultas SQLAlchemy
models.py         → tablas SQLAlchemy
database.py       → engine + sesión por request
utils/*.py        → auth, permisos, validaciones, respuestas, auditoría
```

Reglas de diseño:

- **No hay Flask-SQLAlchemy**: se usa SQLAlchemy puro.
- **No hay relaciones ORM**: las consultas son explícitas con `select()`.
- La sesión se crea por request y se cierra en `teardown_appcontext`.
- Los servicios reciben `db: Session`, `actor: User` y datos ya parseados.
- Los servicios hacen `flush()`, no `commit()`; el commit lo hace la ruta.
- Las respuestas usan `{ok, data}` o `{ok, message, errors}`.
- Los errores de negocio se lanzan con `ApiError(mensaje, status, errors)`.
- Los mensajes de error visibles van en español.
- Toda operación sensible se registra con `log_audit()`.

### 4.2 Ciclo de una petición

1. Flask recibe la petición.
2. `before_request` valida CSRF en métodos no seguros bajo `/api/*`
   (excepto `POST /api/auth/login`).
3. El decorador `@login_required` lee la cookie JWT y carga el usuario en `g`.
4. La ruta valida permisos con `require_permission` / `require_any_permission`.
5. El servicio valida reglas de negocio y aislamiento por tienda.
6. La ruta hace `db.commit()` y responde con `ok(...)`.
7. `after_request` agrega cabeceras de seguridad y `Cache-Control: no-store`
   para toda la API.

### 4.3 Frontend

- No hay framework. Cada página es HTML estático con un JS propio.
- `frontend/js/app.js` es el núcleo compartido (`window.App`).
- `frontend/js/device-catalog.js` (`window.DeviceCatalog`) concentra marcas,
  modelos por tipo (teléfono / tablet / reloj) y colores por marca, llena los
  selects en cascada de Inventario y Compras y aplica los datos de un equipo
  existente (`DeviceCatalog.apply`).
- `app.py` sirve las páginas con `send_from_directory` y `Cache-Control: no-store`.
- Jinja2 solo se usa para renderizar el comprobante en el servidor.
- Los datos se piden con `App.api()`; nunca se incrustan datos en el HTML.
- La sesión se obtiene con `App.initShell()` desde `/api/auth/me`.
- Cada página protegida llama a `App.guard('permiso')`.

### 4.4 Flujo de autenticación

1. `POST /api/auth/login` valida correo/contraseña con bcrypt.
2. Se genera un JWT HS256 con `sub` = id de usuario y expiración
   `SESSION_HOURS` (12 h por defecto).
3. Se guardan dos cookies:
   - `monster_token`: JWT, `HttpOnly`, `SameSite=Lax`, `Secure` en producción.
   - `monster_csrf`: token CSRF legible por JS (double-submit).
4. El frontend guarda el token CSRF en `sessionStorage` y lo envía en
   `X-CSRF-Token` en cada petición no segura.
5. `GET /api/auth/me` devuelve usuario, permisos, CSRF y configuración.
6. `POST /api/auth/logout` borra ambas cookies y audita la salida.

---

## 5. Configuración

### 5.1 Variables de `.env`

| Variable | Ejemplo | Uso |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_db` | Conexión PostgreSQL. Obligatoria. |
| `SECRET_KEY` | cadena larga y aleatoria | Firma de JWT. Obligatoria. |
| `FLASK_ENV` | `development` / `production` | `production` activa cookies `Secure` y HSTS. |
| `LOAN_ALERT_DAYS` | `5` | Días para alertar un préstamo sin devolver. |
| `STORE_TIMEZONE` | `America/Bogota` | Zona horaria de visualización. |
| `TICKET_WIDTH_MM` | `80` | Ancho por defecto del ticket (58 u 80). |
| `WARRANTY_DAYS` | `365` | Días de cobertura de garantía cuando la tienda no tiene `warranty_days` en `settings`. |
| `SESSION_HOURS` | `12` | Duración de la sesión. |

`config.py` valida al arrancar:

- `DATABASE_URL` debe empezar por `postgresql` (rechaza SQLite).
- `SECRET_KEY` no puede estar vacía ni ser la de ejemplo.
- `FLASK_ENV` solo admite `development` o `production`.
- En producción, `SECRET_KEY` debe tener **32 caracteres o más** y no empezar
  por `cambia_`; si no, la app no arranca.
- `TICKET_WIDTH_MM` solo admite 58 u 80.
- `LOAN_ALERT_DAYS` debe ser >= 1.
- `WARRANTY_DAYS` debe ser >= 1.

El servidor usa `.env.production.example` como plantilla y `chmod 600 .env`.
Cambiar `SECRET_KEY` invalida todas las sesiones JWT activas.

### 5.2 Configuración editable en base de datos

Tabla `settings` (clave/valor, con alcance global o por tienda):

| Clave | Valores | Efecto real |
| --- | --- | --- |
| `ticket_width_mm` | `58` u `80` | Ancho del comprobante térmico. Sí se usa. |
| `warranty_text` | texto libre (máx. 1000) | Garantía impresa en el ticket. Sí se usa. |
| `warranty_days` | entero 1-3650 | Días de cobertura al radicar un reclamo de garantía. Sí se usa; si la fila no existe, cae `WARRANTY_DAYS` del `.env` (365). |
| `label_size` | código de `json/label_sizes.json` | Tamaño de etiqueta predeterminado. Sí se usa. |
| `loan_alert_days` | entero | Dato informativo del seed. Las alertas usan `LOAN_ALERT_DAYS` del `.env`. |
| `currency` | `COP` | Dato informativo. La sesión devuelve `COP` desde `auth.py`. |
| `timezone` | `America/Bogota` | Dato informativo. La sesión usa `STORE_TIMEZONE` del `.env`. |

Solo `ticket_width_mm`, `warranty_text`, `warranty_days` y `label_size` se editan
desde `/configuracion` y se leen con `settings_service` (`PRINT_KEYS`). Las otras
tres claves existen en el seed como referencia y no cambian el comportamiento en
caliente.

> **Cuidado con `warranty_text` en producción:** no tiene respaldo en código.
> `effective_warranty()` devuelve cadena vacía si la fila no existe y el ticket
> de garantía sale sin el párrafo de cobertura. En `monster_db` la fila global
> se insertó manualmente el 2026-11-02 (la tabla `settings` de producción
> estaba vacía). Ver §18.10.

Resolución de alcance:

- **Superadministrador sin `store_id`** → configuración global (`store_id IS NULL`).
- **Superadministrador con `store_id`** → configuración de esa tienda.
- **Administrador** → siempre su propia tienda.
- **Vendedor** → sin acceso (`settings` no está en su rol).

Lectura: si la tienda tiene fila propia, gana sobre la global. Si no, se usa la
global. Escritura: `upsert` en el alcance correspondiente.

---

## 6. Seguridad

- Contraseñas con **bcrypt** (12 rounds). Máximo 72 bytes.
- Validación de contraseña nueva: mínimo 10 caracteres, al menos una letra y un
  número.
- JWT **HS256** en cookie `HttpOnly`; no se expone en el HTML.
- **CSRF double-submit**: cookie `monster_csrf` + cabecera `X-CSRF-Token`.
  Se compara con `secrets.compare_digest`. El login está exento.
- `SameSite=Lax`, `Secure` en producción, `HttpOnly` solo para el JWT.
- Cabeceras de seguridad globales:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: same-origin`
  - `Content-Security-Policy` restrictiva (`self`, sin CDNs)
  - `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`
  - `Cross-Origin-Opener-Policy: same-origin`
  - `Cross-Origin-Resource-Policy: same-origin`
  - `Strict-Transport-Security` en producción
- La API responde siempre `Cache-Control: no-store`.
- El comprobante responde `no-store`.
- El service worker **nunca** cachea HTML autenticado ni `/api/*`.
- El aislamiento por tienda se valida **en el backend**, no solo en la UI.
- Los permisos se validan en cada endpoint; la UI solo oculta opciones.
- Se auditan login, logout, cambios de contraseña, ventas, anulaciones,
  compras, mantenimientos, préstamos, caja, configuración y operaciones
  sensibles.

Endurecimiento añadido para producción (2026-11-01):

- **Límite de intentos de login** (`utils/login_throttle.py`): 5 fallos por
  correo o 20 por IP en 15 minutos; responde `429` y reinicia el contador al
  iniciar sesión correctamente. Vive en memoria del proceso.
- **Tiempo de respuesta constante**: un correo inexistente también ejecuta
  `bcrypt` contra un hash fijo, para no revelar qué correos existen.
- **Revocación de JWT al cambiar contraseña**: el token lleva el claim `ph`
  (HMAC-SHA256 de `password_hash` con `SECRET_KEY`). Si no coincide, la sesión
  se rechaza sin tocar el esquema de la base.
- **Páginas protegidas**: `/` y todas las pantallas redirigen a `/login` sin
  sesión; `/html/*.html` también, salvo `login.html` y `offline.html`.
- **Credenciales demo eliminadas** del login y del arranque de producción: el
  seed solo se carga en desarrollo y `init_db.py --production` crea el esquema
  vacío.
- **Errores de PostgreSQL traducidos**: `IntegrityError` (códigos 23505, 23503,
  23514, 23502) responde `409` con mensaje claro; `OperationalError` responde
  `503`. No se filtran trazas ni SQL.
- **Exportaciones a prueba de fórmulas**: las celdas CSV/XLSX que empiezan por
  `=`, `+`, `-`, `@`, tabulador o retorno de carro se prefijan con `'` para
  evitar inyección de fórmulas en Excel.
- **`/api/health` mínimo**: público solo devuelve `status`, `database` y
  `server_time`; la versión de PostgreSQL solo la ve un superadministrador.
- **ProxyFix** activo solo en producción para respetar HTTPS, host e IP real
  detrás de Nginx. Nginx sobrescribe `X-Forwarded-For` con `$remote_addr`.
- **systemd endurecido**: usuario `monster` sin privilegios, `NoNewPrivileges`,
  `PrivateTmp`, `ProtectSystem=full`, `ProtectHome`, `UMask=0077`.

### 6.1 Reglas de permisos

`utils/permissions.py` define `ROLE_PERMISSIONS`:

| Permiso | Superadmin | Administrador | Vendedor |
| --- | :---: | :---: | :---: |
| `dashboard` | ✔ | ✔ | ✔ |
| `stores` | ✔ | — | — |
| `users` | ✔ | ✔ | — |
| `catalog` | ✔ | ✔ | — |
| `inventory` | ✔ | ✔ | — |
| `inventory_view` | ✔ | ✔ | ✔ |
| `purchases` | ✔ | ✔ | — |
| `purchases_used` | ✔ | ✔ | ✔ |
| `labels` | ✔ | ✔ | ✔ |
| `sales` | ✔ | ✔ | ✔ |
| `sales_cancel` | ✔ | ✔ | — |
| `maintenance` | ✔ | ✔ | — |
| `technicians` | ✔ | ✔ | — |
| `repair_types` | ✔ | ✔ | — |
| `loans` | ✔ | ✔ | — |
| `loans_request` | — | — | ✔ |
| `cash` | ✔ | ✔ | — |
| `reports` | ✔ | ✔ | — |
| `history` | ✔ | ✔ | ✔ |
| `alerts` | ✔ | ✔ | ✔ |
| `audit` | ✔ | — | — |
| `settings` | ✔ | ✔ | — |
| `devices` | ✔ | ✔ | ✔ |
| `debts` | ✔ | ✔ | — |
| `warranties` | ✔ | ✔ | ✔ |

Notas:

- `inventory_view` permite leer inventario y escanear, pero no ajustar stock,
  crear/editar equipos ni cambiar mínimos.
- `loans_request` permite al vendedor **crear** préstamos a personas y
  consultar personas; no puede confirmar recepciones, devolver, cancelar ni
  gestionar traslados entre tiendas.
- `sales_cancel` es exclusivo de administrador y superadministrador.
- `debts` es exclusivo de administrador y superadministrador: el vendedor no
  ve la pantalla ni puede llamar a `/api/debts*`.
- `warranties` sí lo tiene el vendedor: puede radicar reclamos, imprimir el
  ticket y cambiar por equipo del inventario. A cambio,
  `warranty_service._mask_claim` y `_is_cost_hidden` le ocultan
  `credit_value`, `exchange_value` y el `purchase_price` de los equipos; solo le
  llega `difference`, que es lo que debe cobrar en mostrador.
- `history` y `audit` existen en el mapa de permisos, pero hoy no tienen
  endpoint ni pantalla propia. El historial de ventas se protege con `sales`.
- El administrador solo gestiona **vendedores de su propia tienda**.
- El superadministrador puede ver todas las tiendas y elegir “Todas las tiendas”
  en los filtros.

---

## 7. Base de datos

### 7.1 Convenciones del esquema

- Claves primarias `BIGINT GENERATED ALWAYS AS IDENTITY`.
- Fechas `TIMESTAMPTZ` con `DEFAULT NOW()`.
- Dinero `NUMERIC(12,2)`.
- FKs con `ON DELETE RESTRICT`.
- Borrado lógico con `deleted_at` en catálogos y entidades maestras.
- `updated_at` actualizado por trigger `set_updated_at()`.
- Checks de estado, tipo, montos y cantidades.
- Índices parciales para unicidad de datos vivos:
  - `stores.code`
  - `users.email` (lower)
  - `categories.name` (lower)
  - `catalog_products.sku` / `barcode`
  - `devices.imei`
  - `repair_types.name` (lower)
- Unicidad de configuración: `settings (COALESCE(store_id, 0), key)`.
- Una apertura y un cierre por tienda y fecha de negocio.
- Un IMEI es único entre equipos no eliminados.
- `devices.imei` acepta dos formatos (`devices_imei_chk`):
  - `^[0-9]{15}$` para IMEI reales.
  - `^(TAB|REL)-[0-9]{6}$` para el código interno de tablets y relojes.
  Ambos comparten la única columna para que búsqueda, escaneo y etiquetas usen
  el mismo campo.

### 7.2 Tablas

| Tabla | Propósito |
| --- | --- |
| `stores` | Tiendas, código, contacto, zona horaria, activa. |
| `users` | Usuarios, rol, tienda, hash bcrypt, último login. |
| `people` | Clientes finales (`is_customer`) y proveedores mayoristas (`is_supplier`). Cédula o NIT único. |
| `categories` | Categorías; `control_type` serializado o por cantidad. |
| `catalog_products` | Productos por cantidad, SKU, código de barras, costo/precio. |
| `devices` | Equipos serializados; IMEI real de 15 dígitos o código `TAB-` / `REL-` para tablets y relojes. |
| `settings` | Configuración clave/valor global o por tienda. |
| `invoice_sequences` | Correlativo de comprobantes por tienda. |
| `stock_levels` | Stock por tienda y producto; cantidad mínima. |
| `stock_movements` | Entradas, salidas, ajustes, ventas, compras, préstamos. |
| `purchases` | Compras de usados o mercancía. |
| `purchase_items` | Detalle de compra; equipo o producto. |
| `sales` | Ventas, comprobante, pago, estado, anulación. |
| `sale_items` | Detalle de venta; equipo o producto. |
| `technicians` | Técnicos por tienda. |
| `repair_types` | Tipos de reparación y horas estimadas. |
| `maintenance_orders` | Órdenes de servicio, fechas, costo, estado. |
| `loans` | Préstamos entre tiendas o a personas. |
| `loan_items` | Detalle del préstamo. |
| `device_events` | Historial de cada equipo. |
| `cash_openings` | Apertura diaria de caja. |
| `cash_closings` | Cierre diario, descuadre y reapertura. |
| `cash_movements` | Ingresos/egresos de caja. |
| `debts` | Cuentas por pagar por dispositivo, producto u objeto libre. |
| `debt_payments` | Abonos individuales; enlace opcional al egreso de caja. |
| `warranty_claims` | Reclamos de garantía: radicado `GAR-…`, cobertura, estado, valores a costo y cambio de equipo. |
| `alerts_state` | Estado por usuario de cada alerta. |
| `user_devices` | Dispositivo preferido por usuario: impresora térmica, etiquetas o escáner. |
| `audit_log` | Auditoría de acciones. |

`schema.sql` es la fuente autoritativa. `models.py` debe reflejarlo manualmente:
si cambias uno, cambia el otro.

### 7.3 Datos demo del seed

Conteos de referencia en `monster_test` (el seed es el mismo para `monster_db`):

| Tabla | Filas |
| --- | ---: |
| `stores` | 2 |
| `users` | 5 |
| `categories` | 7 |
| `catalog_products` | 17 |
| `devices` | 24 |
| `people` | 10 |
| `purchases` / `purchase_items` | 6 / 8 |
| `sales` / `sale_items` | 47 / 64 |
| `maintenance_orders` | 3 |
| `loans` / `loan_items` | 3 / 3 |
| `cash_openings` / `cash_closings` | 3 / 1 |
| `cash_movements` | 7 |
| `settings` | 7 |
| `alerts_state` | 0 |
| `user_devices` | 0 |
| `audit_log` | 72 |

Configuración global del seed:

- `ticket_width_mm = 80`
- `warranty_text` con la garantía de **1 año** por defectos de fábrica
- `warranty_days = 365`
- `label_size = 50x30`
- `loan_alert_days = 5`
- `currency = COP`
- `timezone = America/Bogota`

En producción **no se carga este seed**: `init_db.py --production` deja la base
con el esquema vacío y `create_admin.py` crea la primera tienda y el primer
usuario. Los conteos de esta tabla son solo de desarrollo y pruebas.

### 7.4 Migraciones

`init_db.py` elimina y recrea tablas cuando ejecuta `schema.sql`, también con
`--production`. Reservarlo para bases nuevas o reinicios deliberados. En una
base existente, identificar qué migraciones faltan, respaldar y aplicar solo
los cambios necesarios según sus dependencias. La lista siguiente es histórica.

```powershell
psql -U monster_user -d monster_db -f backend\db\migrations\20261027_add_repair_pending.sql
psql -U monster_user -d monster_db -f backend\db\migrations\20261027_add_loan_terms.sql
psql -U monster_user -d monster_db -f backend\db\migrations\20261027_add_user_devices.sql
psql -U monster_user -d monster_db -f backend\db\migrations\20261031_add_debts.sql
psql -U monster_user -d monster_db -f backend\db\migrations\20261101_device_internal_codes.sql
psql -U monster_user -d monster_db -f backend\db\migrations\20261101_device_sim_debt_pending.sql
psql -U monster_user -d monster_db -f backend\db\migrations\20261102_add_warranties.sql
psql -U monster_user -d monster_db -f backend\db\migrations\20261102_add_sale_talonario.sql
psql -U monster_user -d monster_db -f backend\db\migrations\20261105_add_people_supplier_customer_flags.sql
```

El helper omite líneas completas de comentario y divide el SQL por cada punto
y coma. Sirve para sentencias simples como las del ejemplo.

```bash
cd /srv/monster && sudo -u monster env \
  PYTHONPATH=/srv/monster/backend:/srv/monster/backend/python \
  /srv/monster/.venv/bin/python \
  backend/db/migrations/apply_migration.py \
  backend/db/migrations/20261102_add_warranties.sql
```

Para bloques `DO $$` o archivos con transacciones propias, ejecutar el archivo
completo con `psql -v ON_ERROR_STOP=1 -f <archivo.sql>` contra la base prevista.
`20261107_business_expenses_and_debts.sql` usa `DO $$` y
`20261110_warranty_pre_system_and_repair_type.sql` maneja `BEGIN` y `COMMIT`.
Revisar también los `UPDATE` y los `CHECK` que cada archivo vuelve a crear.
Las migraciones que modifican datos o redefinen restricciones requieren validar
su efecto antes de reaplicarlas. Ver [[docs/OPERACION_ACTUAL#Migraciones de noviembre]].

`20261101_device_internal_codes.sql` hace dos cambios de restricción:

1. `devices_imei_chk`: admite `^[0-9]{15}$` **o** `^(TAB|REL)-[0-9]{6}$`.
2. `device_events_type_chk`: añade el tipo `reingreso`.

Sin esa migración, guardar un tablet/reloj sin IMEI o reactivar un equipo
vendido falla con `CheckViolation`. `schema.sql` ya incluye ambos cambios para
instalaciones nuevas.

`20261102_add_warranties.sql` crea `warranty_claims` (más sus índices y el
índice único de reclamo abierto por equipo), el trigger `updated_at` y **recrea
`device_events_type_chk` incluyendo `garantia`**.

> **Orden de aplicación:** las tres migraciones reescriben
> `device_events_type_chk` y cada una lista sus propios tipos. Deben aplicarse
> en orden cronológico y `20261102_add_warranties.sql` **la última**; si se
> re-aplica una anterior, el CHECK vuelve a quedar sin `garantia` y radicar un
> reclamo falla con `CheckViolation`. Verificar con
> `select pg_get_constraintdef(oid) from pg_constraint where conname='device_events_type_chk';`.

`20261102_add_sale_talonario.sql` agrega `sales.talonario_number VARCHAR(30)`
(nulable, sin CHECK) y el índice parcial `sales_talonario_idx` por tienda. Es
independiente de las de garantías: no toca restricciones y se puede aplicar antes
o después.

---

## 8. Reglas de negocio por módulo

### 8.1 Tiendas y usuarios

- Código de tienda: `^[A-Z0-9]{2,10}$`, único entre tiendas vivas.
- El superadministrador puede crear/editar/desactivar cualquier tienda.
- El administrador no ve ni gestiona otras tiendas.
- El administrador solo crea/edita vendedores de su tienda.
- No se puede eliminar/desactivar al último superadministrador activo.
- No se puede cambiar el rol propio.
- El correo es único (case-insensitive).
- Una tienda inactiva no puede recibir usuarios nuevos ni operar.
- El borrado de usuarios/tiendas es lógico (`deleted_at`).

### 8.2 Catálogo

- Categorías con `control_type`:
  - `serializado`: se gestiona por equipos con IMEI.
  - `por_cantidad`: se gestiona por stock.
- `allows_used` indica si acepta compras de usados.
- `has_battery` / `has_memory` controlan campos visibles y etiquetas.
- SKU único; código de barras único si existe.
- Precio sugerido y costo >= 0.
- Borrado lógico; no se puede borrar una categoría/producto con referencias.

### 8.3 Inventario

- Equipos (`devices`):
  - Teléfonos: IMEI de exactamente 15 dígitos con validación Luhn.
  - Tablets y relojes (según nombre de categoría): el IMEI es opcional; si se
    deja vacío se genera un código interno secuencial `TAB-000001` o
    `REL-000001`, que se guarda en `devices.imei` y sirve para búsqueda,
    escaneo, etiquetas y ventas.
  - Condición: `nuevo`, `exhibicion`, `recibido`.
  - Estado: `en_stock`, `en_servicio`, `prestado`, `vendido`.
  - Batería 0–100; memoria > 0; precios >= 0.
  - `repair_pending` marca equipos usados que requieren reparación.
  - Reingreso: al escribir un IMEI/código de un equipo `vendido`, el sistema
    reutiliza la fila (conserva historial), la devuelve a `en_stock` y registra
    el evento `reingreso`. Si está en otro estado responde `409`.
  - `GET /api/inventory/devices/lookup?imei=...` devuelve los datos del equipo
    para autocompletar el formulario de inventario o de compras de usados.
- Productos por cantidad:
  - Stock por tienda en `stock_levels`.
  - Ajustes generan `stock_movements`.
  - `min_quantity` dispara alertas de stock bajo.
- Escaneo (`POST /api/inventory/scan`):
  - Acepta IMEI o código de barras.
  - Devuelve equipo o producto con stock y datos para vender/prestar/etiquetar.
- Cada cambio relevante genera `device_events` y auditoría.
- Reparación pendiente:
  - Se marca al comprar un usado si el formulario lo indica.
  - Aparece en `GET /api/maintenance/pending-repairs`.
  - Se limpia al enviar a servicio o con el botón manual.

Detalle de la identidad de equipos (`services/device_identity.py`):

- `category_kind(category)` deduce el tipo por el nombre normalizado (sin
  tildes): `tablet` si contiene *tablet / ipad / pad* o la palabra *tab*;
  `watch` si contiene *reloj / watch*; `phone` si contiene *teléfono /
  celular / smartphone / phone*. Si no reconoce el nombre, el IMEI es
  obligatorio como en un teléfono.
- `resolve_serial(db, category, valor)`:
  - Vacío y tipo tablet/reloj → genera el siguiente código.
  - Código `TAB-`/`REL-` escrito a mano → lo normaliza a 6 dígitos y lo acepta
    (útil al reingresar un equipo con etiqueta vieja).
  - Cualquier otro valor → exige IMEI de 15 dígitos con Luhn.
  - Vacío en teléfono → `422 "El IMEI es obligatorio para esta categoría."`.
- Secuencia: busca el mayor sufijo existente por prefijo y suma uno, saltando
  códigos ya ocupados o reservados en la misma compra. Nunca reutiliza un
  número mientras la fila exista; si un equipo se borra lógicamente, el número
  puede volver a salir (el índice único es parcial sobre `deleted_at IS NULL`).
- `is_generated_serial` / `serial_label`: las etiquetas, tickets, facturas y
  descripciones imprimen **«Código»** en lugar de «IMEI» cuando el serial es
  interno; la UI nunca llama IMEI a un `TAB-`/`REL-`.
- Reingreso (`assert_reactivable` + `reactivate_device`):
  - Solo se acepta un equipo `vendido`; cualquier otro estado → `409`.
  - Si el equipo está en otra tienda, solo el `superadministrador` puede
    reactivarlo; admin/vendedor reciben `409`.
  - Actualiza los campos recibidos, lo deja `en_stock`, guarda `previous_status`
    y `previous_store_id` en el evento `reingreso` y audita `reenter_device`.
  - El historial (`device_events`) y las ventas anteriores se conservan porque
    no se crea una fila nueva.
- `lookup_device_by_imei` es de solo lectura: no reactiva ni modifica nada.
  Para admin/vendedor solo devuelve equipos de su propia tienda; el
  superadministrador puede buscar en cualquiera. Responde
  `{found, reactivable, serial_label, device}`.
- Autocompletado en el navegador: al detectar 15 dígitos o un código
  `TAB-`/`REL-`, tras 450 ms consulta el lookup y, si existe, fija categoría,
  marca, modelo, color, memoria, batería, condición y precio de venta. El aviso
  distingue «ya está registrado» (estado no vendible) de «se reactivará al
  guardar».
- **Posición de inventario, caja y cuentas** (`GET /api/inventory/position`,
  servicio `inventory_service.get_position`):
  - Panel exclusivo de `inventory` (administrador y superadministrador); el
    vendedor recibe `403` y el panel queda oculto.
  - `phones` toma solo `devices` `en_stock` cuya categoría es teléfono según
    `category_kind` (el nombre manda, igual que en el resto del sistema) y los
    valora con `purchase_price`, nunca con el precio de venta.
  - Separa **plata propia** (`paid_units` / `paid_cost`) de **teléfonos con
    deuda** (`debt_units` / `debt_cost`). Un equipo está "con deuda" si tiene
    `debt_pending = true` o si alguna `debts` vigente (no eliminada) le deja
    `balance > 0`. Así la plata nunca se mezcla con lo que sigue debiéndose.
  - `debt_owed` es la suma real de esos saldos, y `undefined_units` cuántos
    todavía no tienen deuda definida. Un `debt_pending` entra con
    `purchase_price = 1` (un peso) hasta que el módulo Deudas defina el costo,
    por eso su aporte al `cost` total es simbólico y se ve como `$ 1`.
  - `cash` suma el `expected_cash` de `cash_service.get_current` por tienda del
    alcance; una tienda sin caja abierta aporta `0` y no cuenta como abierta.
  - `debts` reutiliza `debt_service.get_summary` (saldo total, activas,
    vencidas), así el panel muestra las cuentas por pagar del mismo alcance.

### 8.4 Compras de usados

- Tipos: `usado` y `mercancia`.
- Compra de usado puede crear un equipo con IMEI o un producto por cantidad.
- Si la categoría es serializada, exige IMEI, salvo tablets y relojes, que
  aceptan el código interno generado (`TAB-` / `REL-`).
- Cada ítem admite `imei: null` cuando la categoría permite código interno; el
  backend genera el consecutivo dentro de la misma transacción y sin repetir
  códigos entre ítems de la compra.
- Recompra de un equipo vendido: se reactiva la misma fila y se registra en el
  historial del equipo (`reingreso`), también cuando se llega por el código
  `TAB-`/`REL-`.
- El detalle de la compra guarda la descripción `Marca Modelo · Código TAB-…`
  o `… · IMEI 356…`, así el historial no confunde ambos casos.
- Permite marcar `repair_pending`.
- Genera movimiento de stock/evento de equipo y auditoría.
- El vendedor puede consultar y registrar compras de usados
  (`purchases_used`), pero no editar personas ni compras (`purchases`).
- La deuda por equipo (`debt_amount`, solo administradores) no puede superar el
  costo de ese equipo.

### 8.5 Etiquetas

- Tamaños definidos en `json/label_sizes.json`:
  - `50x30` (2 columnas)
  - `40x30` (1 columna)
  - `58x40` (2 columnas)
  - `80x50` (2 columnas)
- Cada tamaño define campos: marca, modelo, color, memoria, batería,
  IMEI/código, precio y código de barras.
- En tablets y relojes con serial interno la etiqueta rotula **«Código»** y
  codifica `TAB-`/`REL-` en CODE128; `serial_label` viaja en
  `/api/labels/candidates` para que el navegador no tenga que adivinarlo.
- Código de barras CODE128 con zona de silencio. Los valores numéricos (IMEI y
  códigos de producto) se codifican en el subconjunto C, que usa la mitad de
  símbolos que el B; así las barras quedan más anchas dentro del mismo ancho.
- El SVG del código de barras se estira al ancho completo de la etiqueta, usa
  `shape-rendering="crispEdges"` y absorbe toda la altura sobrante: barras más
  altas y nítidas para que el lector las detecte.
- La etiqueta muestra color, memoria y batería en una sola línea (por ejemplo
  `Titanio negro · 256 GB · Bat. 85%`). La condición ya no se imprime porque
  ocupaba una fila completa.
- `GET /api/labels/candidates` devuelve equipos/productos etiquetables.
- `POST /api/labels/print` registra la impresión (evento/auditoría).
- El tamaño predeterminado sale de `settings.label_size` (global o tienda).
- El archivo JSON se lee en cada llamada, sin caché, para que los cambios de
  campos se reflejen sin reiniciar Flask.

### 8.6 Ventas

- El servidor calcula precios, descuentos y totales a partir del carrito y los
  datos de pago. Si se recibe un equipo usado, el POS envía `trade_in`. Ver
  [[docs/OPERACION_ACTUAL#Retoma en el POS|retoma y efecto en caja]].
- Venta de equipo serializado:
  - Debe estar `en_stock` en la tienda de la venta.
  - Exige comprador registrado.
  - Pasa a `vendido`; genera evento y movimiento.
- Venta de producto por cantidad:
  - Debe estar activo y con stock suficiente.
  - Descuenta stock y genera movimiento de salida.
- Una venta no puede tener más de 100 ítems ni ítems repetidos.
- Métodos de pago: `efectivo`, `transferencia`, `tarjeta`, `mixto`.
- Pago mixto exige desglose con al menos dos métodos y suma exacta al total.
- El descuento no puede superar el valor de la venta ni el de cada ítem.
- Comprobante correlativo por tienda: `PREFIX-000001` usando
  `invoice_sequences` con bloqueo `FOR UPDATE`.
- La venta en efectivo (o la porción en efectivo del pago mixto) genera un
  `cash_movements` de ingreso.
- Anulación:
  - Requiere `sales_cancel` y motivo.
  - Devuelve equipos a `en_stock`, restaura stock de productos.
  - Genera movimiento de caja inverso si hubo efectivo.
  - Cambia estado a `anulada` y audita.
- El comprobante se renderiza en servidor con Jinja2 y ancho configurable.
  `?width=58|80` es un override temporal que no persiste.
- Al terminar la venta se ofrecen dos salidas:
  - **Imprimir térmica**: abre el comprobante Jinja2 con `?auto=1`.
  - **Descargar factura PDF**: `invoice_service.build_sale_invoice()` arma un
    PDF A4 con ReportLab (cabecera MONSTER, datos de tienda, cliente,
    detalle numerado, totales, pago, comentarios y garantía) y la ruta
    `/ventas/<id>/factura.pdf` lo entrega como descarga.
- El historial de ventas también expone «Ticket» y «PDF» por fila y en el
  detalle de la venta.
- El detalle de venta, el ticket térmico, el PDF y las descripciones de deudas
  y préstamos usan `serial_label`: imprimen **IMEI** para 15 dígitos y
  **Código** para `TAB-`/`REL-`.
- El ticket térmico muestra el detalle numerado con IMEI/SKU, cantidad,
  precio unitario y total por línea; incluye número de pedido, cajero,
  cliente, forma de pago y desglose del pago mixto.
- **Número de talonario** (`sales.talonario_number`, VARCHAR(30)):
  - Identifica la libreta física de comprobantes usada en la venta; es un solo
    valor por venta, no por ítem.
  - `_normalize_talonario` quita todos los espacios, pasa a mayúsculas y exige
    `^[A-Z0-9][A-Z0-9/._-]{0,29}$`; si no cumple → `422` con la clave
    `talonario_number`.
  - **Obligatorio** cuando la venta incluye al menos un equipo serializado
    (`items[].type == "device"`, o sea teléfonos, tablets, relojes y portátiles)
    → `422 "Indica el número de talonario de la venta."`. En ventas de solo
    productos por cantidad es opcional y se guarda `NULL`, así el talonario no
    se mezcla con lo que no lleva libreta.
  - Sale en el ticket térmico como fila «Talonario» bajo «Pedido» (solo si
    existe), en el PDF de factura por el serializador, en el detalle del
    historial y como `Tal. …` en la primera columna de la lista.
  - `GET /api/sales?search=` también coincide contra `talonario_number`
    (`func.lower`, la columna ya vive en mayúsculas).
  - `sales_talonario_idx` es un índice parcial por tienda sobre los valores no
    nulos.
- El POS (`frontend/js/sales.js`) sincroniza el campo con `syncTalonarioField()`
  en cada `renderCart`: pone `required` y cambia `#talonario-hint` según si hay
  equipos; `clearCart` lo vacía; el cobro se bloquea con el aviso «Falta el
  número de talonario» y enfoca el campo.

### 8.7 Mantenimientos

- Estados: `en_servicio`, `devuelto`, `cancelado`.
- Crear orden:
  - Equipo pasa a `en_servicio`.
  - Se registra técnico, tipo de reparación, horas estimadas y fecha límite.
  - `due_at = sent_at + estimated_hours`.
- Contacto: registra `contacted_at` y nota.
- Aplazamiento: registra `postponed_until`.
- Devolución: registra costo, fecha, devuelve el equipo a `en_stock`, limpia
  `repair_pending` y genera eventos.
- Cancelación: devuelve el equipo a `en_stock`.
- Alertas de mantenimiento vencido se calculan por `due_at` y estado.
- Vendedor no tiene acceso a mantenimientos.

### 8.8 Préstamos

Dos tipos:

1. **Entre tiendas** (`entre_tiendas`):
   - Origen y destino distintos.
   - Nace `pendiente_recepcion`.
   - Solo la tienda destino confirma la recepción → `abierto`.
   - Se devuelve desde destino → `devuelto`.
2. **A persona** (`persona`):
   - Asociado a una persona, plazo y total.
   - Nace `abierto`.
   - Se cobra generando una **venta real** → `pagado`.
   - También puede devolverse → `devuelto`.

Reglas:

- Equipos quedan `prestado`; productos descuentan stock.
- El precio no puede ser menor al costo.
- El total debe ser mayor que cero.
- Vendedor solo puede crear préstamos a personas (`loans_request`).
- No puede confirmar, devolver, cancelar ni crear traslados entre tiendas.
- Solo se cobran préstamos a personas; los traslados se devuelven.
- Solo se cancelan préstamos `pendiente_recepcion`.
- Al devolver/cancelar se restaura el estado del equipo o el stock.
- Alertas de préstamo vencido según `due_date` y `LOAN_ALERT_DAYS`.

### 8.9 Caja

- Una apertura por tienda y fecha de negocio.
- Una apertura futura no está permitida.
- Movimientos: `ingreso`, `egreso` (además de `apertura` y `ajuste`).
- El cierre calcula:
  - Ventas en efectivo, transferencia, tarjeta y mixto.
  - Otros ingresos y egresos.
  - Efectivo esperado = apertura + efectivo - egresos.
  - Diferencia = contado - esperado.
- Un cierre queda `cerrada`; se puede reabrir con motivo (`reabierta`).
- Mientras hay cierre, no se permiten movimientos nuevos.
- Vendedor no tiene acceso a caja.

### 8.10 Reportes

- Reportes: ventas, inventario, compras, mantenimientos, préstamos y caja.
- Filtros por tienda y rango de fechas.
- Exportación CSV y XLSX con `openpyxl`.
- Los costos solo se muestran a roles con permiso (`reports`); el vendedor no
  accede a reportes.
- Fechas inválidas o rangos invertidos devuelven error 422.

### 8.11 Alertas

- Tipos: `mantenimiento` y `prestamo`.
- `GET /api/alerts/summary` devuelve conteos.
- `GET /api/alerts` devuelve tarjetas con detalle.
- `POST /api/alerts/state` permite marcar `pendiente`, `contactado`,
  `pospuesto` o `resuelto`, con nota y fecha de posposición.
- El estado es **por usuario** (`alerts_state`), no global.
- La campana del shell consulta el resumen periódicamente.

### 8.12 Configuración de impresión

- `GET /api/settings/print` devuelve alcance, ancho, garantía, tamaño de
  etiqueta, tamaños disponibles, venta de muestra y valores por defecto.
- `PUT /api/settings/print` valida y hace `upsert`.
- Ancho solo 58 u 80; garantía máximo 1000 caracteres; tamaño debe existir en
  `label_sizes.json`.
- Si no hay cambios, responde 422.
- Audita cada cambio con alcance y valores modificados.

### 8.13 Dispositivos por usuario

- Cada usuario guarda como máximo una impresora térmica, una de etiquetas y un
  escáner (`UNIQUE (user_id, device_type)`).
- La selección es personal, no por tienda, porque depende del equipo conectado
  al navegador de cada persona.
- Tipos permitidos: `thermal_printer`, `label_printer`, `scanner`.
- Conexiones permitidas: `usb`, `serial`, `bluetooth`, `system`, `keyboard`,
  `hid`, `manual`.
- El backend solo persiste identidad y estado; la detección y la prueba ocurren
  en el navegador.
- `connected=true` actualiza `last_connected_at`; las pruebas actualizan
  `last_tested_at`.
- Las pruebas de impresión abren `/dispositivos/prueba` y usan `window.print()`;
  la prueba de escáner detecta teclado + Enter.
- El navegador no puede preseleccionar la impresora de Windows: el diálogo del
  sistema siempre es el que confirma la impresora final.
- Audita `update_user_device`, `test_user_device` y `delete_user_device`.

### 8.14 Deudas por objeto

- Una deuda es una cuenta por pagar de la tienda a un acreedor. Pertenece a un
  objeto: un dispositivo serializado, un producto de catálogo o un objeto libre.
- El acreedor puede ser una `Person` vinculada (`creditor_person_id`) o un
  nombre libre (`creditor_name`). Si hay persona, su nombre manda.
- `total_amount` y `paid_amount` viven en `debts`; `balance` es una columna
  generada (`total_amount - paid_amount`) y nunca se escribe desde el cliente.
- Cada abono vive en `debt_payments` y actualiza `paid_amount` en la misma
  transacción. Un abono no puede superar el saldo.
- Un abono en `efectivo` crea un `cash_movements` de tipo `egreso` con
  `reference_type="debt_payment"`; transferencia, tarjeta y mixto no tocan la
  caja, igual que en las compras.
- La tienda se deriva del dispositivo; para producto u objeto libre se exige
  una tienda concreta. El administrador solo opera su tienda.
- Solo se elimina una deuda sin abonos y que no venga de una compra de usados.
  La baja es lógica (`deleted_at`) y queda auditada.
- En compras de usados, el administrador puede indicar `debt_amount` por
  equipo. Se crea una deuda por equipo y el egreso de caja en efectivo se
  reduce a `total - debt_total`.
- Al ingresar un dispositivo manualmente en el inventario, la casilla
  `has_debt` crea una deuda ligada al equipo. Requiere `debt_amount` mayor que
  cero y `debt_creditor_name`; `debt_due_date` y `debt_notes` son opcionales.
  Exige permiso `debts` y la respuesta `201` incluye el objeto `debt`.

### 8.15 Garantías

- **Quién:** permiso `warranties` (superadministrador, administrador y
  vendedor). El vendedor puede radicar, imprimir el ticket y hacer el cambio;
  el cambio de estado y la anulación también le pertenecen.
- **Venta registrada:** `warranty_service._find_sale` busca la línea del
  equipo vendido en una venta `completada` de la tienda. Para una venta previa
  a MONSTER, el flujo `is_pre_system` permite radicar con `sale_id` vacío.
  Ver [[docs/OPERACION_ACTUAL#Garantías de ventas anteriores al sistema]].
- **Vigencia:** `settings.warranty_days` de la tienda (o global), y si no hay
  fila, `Config.WARRANTY_DAYS` del `.env` → **365 días por defecto**. Se cuenta
  desde la fecha local de la venta (`_local_date` con la zona de la tienda), así
  que `warranty_expires_on = fecha_venta + días`.
- **Garantía vencida:** el `lookup` lo reporta (`in_warranty=false`, motivo con
  la fecha de vencimiento) y la radicación exige `allow_expired=true`. Un
  **vendedor nunca puede forzar una garantía vencida** (`409` incluso con
  `allow_expired`); sí el administrador y el superadministrador.
- **Radicado:** `GAR-<código tienda>-<secuencia>` con secuencia por tienda, en
  `warranty_claims.claim_number`. Un equipo solo puede tener **un reclamo
  abierto** (índice único parcial); duplicarlo da `409`.
- **El equipo vuelve al inventario:** al radicar, el `device` pasa a
  `status='en_stock'` y `repair_pending=true`, por lo que aparece en
  Mantenimientos → **pendientes de reparación**. Se registra un
  `device_events` de tipo `garantia`.
- **Estados:** `recibida → en_reparacion → lista → entregado`, más los
  terminales `cambiado` y `anulado`. `entregado` cierra con
  `outcome='reparado'` y devuelve el equipo a `vendido`; `lista` limpia
  `repair_pending`. Un reclamo cerrado no se reabre (`409`).
- **Cambio por equipo del inventario** (`exchange_device`):
  - Ambos lados se valoran por **`purchase_price` (costo de compra)**, nunca por
    el precio de venta. `credit_value` = costo del equipo recibido,
    `exchange_value` = costo del entregado.
  - `difference` es una **columna generada**
    `GREATEST(exchange_value - credit_value, 0)`: **solo se cobra la diferencia
    positiva**; si el entregado cuesta igual o menos, la diferencia es `0` y no
    se devuelve dinero.
  - Si `difference <> 0` la base exige `payment_method` (CHECK en la tabla) y el
    servicio exige el desglose. `efectivo`, `transferencia`, `tarjeta` o `mixto`.
  - Solo `efectivo` (o la parte en efectivo del mixto) genera un
    `cash_movements` de tipo **`ingreso`** con
    `reference_type='warranty_claim'` y `reference_id` = id del reclamo. La
    diferencia **no** se registra como venta: no crea fila en `sales`.
  - El equipo entregado pasa a `vendido` con su `device_events`; el recibido
    vuelve a `en_stock` + `repair_pending`. El reclamo cierra en `cambiado`.
  - `replacement_options` lista equipos `en_stock` de la tienda del reclamo y
    **excluye** el recibido, los `repair_pending` y los `debt_pending`.
- **Anulación** (`cancel_claim`): exige `reason` (≥3 caracteres), deja el equipo
  otra vez en `vendido` sin marca de reparación y anexa `[Anulado] <motivo>` a
  `notes`.
- **Costos ocultos al vendedor:** `_is_cost_hidden(actor)` es cierto para
  `vendedor`. `_mask_claim` pone `credit_value`/`exchange_value` en `null`, quita
  `purchase_price` de `device` y `replacement` y **conserva `difference`**, que
  es lo que el vendedor cobra en mostrador. Mismo criterio que
  `inventory_service._mask_costs`.
- **Ticket:** `/garantias/<id>/ticket` plantilla `warranty_ticket.html`, `?width=58|80`
  y `?auto=1` para imprimir al abrir. Ver §11.5.
- Audita `create_warranty_claim`, `update_warranty_claim`,
  `change_warranty_status`, `cancel_warranty_claim` y `exchange_warranty_device`.

### 8.16 Plante (capital de trabajo por tipo)

Servicio `services/capital_service.py`, API `/api/capital/*` (§9.19), pantalla en
Inventario → pestaña **Plante** (`frontend/js/inventory.js`, bloque `capital`).
Rediseñado el 2026-11-03 (§18.16) para que el plante sea la suma directa del
costo de compra del inventario en stock más el capital adicional aportado por el
administrador, deduciendo únicamente los conceptos específicos del negocio:

- **Dos bolsas independientes** (`store_capital.capital_type`): `equipos`
  (teléfonos, portátiles, tablets y relojes) y `accesorios` (todo lo no
  serializado). Hay una fila por `(store_id, capital_type)`; unicidad en la
  migración `20261102_add_store_capital.sql` + `20261103_add_extended_operations.sql`.
- **Cálculo automático de Stock:**
  - `equipos`: suma de `purchase_price` de todos los dispositivos en stock
    (`status='en_stock'`) de la tienda.
  - `accesorios`: suma de `quantity * cost` de todos los productos del catálogo
    con existencia (`stock_levels.quantity > 0`).
- **Capital adicional aportado por el admin (`admin_capital`):**
  - El administrador puede fijar o modificar el capital adicional en efectivo
    aportado al plante (`POST /api/capital/base` con `base_amount ≥ 0`).
  - **Total Plante:** `Costo de compra en stock + Capital adicional admin`.
- **Deducciones de Equipos (solamente):**
  1. *Compra de usados:* `purchases.total` acumulado de la tienda.
  2. *Costos de mantenimientos por garantía:* `maintenance_orders.cost` devueltos
     con `warranty_intake=true` o ligados a reclamos de garantía.
  3. *Costos de compra de dispositivos ingresados en inventario:* dispositivos
     cargados directamente (`purchase_price` de equipos en inventario no ligados
     a compras de usados).
  - **Plante Neto de Equipos:** `Total Plante − (Usados + Garantías + Ingresados)`.
- **Deducciones y control de Accesorios:**
  1. *Costos de compras de accesorios ingresados al inventario:* suma de entradas
     en `stock_movements`.
  2. *Accesorios regalados pendientes de pago:* suma acumulada de `gift_value` en
     ventas (`sale_items.is_gift=true`), registrados como pendientes de pagarse al
     plante de accesorios por el módulo de equipos.
  - **Plante Neto de Accesorios:** `Total Plante − Compras accesorios`.
- **Ajustes manuales y trazabilidad:**
  - El panel muestra con tarjetas de colores claros: Costo en stock, Capital
    adicional (editable), Total Plante, las deducciones específicas y el Plante Neto.
- **Permisos:** `position`, `base` y `movements` exigen `inventory`;
  `personal-expenses` cualquier usuario autenticado con `can_personal_expenses`.

### 8.17 Mantenimiento de equipos que no son del inventario

`maintenance_service.create_maintenance` con `is_external=true`
(`frontend/js/maintenance.js`, formulario "Equipo de afuera").

- **No pide datos de compra.** Obliga `customer_name` (2–150), `customer_phone`
  (validado), `external_brand`, `external_model`; `external_color`,
  `customer_document` y `external_serial` son opcionales/mínimos según el caso.
- `serial_kind ∈ imei|serial|codigo`. Con `imei` el `external_serial` debe ser
  un IMEI real de 15 dígitos (`validate_imei`); con `serial`/`codigo` se guarda
  tal cual (hasta 120).
- `device_id` queda en `NULL`: el equipo nunca tocó el inventario. La serialización
  expone `external_*`, `customer_*`, `serial_kind`, `invoice_path`.
- **Cobro al cliente:** `customer_charge ≥ 0` y `payment_method`
  (`efectivo|transferencia|tarjeta|mixto`). Al devolver la orden, si
  `customer_charge > 0` **y** el pago es `efectivo` se crea un
  `CashMovement(tipo='ingreso')` y su `id` se liga en
  `maintenance_orders.cash_movement_id`: el arreglo **entra al cuadre de caja del
  día**. Con transferencia/tarjeta no mueve caja. `return` permite corregir el
  cobro y el método en ese momento.
- **Garantía de un equipo vendido antes del sistema:** `warranty_intake=true`.
  Con `add_to_inventory=true` (requiere `warranty_intake`, si no `422`) se crea el
  `Device` con `purchase_price=0`, `sale_price` del dato recibido,
  `condition='recibido'`, `status='en_servicio'`, `serial_number` = el
  identificador del cliente y SKU/código autogenerados
  (`resolve_serial`: IMEI semilla o `TAB-`/`REL-`/`LAP-`). Si el IMEI ya existe,
  `409`. La observación queda con "Ingreso por garantía previa al sistema".
- **Factura imprimible del arreglo:** `GET /mantenimientos/<id>/factura`
  (plantilla `backend/templates/maintenance_invoice.html`, hoja A4 con botón de
  imprimir; `Cache-Control: no-store`). `maintenance_service.get_invoice_payload`
  cobra `customer_charge` en los externos y `cost` en los propios. Ver §11.6.
- **Reparación de un equipo del inventario:** al devolver,
  `device.purchase_price += cost`. El arreglo se suma al costo de compra, tal
  como lo pidió el requerimiento; el equipo sigue `en_stock`.
- **Tipos de reparación:** la migración `20261103` agrega **Cambio de flex**;
  batería, pantalla y tapa trasera ya vienen en `db/seed.sql` y se administran
  desde `/api/repair-types` (pantalla, tapa, flex con `default_hours=6`).

### 8.18 Gastos personales

`capital_service` + tabla `personal_expenses` (migración `20261103`) y la columna
`users.can_personal_expenses` (migración `20261104`).

- **Quién puede:** solo un usuario con `can_personal_expenses=true`. La bandera la
  prende el administrador en Usuarios (`#user-personal`, `frontend/js/users.js`);
  el propio usuario no puede editarse la bandera (`disabled` en su fila).
  Sin bandera, `assert_personal_expenses_allowed` responde `403`.
- **Qué es:** un retiro propio de dinero — se registra con `description`,
  `observation` (lo que es la deuda, para no confundirla con una deuda de tienda),
  `amount > 0`, `expense_date` (`AAAA-MM-DD`, hoy por defecto),
  `capital_type` y **`affects_plante`**, que el usuario elige al registrarla.
- `affects_plante=true` lo resta del plante del tipo indicado; `false` solo queda
  registrado. Las deudas de tienda normales no tocan el plante.
- **Visibilidad:** administrador y superadministrador ven todos los gastos de su
  alcance de tienda; los demás solo los suyos (`only_own`).
- Solo se elimina el propio gasto (`403` en caso contrario) y es borrado lógico
  (`deleted_at`). Audita `create_personal_expense` / `delete_personal_expense`.

### 8.19 Cuadre Pendientes: cierre aparte de los equipos con deuda

`services/debt_closing_service.py`, tabla `debt_closings` (única por
`(store_id, business_date)`), API `/api/debts/closings*` y panel **Cuadre
Pendientes** de la pestaña **Cierre** en Deudas (`frontend/js/debts.js`,
`frontend/html/debts.html`, objeto `closing`). Rehecho el 2026-11-03 para que
**arrastre** los pendientes en vez de mirar un solo día (§13.12): antes, una
venta con deuda definida tarde quedaba fuera del cuadre al día siguiente.

- **Fuente:** `sale_items.debt_pending=true` de las ventas `completadas`, con la
  zona horaria de la tienda (`func.timezone(...)`), o sea un ítem vendido hoy
  puede aparecer en el cierre de ayer si la tienda cambia de huso.
- **Acumulado, no diario:** el cuadre trae las ventas del día elegido **y** las
  de días anteriores que sigan sin cuadrar (`created_at <= Hasta`, con un
  `Desde` opcional). `get_closing` devuelve `accumulated: true`,
  `first_sold_date` (la venta más vieja incluida) y `from_date`; cada ítem trae
  `sold_date` y `days_open` (días que lleva pendiente), y la UI los muestra en la
  columna **Venta** ("hoy" / "hace N días").
- **Estado por ítem** (`STATE_LABELS`): `sin_deuda` ("Deuda por definir") si el
  equipo no tiene fila en `debts`; `pendiente` ("Deuda definida por pagar") si
  `balance > 0`; `pagada` si no. `counts` trae `{sin_deuda, pendiente, pagada}`.
- **Números del acumulado:** `calculated.total_amount` = suma de los valores
  pendientes de las líneas; `paid_amount` = `debt_payments` **creados hasta la
  fecha elegida** (mismo rango `Desde`/`Hasta`) para las deudas de esos equipos;
  `pending_amount = max(0, total − paid)`; `supplier_balance` = lo que realmente
  se le debe al proveedor (`Σ balance` de las deudas definidas), que es distinto
  del pendiente por definir porque ese todavía no tiene monto.
- **No entra** al cierre de caja del día ni al reporte de cobrados
  (`report_service._total_charged` excluye `debt_pending`) **ni al plante**
  (`capital_service._equipment_sales` excluye `debt_pending`): los equipos con
  deuda se cuadran solo aquí. El detalle del Excel los lista con estado
  **"Pendiente (deuda)"**, sin método de pago, y los obsequios como
  **"Obsequio"** (§13.11).
- `POST /api/debts/closings` recalcula y guarda (o actualiza) la fila con `notes`
  y `status ∈ abierta|cuadrada` (por defecto `cuadrada`). Requiere tienda: sin
  `store_id` responde `422` (`_single_store`), fecha inválida `400` (igual que
  `from_date` en `GET /closings/summary`).
- La pestaña permite **definir la deuda pendiente desde el cuadre**, reutilizando
  `POST /api/debts/pending-devices/<id>/define` (§8.3 y §9.17).
- Audita `close_debt_day` con `entity_type='debt_closing'` y deja `from_date`,
  `items` y los tres montos en los detalles.

### 8.20 Obsequios en la venta

`sales_service` (migración `20261103`: `sale_items.is_gift`,
`sale_items.gift_value`, `sales.gift_total`). Modelo actualizado el 2026-11-03
(§18.16) para que el obsequio descuente directamente del valor del teléfono vendido
y se registre como pendiente de pagarse al plante de accesorios:

- **Solo accesorios y requiere teléfono:** Marcar `is_gift=true` en una línea de equipo
  da `422`. Además, solo se permite obsequiar un accesorio si hay al menos un
  teléfono en la misma venta; si no hay equipos, la interfaz bloquea la selección y
  alerta al vendedor.
- **El valor del obsequio descuenta del teléfono:**
  - Al lado de la casilla "Obsequio" hay un campo numérico con el "Valor obsequio"
    (por defecto el precio de lista del accesorio, editable por el vendedor).
  - La línea regalada queda con `line_total=0`.
  - El valor del obsequio (`gift_value`) **se le resta al valor de venta del teléfono**
    (`line_total` del equipo se reduce por el valor del obsequio) tanto en la interfaz
    del POS en vivo como en el backend (`sales_service._prepare_items`).
- **Registro en el Plante de Accesorios:**
  - El valor del accesorio regalado queda registrado en el Plante de Accesorios como
    **"Accesorios regalados pendientes de pagárselo al plante de accesorios"**
    (`pending_gift_reimbursement`), reflejando el monto adeudado por el módulo de
    equipos al de accesorios.
- En caja: la venta se cobra por el valor neto resultante (el teléfono con el descuento
  del obsequio). En el Excel y ticket la línea obsequio aparece como "Obsequio".

### 8.21 Varias transferencias en una venta

`sales_service.TRANSFER_KEY_RE = ^transferencia(_\d+)?$`.

- `payment_breakdown` acepta **una clave `transferencia` o varias
  `transferencia_1`, `transferencia_2`, …**. Con una sola transferencia la clave
  es `transferencia` (compatibilidad con los comprobantes y el reporte viejos).
- Válida con `payment_method` `transferencia` o `mixto`; la suma de todas las
  partes debe cuadrar con el total de la venta (`422` con
  `payment_breakdown`). Ninguna transferencia entra a `expected_cash`: solo
  efectivo (§8.16).
- UI: el POS agrega filas "Transferencia 1, 2, …" con botón de quitar
  (`frontend/js/sales.js`, `transfers`), y el comprobante/factura las lista.

### 8.22 La caja cerrada bloquea la venta

`sales_service` consulta `cash_service.get_current` antes de preparar la venta:

- Si no hay apertura del día → `409` "La caja está cerrada. Abre la caja del día
  antes de vender." (`{"cash": "Registra la apertura de caja para poder vender."}`).
- Si la jornada está cerrada → `409` "La caja del día está cerrada. Reábrela
  antes de registrar ventas."
- El POS muestra el aviso y deshabilita el botón de cobrar; el bloqueo real está
  en el servicio, no en la interfaz.

### 8.23 Portátiles

Categoría **Portátiles** (serializada), tipo `laptop` en
`services/device_identity.category_kind`, catálogo editable en
`device_catalog_options` (migración `20261103`, sembrada con 12 marcas y sus
modelos).

- **Identificación:** el portátil **no necesita IMEI**; recibe un código interno
  `LAP-000001` (`resolve_serial` / `generated_prefix`). El serial de fábrica se
  guarda en `devices.serial_number` y `serial_label()` pasa a decir **"Código"**.
  La tabla `devices.imei` acepta `^[0-9]{15}$` o `^(TAB|REL|LAP)-[0-9]{6}$`.
- **Ficha técnica:** `processor`, `ram_gb (>0)`, `storage_gb (>0)`,
  `screen_inches (>0, NUMERIC(4,1))` y `serial_number`. `sim_type` queda `NULL`
  (un portátil no lleva SIM). Los valores fuera de rango dan `422`.
- **Son "equipos":** entran al plante de `equipos`, al mismo cierre, a la misma
  lógica de deuda/obsequio/talonario que un teléfono.
- **Catálogo editable** (`/api/device-catalog/options`, §9.20): marcas y modelos
  de portátil administrables desde el sistema, con `kind='laptop'` y
  `option_type ∈ brand|model`.
- **UI:** en Inventario y Compras el bloque de ficha técnica solo aparece cuando
  la categoría elegida es portátil (`#dev-specs`, `[data-specs-group]`); las
  marcas/modelos se toman de la BD cuando hay catálogo dinámico
  (`window.DeviceCatalog.setDynamicCatalog`). El admin los edita en
  Catálogo → tarjeta **Marcas y modelos de portátiles** (`#laptop-catalog`).

### 8.24 Móvil: barra superior y tablas legibles

`frontend/css/styles.css` (bloque final "Móvil"), `frontend/html/inventory.html`,
`frontend/js/inventory.js`.

- **Barra superior:** `.topbar` mide `calc(var(--topbar-h) + env(safe-area-inset-top))`
  con `padding-top: env(safe-area-inset-top)`, y **en ≤899px es `position: fixed`**
  (en iPhone el `sticky` convivía mal con la isla dinámica). Para que el contenido
  no quede debajo, `.app-shell` recibe el mismo `padding-top`. El `--topbar-h`
  sigue siendo `64px`, y los anclajes internos (`.pwa-update`, `.pos-side`,
  `.sidebar` en escritorio) usan la misma suma con `env(safe-area-inset-top)`.
- **Tablas en fichas:** cualquier `<div class="table-wrap is-cards">` se convierte
  en tarjetas apiladas en ≤760px: `thead` oculto, `tr` como bloque con borde y
  sombra, `td` en `flex` con la etiqueta tomada de `data-label` vía
  `::before { content: attr(data-label) }`. **El renderizador de cada tabla debe
  poner `data-label` en cada `<td>`**; sin etiqueta la celda se ve sin nombre.
- Las cinco tablas de Inventario llevan ya `is-cards` y sus etiquetas:
  plante (`#capital-movements`), gastos personales (`#personal-tbody`),
  existencias (`#stock-tbody`), dispositivos (`#devices-tbody`) y movimientos
  (`#movements-tbody`).
- En dispositivos la etiqueta de la segunda columna es dinámica
  (`window.DeviceCatalog.serialLabel`): "IMEI" para un teléfono y "Código" para
  `TAB-`/`REL-`/`LAP-`; el encabezado dice "IMEI / Código".

### 8.25 Dinero escrito a mano en el POS

El cajero escribe `10.000` como lo ve en pantalla (punto decimal para miles y
coma para centavos, formato `es-CO`). Un `<input type="number">` lee ese texto
como **diez**, no como diez mil: así nacía el "descuento que no funciona" y
quedaba registrado en otra magnitud.

- **Todos los campos de dinero del POS son `type="text"` con
  `inputmode="decimal"` y `autocomplete="off"`:** precio y descuento por línea
  (`frontend/js/sales.js`, `renderCart`) y los montos del pago mixto
  `#mixed-cash` / `#mixed-card` y de las transferencias
  (`frontend/html/sales.html` y `addTransferRow`).
- **`App.parseMoney(valor)`** (`frontend/js/app.js`) es el único lector:
  - El último separador manda y un grupo de exactamente **tres** dígitos después
    de él es de miles → `10.000`, `10,000`, `1.234.567` y `10000` valen diez mil
    / un millón doscientos treinta y cuatro mil quinientos sesenta y siete.
  - Dos dígitos después del separador son decimales → `10,50` y `10.50` valen
    diez con cincuenta.
  - Con los dos separadores presentes, el último es el decimal y el otro se
    quita como miles → `1.234,56` vale `1234.56`.
  - Un número ya venido como `number` se redondea a centavos; texto sin dígitos
    devuelve `NaN` y el campo **no aporta nada** al carrito.
- **`App.formatMoneyInput(valor)`** es el escritor: pinta el valor con separadores
  `es-CO` dentro del campo (`849999.82` → `849.999,82`) para que lo que se ve es
  lo que se relee igual.
- Al salir del campo (`change`) precio y descuento se normalizan con
  `formatMoneyInput`; si el descuento excede el valor bruto de la línea se recorta
  y avisa `El descuento se ajustó al valor del artículo.`
- Cada línea del carrito lleva su propio `data-key` (`kind:id`), y el handler
  busca la fila **por esa llave**, de modo que el descuento solo puede tocar la
  línea donde se escribió.
- El descuento de una línea obsequio está deshabilitado y forzado a `0` (§8.20).

### 8.26 Proveedores y su integración con Deudas

Servicios `services/purchase_service.py` y `services/debt_service.py`, API `/api/people*` (§9.16) y `/api/debts/by-supplier` (§9.17), pantalla `/proveedores` (`frontend/html/suppliers.html`, `frontend/js/suppliers.js`).

> [!important] Separación estricta entre Clientes y Proveedores (2026-11-05)
> Históricamente, la tabla `people` agrupaba a cualquier persona involucrada en el sistema. Al incorporar el módulo de proveedores, los clientes de las ventas de mostrador (compradores de teléfonos y accesorios) aparecían mezclados en los selectores de proveedores.
>
> Para solucionar esto definitivamente:
> 1. Se añadieron las columnas booleanas `is_supplier` (default `false`) e `is_customer` (default `true`) a la tabla `people`.
> 2. Todas las personas creadas desde el punto de venta (`sales_service._resolve_buyer`), préstamos o mantenimientos se marcan con `is_customer = true, is_supplier = false`.
> 3. Las personas creadas desde `/proveedores` o mediante el botón rápido de deudas se marcan con `is_supplier = true, is_customer = false`.
> 4. Los endpoints `/api/people?is_supplier=1` y `/api/debts/by-supplier?all=1` filtran con `Person.is_supplier.is_(True)` (más cualquier persona con deudas activas vinculadas en `debts.creditor_person_id`).
> 5. **Garantía:** Los clientes minoristas nunca aparecen en el selector de deudas ni en el directorio de proveedores.

- **Directorio de Proveedores (`/proveedores`):**
  - Ubicado en la barra lateral bajo la sección **ADMINISTRACIÓN**.
  - Permite gestionar el catálogo de proveedores mayoristas con:
    - `document_type`: `NIT`, `CC`, `CE` o `PAS`.
    - `document_number`: NIT o cédula única.
    - `first_name`: Nombre o Razón social de la empresa.
    - `phone`, `email`, `address`, `notes`.
  - Estadísticas en cabecera: **Total proveedores**, **Con saldo pendiente** y **Saldo total por pagar**.
  - Tarjetas con avatar, estado de deuda, saldo pendiente en rojo si adeuda, y botones para **Crear deuda**, **Ver deudas**, **Editar** y **Eliminar**.
- **Regla de eliminación protegida:**
  - `DELETE /api/people/<id>` verifica que el proveedor no posea deudas activas con saldo por pagar (`balance > 0`). Si existe saldo pendiente, la API bloquea el borrado con `409 Conflict`.
- **Integración con `/deudas`:**
  - Desglose interactivo en la pestaña principal de Deudas: tarjeta **«¿Cuánto le debo a cada proveedor?»** con saldo pendiente individual, monto total facturado y abonos.
  - Al hacer clic en **«Nueva deuda»**, el selector de acreedor `#debt-creditor-person` carga la lista separada en dos grupos:
    - `<optgroup label="Proveedores guardados">`: proveedores de la base de datos con su número de NIT/CC.
    - `<optgroup label="Acreedores de deudas anteriores">`: acreedores históricos que tenían deudas registradas solo con nombre de texto.
  - Botón directo **`+ Crear nuevo proveedor`** en el formulario de registro de deuda, que despliega un modal SweetAlert2 para registrar el proveedor sin abandonar la pantalla y lo preselecciona automáticamente.
- **Roles y Permisos:**
  - Permiso `"suppliers"` otorgado tanto a `superadministrador` como a `administrador`. El vendedor no tiene acceso a esta pantalla.

---

## 9. Catálogo de API

Prefijo global: `/api`. Todas las respuestas:

```json
{ "ok": true, "data": ... }
```

```json
{ "ok": false, "message": "Texto en español", "errors": { "campo": "detalle" } }
```

Códigos usados: `200`, `201`, `400`, `401`, `403`, `404`, `409`, `422`, `500`,
`503`.

### 9.1 Salud

| Método | Ruta | Acceso | Descripción |
| --- | --- | --- | --- |
| GET | `/api/health` | Público | `status`, `database` y `server_time`. La versión de PostgreSQL solo se incluye para un superadministrador autenticado. |

### 9.2 Autenticación

| Método | Ruta | Acceso | Descripción |
| --- | --- | --- | --- |
| POST | `/api/auth/login` | Público | Inicia sesión; setea cookies. Límite: 5 fallos por correo / 20 por IP en 15 min (`429`). |
| GET | `/api/auth/me` | Sesión | Usuario, permisos, CSRF y config. |
| POST | `/api/auth/logout` | Sesión | Cierra sesión y borra cookies. |
| POST | `/api/auth/change-password` | Sesión | Cambia la contraseña; reemite el JWT y revoca los demás. |

### 9.3 Tiendas

| Método | Ruta | Acceso |
| --- | --- | --- |
| GET | `/api/stores` | Sesión (devuelve solo la propia si no es superadmin) |
| GET | `/api/stores/<id>` | Sesión + acceso a la tienda |
| POST | `/api/stores` | Superadministrador |
| PUT | `/api/stores/<id>` | Superadministrador |
| DELETE | `/api/stores/<id>` | Superadministrador (borrado lógico) |

### 9.4 Usuarios

| Método | Ruta | Acceso |
| --- | --- | --- |
| GET | `/api/users` | Superadmin (todos) / Admin (vendedores de su tienda) |
| GET | `/api/users/<id>` | Superadmin / Admin sobre vendedores propios |
| POST | `/api/users` | Superadmin / Admin (solo vendedores) |
| PUT | `/api/users/<id>` | Superadmin / Admin (solo vendedores) |
| POST | `/api/users/<id>/reset-password` | Superadmin / Admin |
| DELETE | `/api/users/<id>` | Superadmin / Admin |

### 9.5 Catálogo

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/catalog/categories` | `catalog`, `inventory_view`, `purchases_used` o `labels` |
| POST | `/api/catalog/categories` | `catalog` |
| GET | `/api/catalog/categories/<id>` | `catalog` |
| PUT | `/api/catalog/categories/<id>` | `catalog` |
| DELETE | `/api/catalog/categories/<id>` | `catalog` |
| GET | `/api/catalog/products` | `catalog` |
| POST | `/api/catalog/products` | `catalog` |
| GET | `/api/catalog/products/<id>` | `catalog` |
| PUT | `/api/catalog/products/<id>` | `catalog` |
| DELETE | `/api/catalog/products/<id>` | `catalog` |

### 9.6 Inventario

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/inventory/summary` | `inventory` o `inventory_view` |
| GET | `/api/inventory/position` | `inventory` |
| GET | `/api/inventory/stock` | `inventory` o `inventory_view` |
| GET | `/api/inventory/movements` | `inventory` o `inventory_view` |
| POST | `/api/inventory/adjust` | `inventory` |
| PUT | `/api/inventory/min-stock` | `inventory` |
| GET | `/api/inventory/devices` | `inventory` o `inventory_view` |
| GET | `/api/inventory/devices/lookup` | `inventory`, `inventory_view`, `purchases` o `purchases_used` |
| POST | `/api/inventory/devices` | `inventory` |
| GET | `/api/inventory/devices/<id>` | `inventory` o `inventory_view` |
| PUT | `/api/inventory/devices/<id>` | `inventory` |
| GET | `/api/inventory/devices/<id>/events` | `inventory` o `inventory_view` |
| POST | `/api/inventory/scan` | `inventory` o `inventory_view` |

### 9.7 Personas y compras de usados

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/people` | `purchases`, `purchases_used`, `loans_request`, `debts` o `suppliers` (soporta `?search=`, `?is_supplier=1`, `?is_customer=1`, `?limit=`) |
| POST | `/api/people` | `purchases`, `purchases_used`, `loans_request`, `debts` o `suppliers` (acepta `is_supplier` e `is_customer`) |
| GET | `/api/people/<id>` | `purchases`, `purchases_used`, `loans_request`, `debts` o `suppliers` |
| PUT | `/api/people/<id>` | `purchases`, `debts` o `suppliers` |
| DELETE | `/api/people/<id>` | `purchases`, `debts` o `suppliers` (bloqueado con `409` si el proveedor tiene deudas con saldo > 0) |
| GET | `/api/purchases/used` | `purchases` o `purchases_used` |
| POST | `/api/purchases/used` | `purchases` o `purchases_used` |
| GET | `/api/purchases/used/<id>` | `purchases` o `purchases_used` |

### 9.8 Etiquetas

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/labels/config` | `labels` |
| GET | `/api/labels/candidates` | `labels` |
| POST | `/api/labels/print` | `labels` |

### 9.9 Ventas

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/sales/options` | `sales` |
| GET | `/api/sales/scan?code=` | `sales` |
| GET | `/api/sales` | `sales` |
| POST | `/api/sales` | `sales` |
| GET | `/api/sales/<id>` | `sales` |
| POST | `/api/sales/<id>/cancel` | `sales_cancel` |

`POST /api/sales` recibe `talonario_number` (obligatorio con equipos, ver
§8.6). `GET /api/sales?search=` lo incluye en la búsqueda.

Por ítem se acepta `is_gift` (obsequio de accesorio, §8.20) y el equipo vendido
con deuda se marca `debt_pending` (§8.19). `payment_breakdown` admite claves
`transferencia` y `transferencia_1…N` (§8.21). Sin caja abierta la venta se
rechaza con `409` (§8.22). Las respuestas exponen `gift_total`,
`debt_pending_total` y el desglose de transferencias.

### 9.10 Mantenimientos, técnicos y tipos de reparación

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/maintenance/options` | `maintenance` |
| GET | `/api/maintenance` | `maintenance` |
| POST | `/api/maintenance` | `maintenance` |
| GET | `/api/maintenance/pending-repairs` | `maintenance` |
| POST | `/api/maintenance/pending-repairs/<device_id>/clear` | `maintenance` |
| GET | `/api/maintenance/<id>` | `maintenance` |
| POST | `/api/maintenance/<id>/return` | `maintenance` |
| POST | `/api/maintenance/<id>/cancel` | `maintenance` |
| POST | `/api/maintenance/<id>/contact` | `maintenance` |
| POST | `/api/maintenance/<id>/postpone` | `maintenance` |
| GET/POST | `/api/technicians` | `technicians` |
| PUT/DELETE | `/api/technicians/<id>` | `technicians` |
| GET/POST | `/api/repair-types` | `repair_types` |
| PUT/DELETE | `/api/repair-types/<id>` | `repair_types` |

`POST /api/maintenance` acepta el modo externo (`is_external`, `external_brand`,
`external_model`, `external_color`, `serial_kind`, `external_serial`,
`customer_name`, `customer_phone`, `customer_document`, `customer_charge`,
`payment_method`, `warranty_intake`, `add_to_inventory`, `category_id`,
`sale_price`) descrito en §8.17. `POST /api/maintenance/<id>/return` recibe
`customer_charge` y `payment_method`, genera el `CashMovement` de ingreso cuando
aplica y suma `cost` al `purchase_price` del equipo propio. La serialización
expone `invoice_path = /mantenimientos/<id>/factura`.

### 9.11 Préstamos

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/loans/options` | `loans` o `loans_request` |
| GET | `/api/loans/scan?code=` | `loans` o `loans_request` |
| GET | `/api/loans` | `loans` o `loans_request` |
| POST | `/api/loans` | `loans` o `loans_request` |
| GET | `/api/loans/<id>` | `loans` o `loans_request` |
| POST | `/api/loans/<id>/confirm` | `loans` |
| POST | `/api/loans/<id>/return` | `loans` |
| POST | `/api/loans/<id>/pay` | `loans` o `sales` |
| POST | `/api/loans/<id>/cancel` | `loans` |

### 9.12 Alertas

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/alerts/summary` | `alerts` |
| GET | `/api/alerts` | `alerts` |
| POST | `/api/alerts/state` | `alerts` |

### 9.13 Dashboard, caja y reportes

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/dashboard` | `dashboard` |
| GET | `/api/cash/current` | `cash` |
| GET | `/api/cash/movements` | `cash` |
| GET | `/api/cash/closings` | `cash` |
| POST | `/api/cash/open` | `cash` |
| POST | `/api/cash/movements` | `cash` |
| POST | `/api/cash/close` | `cash` |
| POST | `/api/cash/reopen` | `cash` |
| GET | `/api/reports/sales` | `reports` |
| GET | `/api/reports/inventory` | `reports` |
| GET | `/api/reports/purchases` | `reports` |
| GET | `/api/reports/maintenance` | `reports` |
| GET | `/api/reports/loans` | `reports` |
| GET | `/api/reports/cash` | `reports` |
| GET | `/api/reports/export` | `reports` |

### 9.14 Configuración

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/settings/print` | `settings` |
| PUT | `/api/settings/print` | `settings` |

### 9.15 Páginas y PWA

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/` y `/home` | Inicio. |
| GET | `/login` | Login. |
| GET | `/tiendas` | Tiendas (solo superadmin). |
| GET | `/usuarios` | Usuarios. |
| GET | `/catalogo` | Catálogo. |
| GET | `/inventario` | Inventario. |
| GET | `/compras-usados` | Compras de usados. |
| GET | `/etiquetas` | Etiquetas. |
| GET | `/ventas` | Punto de venta. |
| GET | `/ventas/historial` | Historial de ventas. |
| GET | `/ventas/<id>/comprobante` | Comprobante Jinja2 (`?width=58|80`). |
| GET | `/ventas/<id>/factura.pdf` | Factura A4 en PDF (descarga, requiere sesión). |
| GET | `/mantenimientos` | Mantenimientos. |
| GET | `/mantenimientos/<id>/factura` | Factura A4 del arreglo (hoja imprimible en el navegador). |
| GET | `/tecnicos` | Técnicos. |
| GET | `/prestamos` | Préstamos. |
| GET | `/dashboard` | Dashboard. |
| GET | `/caja` | Caja. |
| GET | `/reportes` | Reportes. |
| GET | `/configuracion` | Configuración de impresión/etiquetas. |
| GET | `/dispositivos` | Configuración de impresoras y escáner. |
| GET | `/dispositivos/prueba` | Prueba de impresión térmica o de etiquetas. |
| GET | `/deudas` | Deudas por objeto y abonos. |
| GET | `/proveedores` | Directorio y administración de proveedores mayoristas. |
| GET | `/garantias` | Garantías: reclamos, radicación y cambios. |
| GET | `/garantias/<id>/ticket` | Ticket de recibo en garantía (`?width=58|80`, `?auto=1`). |
| GET | `/offline` | Página sin conexión. |
| GET | `/manifest.webmanifest` | Manifiesto PWA. |
| GET | `/sw.js` | Service worker (scope `/`). |
| GET | `/404` | Página no encontrada. |

### 9.16 Dispositivos

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/devices` | `devices` |
| PUT | `/api/devices/<device_type>` | `devices` |
| POST | `/api/devices/<device_type>/tested` | `devices` |
| DELETE | `/api/devices/<device_type>` | `devices` |

`device_type` ∈ `thermal_printer`, `label_printer`, `scanner`. La selección se
guarda por usuario en `user_devices`; no usa `store_id`. Detalle de campos y
respuesta en `docs/UI_CONTRACT.md` §2.21.

### 9.17 Deudas

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/debts` | `debts` |
| GET | `/api/debts/summary` | `debts` |
| GET | `/api/debts/by-supplier` | `debts` o `suppliers` (soporta `?all=1` y `?store_id=`) |
| POST | `/api/debts` | `debts` |
| GET | `/api/debts/pending-devices` | `debts` |
| POST | `/api/debts/pending-devices/<device_id>/define` | `debts` |
| GET | `/api/debts/closings/summary` | `debts` |
| GET | `/api/debts/closings` | `debts` |
| POST | `/api/debts/closings` | `debts` |
| GET | `/api/debts/<id>` | `debts` |
| PUT | `/api/debts/<id>` | `debts` |
| DELETE | `/api/debts/<id>` | `debts` |
| POST | `/api/debts/<id>/payments` | `debts` |

`GET /api/debts` acepta `store_id`, `search`, `status`, `creditor_person_id` y `limit`.
`GET /api/debts/by-supplier` agrupa los saldos adeudados por proveedor; con `all=1` incluye además a los proveedores registrados en `people` sin deuda pendiente y excluye rigurosamente a los clientes de ventas. El detalle de
campos, estados y respuesta está en `docs/UI_CONTRACT.md` §2.22. Las compras de
usados exponen `debt_total` y `debt_count` en su serialización. El cierre acepta
`store_id` (obligatorio: `422` sin tienda) y `business_date` (`AAAA-MM-DD`; con
fecha inválida `400`). La serialización de un cierre incluye `store_name`,
`total_amount`, `paid_amount`, `pending_amount`, `status`, `closed_at` y
`closed_by`; los ítems del día traen `state` (`sin_deuda|pendiente|pagada`),
`state_label`, `serial_label`, `customer`, `debt` y `pending_value`.

### 9.18 Garantías

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/warranties` | `warranties` |
| GET | `/api/warranties/summary` | `warranties` |
| GET | `/api/warranties/lookup` | `warranties` |
| POST | `/api/warranties` | `warranties` |
| GET | `/api/warranties/<id>` | `warranties` |
| PUT | `/api/warranties/<id>` | `warranties` |
| POST | `/api/warranties/<id>/status` | `warranties` |
| POST | `/api/warranties/<id>/cancel` | `warranties` |
| GET | `/api/warranties/<id>/replacement-options` | `warranties` |
| POST | `/api/warranties/<id>/exchange` | `warranties` |

- `GET /api/warranties` acepta `store_id`, `search` (radicado, IMEI, cliente o
  venta), `status` (`abiertos` agrupa los no cerrados) y `limit` (1-500, por
  defecto 200).
- `GET /api/warranties/summary` devuelve contadores por estado,
  `difference_charged` y `open_count` del alcance de la tienda.
- `GET /api/warranties/lookup?imei=` responde la ficha del equipo, la venta
  origen, `sold_on`, `warranty_days`, `warranty_expires_on`, `days_left`,
  `in_warranty`, `reason`, `open_claim`, `previous_claims`, cliente precargado y
  `purchase_price` (solo si el rol no está enmascarado). `404` si el código no
  existe.
- `POST /api/warranties` recibe `device_id` (o `imei`), `sale_id` opcional,
  `customer_name`, `reported_fault` (obligatorio, ≥3 caracteres), `person_id`
  opcional, `notes`, `allow_expired` y `warranty_days` opcional para
  sobrescribir la cobertura de ese reclamo. Responde `201` con el reclamo y su
  `ticket_path`.
- `POST /api/warranties/<id>/status` recibe `status` y `notes`;
  `POST .../cancel` recibe `reason` obligatorio.
- `GET .../replacement-options` responde la lista con `difference` por equipo;
  el vendedor recibe las diferencias sin los costos.
- `POST .../exchange` recibe `replacement_device_id`, `notes` y, cuando la
  diferencia es positiva, `payment_method` y `payment_breakdown` (obligatorio,
  `422` si falta).
- Las páginas `/garantias` y `/garantias/<id>/ticket` están en §9.15 y §11.5.

### 9.19 Plante y gastos personales

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/capital/position` | `inventory` |
| POST | `/api/capital/base` | `inventory` |
| GET | `/api/capital/movements` | `inventory` |
| POST | `/api/capital/movements` | `inventory` |
| DELETE | `/api/capital/movements/<id>` | `inventory` |
| GET | `/api/capital/personal-expenses` | autenticado (sin la bandera, solo lista) |
| POST | `/api/capital/personal-expenses` | `users.can_personal_expenses` |
| DELETE | `/api/capital/personal-expenses/<id>` | `users.can_personal_expenses` y dueño del gasto |

- `capital_type` (`equipos` por defecto, `accesorios`) se manda por query string
  en los `GET` y en el cuerpo en los `POST`; cualquier otro valor da `422`.
- `GET /position` responde `base`, `movements.{sales, sales_cash, gifts,
  gift_units, gift_discount, repairs_charged, repairs_charged_cash, repair_costs,
  manual_income, manual_expense, personal}`, `current`, `cash`, `drawer_cash`,
  `drawer_open_stores`, `suggested_base`, `fixed`, `partial`, `stores`,
  `stores_with_plante`, `stores_without_plante`, `stores_detail[]`, `fixed_at`,
  `fixed_by` y `notes`. `current` y `cash` son `null` si ninguna tienda tiene
  plante fijado.
- `POST /base` recibe `store_id`, `capital_type`, `base_amount ≥ 0` (obligatorio,
  `422` si falta) y `notes` (≤500). Devuelve `previous_base_amount`.
- `POST /movements` recibe `store_id`, `capital_type`,
  `movement_type ∈ ingreso|egreso|ajuste`, `amount > 0` y `concept`
  (obligatorio, ≤200). La serialización agrega `signed_amount`.
- `POST /personal-expenses` recibe `description` (obligatorio ≤200),
  `observation` (≤1000), `amount > 0`, `expense_date` (`AAAA-MM-DD`, `400` si no),
  `capital_type` y `affects_plante`. Sin la bandera del usuario responde `403`.
- `GET /personal-expenses` es para cualquier autenticado pero limita el listado a
  los gastos propios salvo para administrador y superadministrador. `limit` 1-500
  (por defecto 200). `DELETE` exige la bandera y que el gasto sea propio (`403` si
  es de otro usuario).

### 9.20 Catálogo de marcas y modelos de portátiles

| Método | Ruta | Permiso |
| --- | --- | --- |
| GET | `/api/device-catalog/options` | `catalog`, `inventory`, `inventory_view` o `purchases_used` |
| POST | `/api/device-catalog/options` | `catalog` |
| PUT | `/api/device-catalog/options/<id>` | `catalog` |
| DELETE | `/api/device-catalog/options/<id>` | `catalog` |

- `GET` acepta `kind` (`laptop` por defecto si viene vacío), `brand` (filtra por
  marca: devuelve la fila de la marca **y** sus modelos) y `include_inactive=1`.
  Responde `{kind, brands:[…], models:[…], options:[…]}` —`options` es la lista
  plana en el orden de la consulta (`option_type`, marca, nombre)— con
  `{id, kind, option_type, brand, name, is_active}` en cada elemento.
  `catalog.js` usa `options` para pintar la tabla de marcas y modelos.
- `POST` recibe `kind`, `option_type`, `name` y `brand` (obligatorio para
  `model`). Marca repetida → `409`; modelo sin marca conocida o
  `option_type` inválido → `422`. Responde `201`.
- `PUT` cambia `name`/`brand`/`is_active`; `DELETE` es borrado lógico
  (`is_active=false` + `deleted_at`), por eso el registro desaparece del
  catálogo normal pero sigue con `include_inactive=1`.
- El servicio hace `db.flush()` explícito en `update_option` y `delete_option`
  (la sesión corre con `autoflush=False`); sin él los cambios no se ven dentro
  de la misma petición. Ver §14.

---

## 10. Frontend (HTML, CSS, JS)

### 10.1 Página → JavaScript

| Página | HTML | JS principal |
| --- | --- | --- |
| Login | `login.html` | `login.js` |
| Inicio | `home.html` | `home.js` |
| Tiendas | `stores.html` | `stores.js` |
| Usuarios | `users.html` | `users.js` |
| Catálogo | `catalog.html` | `catalog.js` |
| Inventario | `inventory.html` | `inventory.js` + `device-catalog.js` |
| Compras usados | `purchases.html` | `purchases.js` + `device-catalog.js` |
| Deudas | `debts.html` | `debts.js` |
| Garantías | `warranties.html` | `warranties.js` |
| Etiquetas | `labels.html` | `labels.js` + `code128.js` |
| Ventas | `sales.html` | `sales.js` |
| Historial | `sales_history.html` | `sales_history.js` |
| Mantenimientos | `maintenance.html` | `maintenance.js` |
| Técnicos | `technicians.html` | `technicians.js` |
| Préstamos | `loans.html` | `loans.js` |
| Dashboard | `dashboard.html` | `dashboard.js` |
| Caja | `cash.html` | `cash.js` |
| Reportes | `reports.html` | `reports.js` |
| Configuración | `settings.html` | `settings.js` |
| Dispositivos | `devices.html` | `devices.js` |
| Prueba de impresión | `device_test.html` | `device_test.js` + `code128.js` |
| Offline | `offline.html` | `offline.js` |
| 404 | `404.html` | — |

Todas las páginas autenticadas cargan `app.js`, `shell.js`, `alerts.js` y `pwa.js`
con el parámetro de versión. El JS propio de la página también lo lleva en la
mayoría de los casos (hoy los 147 enlaces están en `20261103c`, la misma etiqueta
que `frontend/sw.js`):

```html
<script src="/js/app.js?v=20261103c"></script>
<script src="/js/shell.js?v=20261103c"></script>
<script src="/js/alerts.js?v=20261103c"></script>
<script src="/js/<pagina>.js?v=20261103c"></script>
<script src="/js/pwa.js?v=20261103c"></script>
```

Excepciones actuales (no llevan `?v=`): `SweetAlert.js`, `login.js` y
`offline.js`. `login.html`, `offline.html` y `404.html` no cargan el shell;
`login.html` sí carga `app.js` para usar `App.api()`.

`device-catalog.js` define `window.DeviceCatalog` con marcas, modelos por tipo y
colores, más una capa dinámica leída de la BD. Inventario y Compras lo usan con
`bindForm(...)` para encadenar:

1. **Categoría** → deduce el tipo con `kindOfCategory`: tablet si el nombre
   contiene *tablet / ipad / pad*, reloj si contiene *reloj / watch*, portátil si
   contiene *portátil / portatil / laptop / macbook / notebook*, teléfono si
   contiene *teléfono / celular / phone*. Si no reconoce el nombre, muestra
   todos los modelos de la marca.
2. **Marca** → solo las marcas que tienen modelos de ese tipo.
3. **Modelo y color** → listas propias de la marca; memoria según el tipo
   (relojes 8–64 GB, teléfonos y tablets 8 GB–1 TB).
4. Toda lista termina en **«Otro…»**, que muestra un campo de texto para
   valores fuera del catálogo (marca desconocida → modelo y color a mano).

Las categorías `por_cantidad` (fundas, vidrios, cargadores, audífonos) no usan
este catálogo: no registran equipos con IMEI.

`DeviceCatalog` también resuelve la identidad del equipo y expone:

- `allowsGeneratedSerial(categoryName)`: verdadero para tablet, reloj o portátil.
- `isGeneratedSerial(value)`: `^(TAB|REL|LAP)-\d{4,9}$` sin distinguir mayúsculas.
- `serialLabel(value)`: `'Código'` o `'IMEI'`.
- `generatedPrefix(categoryName)`: `TAB`, `REL` o `LAP`.
- `setDynamicCatalog(kind, payload)` / `hasDynamicCatalog(kind)`: cargan el
  catálogo guardado en `device_catalog_options` (respuesta de
  `GET /api/device-catalog/options`, §9.20). Las marcas y modelos dinámicos se
  muestran **antes** que los estáticos y `apply()` / `syncDependents()` aceptan
  una marca dinámica aunque no esté en la lista estática.
- `setSelectOrOther(select, otherInput, value)`: pone el valor en la lista o en
  el campo «Otro…» cuando no está en el catálogo.
- `apply(fields, device)`: aplica un equipo existente al formulario (categoría,
  marca, modelo, color y memoria) reactivando la cascada. Lo usan Inventario y
  Compras después del lookup.

El catálogo dinámico de portátiles se carga **perezosamente** y una sola vez por
página (`ensureLaptopCatalog`, con una bandera `tried` para no reintentar si
falla). Al terminar, relanza el `change` de la categoría para que la cascada
re-dibuje con los datos nuevos. Si el backend responde `403` o error, la marca y
el modelo se pueden escribir a mano.

Flujo de auto-relleno (inventario y compras de usados):

1. El campo se rotula **IMEI / Código**. El `*` y la ayuda cambian según la
   categoría: teléfono exige 15 dígitos; tablet/reloj/portátil avisa que el
   código se generará (`TAB-` / `REL-` / `LAP-`).
2. Al escribir 15 dígitos o un código `TAB-`/`REL-`/`LAP-` se espera 450 ms
   (`App.debounce`) y se llama `GET /api/inventory/devices/lookup`.
3. Si el equipo existe, se rellenan los campos y aparece una nota: en verde
   «se reactivará al guardar» si está `vendido`, en rojo «ya está registrado»
   para cualquier otro estado.
4. Si el IMEI no existe o no tiene longitud completa, no se consulta nada.
5. En Compras, el lookup se ejecuta por cada ítem agregado (`Equipo #n`) y no
   pisa la deuda ni el costo escritos; solo los datos descriptivos.

#### Ficha técnica de portátiles en el frontend

Solo aparece si la categoría seleccionada se clasifica `laptop`; así editar un
teléfono nunca manda `null` sobre los campos de un portátil.

- Inventario: bloque `#dev-specs` (oculto por defecto) con `#dev-serial-number`,
  `#dev-processor`, `#dev-ram`, `#dev-storage`, `#dev-screen`. `syncSpecsMode()`
  lo muestra u oculta al cambiar la categoría y al abrir el modal; `readSpecs()`
  agrega las cinco claves al payload **únicamente si el bloque está visible** y
  `fillSpecs(device)` las precarga al editar. `showScanResult` y el detalle del
  escáner muestran Procesador / RAM / Almacenamiento / Pantalla / Serial.
- Compras: cada fila lleva su `[data-specs-group]` con
  `data-field="serial_number|processor|ram_gb|storage_gb|screen_inches"`;
  `syncItemSpecsMode(node)` limpia el grupo cuando la fila deja de ser portátil,
  `lookupItemImei` precarga la ficha y `collectItems` solo incluye las cinco
  claves del ítem cuyo grupo está visible.
- Catálogo (`catalog.js` + `catalog.html`): tarjeta `#laptop-catalog` con la
  tabla `#laptop-tbody`, `#btn-new-laptop-brand`, `#btn-new-laptop-model` y los
  botones por fila (`Editar` / `Modelo` / `Eliminar`). Se oculta sola si
  `/api/device-catalog/options?kind=laptop&include_inactive=1` responde `403`.

### 10.2 Núcleo `App` (`frontend/js/app.js`)

Expone `window.App` con:

- `App.api(path, options)`: fetch con cookies, CSRF, timeout y errores.
- `App.initShell()`: carga `/api/auth/me`, pinta el shell y permisos.
- `App.guard(permiso)`: bloquea y redirige si el rol no tiene permiso.
- `App.can(permiso)`: consulta local de permisos.
- `App.state`: usuario, permisos, tienda actual y configuración.
- `App.isSuper()`, `App.isAdmin()`.
- `App.currentStoreId()`, `App.setStoreId()`, `App.withStoreQuery()`.
- `App.initStorePicker(selectId, onChange, settings)`: selector de tienda.
- `App.formatMoney()`, `App.formatDateTime()`, `App.escapeHtml()`.
- `App.roleLabel()`, `App.initials()`, `App.debounce()`.
- Traductores de estados: `deviceStatusLabel`, `conditionLabel`,
  `movementLabel`, `paymentLabel`, `controlTypeLabel`, `saleStatusLabel`,
  `maintenanceStatusLabel`, `loanStatusLabel`, `loanTypeLabel`,
  `alertStatusLabel`, `alertTypeLabel`, `eventLabel`.
- UI: `App.fire()` (SweetAlert2), `App.toast()`, `App.confirm()`,
  `App.loading()`, `App.closeLoading()`, `App.showError()`.
- `App.setAlertCount()` para la campana.

### 10.3 Shell y navegación

- Sidebar con enlaces y `data-permission` / `data-route`.
- El menú se oculta según permisos (`applyPermissions()`).
- Sidebar plegable en escritorio y deslizable en móvil, con animación suave.
- Sin scroll horizontal en ninguna pantalla.
- Selector de tienda:
  - Superadmin: “Todas las tiendas” o una tienda.
  - Admin/vendedor: fija a su tienda.
- La tienda seleccionada se guarda en `sessionStorage` (`monster_store_id`).
- La campana de alertas está en el shell y se actualiza con `alerts.js`.
- El pie del sidebar muestra la versión (`v0.6 · Fase 6 de 6`) y el botón
  **Instalar app**.
- **Tema 2026 · «Bisel»** (`frontend/css/theme.css`): capa de diseño cargada
  después de `styles.css` (y de `loginplantilla.css` en el login). No reemplaza
  la hoja original; ajusta tokens, tipografía, barra superior, riel oscuro,
  tarjetas, formularios, tablas, modales y login. La dirección es la de un
  aparato: bisel negro (barra superior + riel lateral), superficie de papel
  cálida `#f2f2ee` y el amarillo `#f5e400` como única señal luminosa; el rojo
  `#e11d2e` queda reservado para la acción principal y lo destructivo.
- **Login** (`login.html` + `loginplantilla.css`): misma barra superior que la
  app (marca, «Acceso al sistema», chips de COP y versión), riel negro de marca
  con el wordmark y cuatro especificaciones, y tarjeta de papel con sello
  «Personal autorizado». En móvil se oculta el riel y la barra superior
  conserva la marca. El diseño vive en `loginplantilla.css`; `theme.css` ya no
  redefine el login.
- **Modales y cifras**: SweetAlert toma los botones del tema (fantasma para
  cancelar, rojo para confirmar) y sus iconos usan los estados del sistema
  (`--danger`, `--warning`, `--info`, `--muted`, `--success`), no la paleta de
  la librería. Los totales (`#purchase-total`, `#loan-total-preview`) van en
  monoespaciada tabular sobre papel, con regla de tinta a la izquierda.
- **Campos numéricos**: sin flechitas nativas (`appearance: textfield` y
  `::-webkit-inner-spin-button` anulados). Los importes se redondean a pesos
  enteros porque COP no usa centavos.
- **Marca**: el logo se reconstruye en HTML/CSS con el wordmark hueco `MONSTER`
  y un teléfono en lugar de la «o». Usa Poppins 800 autoalojada
  (`frontend/fonts/poppins-800-latin.woff2`) con `-webkit-text-stroke` y un SVG
  en línea; en el shell se usa una insignia de teléfono amarilla + wordmark
  sólido. No se guarda una imagen del logo como asset.
- **Shell interactivo** (`frontend/js/shell.js`): agrupa los mismos enlaces de
  `#main-nav` en Operación, Inventario, Servicio y Administración (Proveedores y Deudas
  viven en Administración, justo después de Préstamos; Garantías vive en Servicio junto
  a Mantenimientos, Técnicos y Préstamos), agrega iconos (`ROUTE_ICONS` tiene entradas para
  `/proveedores`, `/deudas`, `/garantias`), una paleta de búsqueda (`Ctrl/Cmd + K` o `/`)
  y la barra inferior móvil (Inicio, Ventas, Inventario, Menú). Mueve los nodos existentes, no los clona,
  para conservar `data-permission`, `data-route` y `applyPermissions()`.
- **Inicio** (`/home`): encabezado con CTA de venta, franja de estado del sistema
  (PostgreSQL, hora y versión), accesos rápidos agrupados por área, tarjeta de
  sesión, tarjeta de usuarios y estado del proyecto dentro de un `<details>`.
  Conserva todos los ids que consume `home.js`.
- La barra inferior y la paleta respetan los enlaces ocultos por permisos y los
  grupos vacíos se ocultan solos.
- Tipografía: Bricolage Grotesque autoalojada en
  `frontend/fonts/bricolage-grotesque-latin.woff2` para títulos y cifras, y
  Poppins 800 solo para el wordmark; el cuerpo usa la pila del sistema y las
  cifras usan `font-variant-numeric: tabular-nums`.

### 10.4 Convenciones de UI

- Etiquetas visibles en español; código en inglés `snake_case`.
- Mobile-first; probar a 390×844 y escritorio 1366/1440.
- Tablas con scroll interno en móvil, nunca en el `body`. Si la tabla se ve mejor
  como fichas, se le pone `class="table-wrap is-cards"` y el renderizador debe
  etiquetar cada `<td>` con `data-label` (§8.24); las dos cosas van juntas.
- Formularios con validación HTML + validación backend.
- Errores con SweetAlert2 y mensajes claros.
- Dinero con separadores de miles y moneda COP.
- Fechas en zona horaria de la tienda.
- No renombrar ids ni atributos `data-*` documentados en
  `docs/UI_CONTRACT.md`: son contrato entre HTML y JS.
- Las clases CSS sí pueden cambiar.
- El tema vive en `theme.css` y `shell.js`; si se cambia un id del contrato,
  actualizar HTML, JS y el contrato en el mismo cambio.
- Paleta: rojo `#e11d2e` para acciones, negro `#0a0a0b` para el bisel de
  navegación y amarillo `#f5e400` para la marca. No introducir nuevos colores
  fuera de los tokens de `theme.css`.
- Los `input[type="number"]` no muestran las flechitas del navegador: se
  ocultan en `theme.css`. Para cantidades se escribe o se usan los botones
  `+`/`−` del carrito.
- Los importes se guardan y se muestran en **pesos enteros** (COP sin
  centavos). Redondear con `Math.round` al construir o editar el valor; nunca
  dejar que una resta de precio y costo escriba ruido de coma flotante en un
  campo (`349999,81999999995`).
- Un **total en pantalla** debe sumar lo que el usuario ya escribió, no solo
  las filas que pasan la validación. La validación completa se ejecuta al
  guardar.
- Los modales usan los botones y los iconos del tema; no dejar los grises y
  azules por defecto de SweetAlert.

### 10.5 Contrato DOM

`docs/UI_CONTRACT.md` documenta por pantalla:

- IDs estables.
- Atributos `data-*`.
- Endpoints usados.
- Reglas de visibilidad por rol.
- Reglas del contrato final (sección 4).

Antes de tocar HTML/JS, revisar ese archivo. Si un id debe cambiar, actualizar
HTML, JS y el contrato en el mismo cambio.

---

## 11. PWA e impresión

### 11.1 PWA

- `frontend/manifest.webmanifest`:
  - `id` y `start_url`: `/home`.
  - `display`: `standalone`.
  - Iconos 192, 512 y maskable.
  - Shortcuts a ventas, inventario y préstamos.
- `frontend/sw.js`:
  - Versión `monster-20261102c`.
  - Precarga: offline, favicon, manifest, iconos y las fuentes de marca
    (Bricolage Grotesque y Poppins 800).
  - Navegación: red primero; si falla, `/offline`.
  - Estáticos: stale-while-revalidate.
  - API: siempre red, nunca caché.
  - HTML autenticado: nunca caché.
- `frontend/js/pwa.js`:
  - Registra el service worker.
  - Inyecta **Instalar app** en `.sidebar-footer`.
  - En iOS muestra instrucciones de Safari (“Compartir → Agregar a pantalla de
    inicio”).
  - Banner de sin conexión (`#offline-banner`).
  - Aviso de actualización (`#pwa-update`).
- La instalación requiere `localhost` o HTTPS.
- `app.py` sirve `manifest.webmanifest` y `sw.js` con `Cache-Control: no-cache`
  y `Service-Worker-Allowed: /`.

### 11.2 Comprobante

- Ruta: `/ventas/<id>/comprobante`.
- Plantilla: `backend/templates/receipt.html`.
- Ancho: 58 u 80 mm según `settings.ticket_width_mm` de la tienda.
- Override temporal: `?width=58` o `?width=80`.
- Garantía: `settings.warranty_text`.
- Renderizado en servidor con Jinja2; `Cache-Control: no-store`.
- El payload lo arma `sales_service.get_receipt_payload()`.
- El serial de cada línea se rotula con `item.serial_label` (`IMEI` o `Código`)
  y solo se repite en la descripción cuando no está ya incluido.

### 11.3 Etiquetas

- Configuración: `json/label_sizes.json`.
- Render en navegador con `labels.js` + `code128.js`.
- Impresión según tamaño y columnas.
- Tamaño por defecto: `settings.label_size`.
- La etiqueta incluye estado/condición, color, memoria, batería, IMEI/código,
  precio y código de barras.
- `labels.js` lee `candidate.serial_label` para rotular **IMEI** o **Código**;
  nunca deduce el tipo por la longitud en el cliente.
- Equipos nuevos muestran “Nuevo”.
- Etiqueta inmediata: al crear un equipo/producto, queda disponible en
  `/api/labels/candidates` sin recargar el servidor.
- Hoja de impresión: `labels.js` inyecta `@page { size: <ancho>mm <alto>mm;
  margin: 0 }` con el tamaño elegido (regla a nivel raíz, no dentro de
  `@media print`, porque Chrome la ignora ahí). `.print-area` toma el ancho del
  tamaño (`--print-w`) para que entre una etiqueta por página.
- En `@media print` se ocultan `.swal2-container` y `.offline-banner` y el
  `body` pierde `min-height: 100vh`; si no, los avisos flotantes y el alto de
  pantalla generan páginas en blanco (una etiqueta desperdiciada por página).

### 11.4 Dispositivos

- Página: `/dispositivos` (`devices.html` + `devices.js`), permiso `devices`
  para superadministrador, administrador y vendedor.
- Página de prueba: `/dispositivos/prueba?type=<tipo>&name=<nombre>&width=<mm>&auto=1`.
- Persistencia: tabla `user_devices`, una fila por `(user_id, device_type)`.
- Detección: `navigator.usb` (WebUSB), `navigator.serial` (Web Serial) y
  `navigator.hid` (WebHID). Requiere Chrome/Edge de escritorio y `localhost` o
  HTTPS.
- Respaldo: opción **Impresora instalada en Windows (diálogo del sistema)** y
  **Escáner USB tipo teclado**.
- Windows y WebUSB: una impresora USB de clase 07 (servicio `usbprint`) queda
  reservada por el driver de impresión. Chrome y Edge no la muestran en
  `requestDevice()` y `open()` falla. No es un fallo de la app: la impresión
  siempre sale por el diálogo del sistema.
- Selección por defecto: si la impresora guardada o detectada sigue visible en el
  navegador se respeta; si ya no está visible (driver de Windows) o no hay nada
  guardado, se ofrece **Impresora instalada en Windows**. La elección manual del
  usuario manda sobre ese respaldo (`local.picked`), y el equipo guardado sigue
  en la lista para volver a elegirlo.
- Prueba de impresión: `window.print()` en la página de prueba; el usuario
  confirma «La prueba salió bien» y se registra `POST /api/devices/<tipo>/tested`.
- Prueba de escáner: casilla `#scanner-test-input`, Enter confirma y registra el
  código, longitud y milisegundos.
- Limitación: el navegador no puede preseleccionar la impresora de Windows; el
  usuario la elige en el diálogo. La selección guardada sirve para identificar y
  probar el equipo.

### 11.5 Ticket de garantía

- Ruta: `/garantias/<id>/ticket` (requiere sesión y permiso `warranties`).
- Plantilla: `backend/templates/warranty_ticket.html`, la segunda plantilla
  Jinja2 del proyecto junto a `receipt.html`.
- Ancho: sale de `settings.ticket_width_mm` de la tienda del reclamo; override
  con `?width=58` o `?width=80` y con el conmutador de la propia página.
- Impresión automática: `?auto=1` (es lo que usa el botón **Imprimir ticket**).
  El diálogo nativo de impresión **bloquea la pestaña** hasta que alguien la
  cierra; en pruebas automatizadas abre sin `auto=1`.
- Payload: `warranty_service.get_ticket_payload(db, actor, claim_id, width_override)`.
  Aplica la misma máscara de costos que la API: el vendedor imprime sin valores
  de compra.
- Bloques: cabecera de tienda, radicado `GAR-…`, banda de estado (`Recibida` no
  pinta banda; `cambiado`, `entregado` y `anulado` sí), cliente con documento,
  equipo recibido con IMEI/código y falla, cobertura (venta origen, días y
  `Cubre hasta`) y, cuando hay cambio, **Equipo entregado en cambio** con valor
  recibido, valor entregado, diferencia pagada y forma de pago.
- El texto de `settings.warranty_text` se imprime tal cual; en el bloque de
  anulación se le quita el prefijo `[Anulado] ` que el servicio agrega a
  `notes`, para no repetir la palabra dos veces en el ticket.
- Filtros Jinja reutilizados: `cop` y `payment_label`; `/js/receipt.js` da el
  comportamiento de los botones Imprimir/Cerrar/58-80.
- `Cache-Control: no-store, no-cache, must-revalidate`.

### 11.6 Factura del arreglo

`GET /mantenimientos/<id>/factura` → plantilla
`backend/templates/maintenance_invoice.html`, construida por
`maintenance_service.get_invoice_payload(db, actor, order_id)`.

- **Una sola hoja A4** (`.sheet { width: 210mm }`) con botón Imprimir/Cerrar en
  pantalla y `@media print` sin sombras ni márgenes. No admite `?width=`: a
  diferencia del comprobante y del ticket de garantía, la factura es A4 porque se
  entrega foliada.
- **Base del cobro:** `customer_charge` en las órdenes externas (el equipo llegó
  de afuera) y `cost` en las internas (lo que se le paga al técnico se traslada
  al cliente). Por eso el plante muestra el cobro externo (§8.16) y el interno
  suma al costo del equipo (§8.17).
- **Bloques:** cabecera con tienda (nombre, dirección, teléfono), orden y fecha
  de envío; cliente (nombre, teléfono y documento cuando existe); **Equipo** —
  si es del inventario, marca/modelo con `Identificador <IMEI o código>` y su
  `Serial` de fábrica si lo tiene; si es externo, marca/modelo/color con
  `Imei|Serial|Codigo <external_serial>`; tabla *Detalle del servicio*
  (Reparación, Técnico, Ingreso, Entrega, Valor); Total a pagar; notas; la línea
  «Equipo recibido en garantía previa al sistema» cuando `warranty_intake`; y pie
  con estado, método de pago y **firma del cliente**.
- El dinero pasa por el filtro `cop` (pesos enteros con puntos de mil), como el
  resto de los comprobantes.
- Acceso: `login_required` y el mismo alcance de tienda que la orden;
  `Cache-Control: no-store`. El enlace `/mantenimientos/<id>/factura` llega en
  `invoice_path` desde la API.

---

## 12. Recetas de cambio

### 12.1 Agregar un endpoint

1. Implementar la función en `backend/python/services/<modulo>_service.py`.
   - Recibir `db`, `actor`, datos.
   - Validar reglas y aislamiento por tienda.
   - Lanzar `ApiError` con mensaje en español.
   - Hacer `flush()` y `log_audit()` si aplica.
2. Agregar la ruta en `backend/routes/<modulo>.py`.
   - `@login_required`.
   - `require_permission` / `require_any_permission`.
   - `db.commit()`.
   - Responder `ok(data)` o `ok(data, status=201)`.
3. Si es un blueprint nuevo:
   - Crearlo en `backend/routes/`.
   - Registrarlo en `backend/routes/__init__.py`.
4. Documentarlo en `docs/UI_CONTRACT.md` y en este `context.md` si es relevante.
5. Consumirlo desde el JS con `App.api()`.
6. Probar permisos, CSRF, aislamiento por tienda y errores.

### 12.2 Agregar una página

1. Copiar una página existente de `frontend/html/` y su JS.
2. Mantener el shell: sidebar, topbar, overlay, campana, footer.
3. En el JS:
   ```js
   const session = await App.initShell();
   if (!session) return;
   if (!(await App.guard('permiso'))) return;
   ```
4. Agregar la ruta en `backend/python/app.py` con `_send_page("archivo.html")`.
5. Agregar el enlace en el sidebar de **todas** las páginas con
   `data-route` y `data-permission`.
6. Agregar la tarjeta en `home.html` si corresponde.
7. Subir la versión de assets (ver 12.6).
8. Actualizar `docs/UI_CONTRACT.md`.

### 12.3 Agregar o cambiar un permiso

1. Editar `ROLE_PERMISSIONS` en `backend/python/utils/permissions.py`.
2. Usarlo en las rutas con `require_permission`.
3. Actualizar `data-permission` en el HTML.
4. Actualizar la matriz de este documento y `docs/UI_CONTRACT.md`.
5. Probar con los tres roles.
6. Si el permiso es de escritura, validar también el alcance de tienda.

### 12.4 Cambiar el esquema

1. Editar `backend/db/schema.sql` (fuente autoritativa).
2. Actualizar `backend/python/models.py` para reflejar el cambio.
3. Crear una migración incremental en `backend/db/migrations/` con
   `IF NOT EXISTS` cuando sea posible.
4. Actualizar `backend/db/seed.sql` si el dato es necesario para la demo.
5. Recrear `monster_test` y ejecutar las pruebas.
6. Documentar el cambio en `backend/db/README_DB.md` y aquí.

Reglas obligatorias:

- `BIGINT IDENTITY` para PK.
- `NUMERIC(12,2)` para dinero.
- `TIMESTAMPTZ` para fechas.
- FKs `ON DELETE RESTRICT`.
- Checks e índices.
- `updated_at` con trigger.
- Borrado lógico cuando aplique.

### 12.5 Cambiar impresión o etiquetas

- Ancho/garantía/tamaño: `settings_service.py` + `settings.html/js`.
- Campos/tamaños: `json/label_sizes.json` + `labels.js` + `receipt.html`.
- Comprobante: `backend/templates/receipt.html` +
  `sales_service.get_receipt_payload()`.
- Recordar: la configuración se lee del backend; el navegador no decide.
- Subir versión de assets.

### 12.6 Subir la versión de assets

Cada cambio de CSS/JS debe invalidar caché:

1. En los HTML, cambiar `?v=20261102c` por el nuevo valor. Todos los JS de
   página ya llevan el parámetro; si agregas uno nuevo, inclúyelo desde el
   inicio.
2. En `frontend/sw.js`, cambiar `const VERSION = 'monster-20261102c'`.
3. Mantener ambos valores sincronizados.
4. Verificar que el service worker nuevo se active y limpie cachés viejas.

### 12.7 Reiniciar datos demo

```powershell
# Desarrollo (DESTRUCTIVO)
.\.venv\Scripts\python.exe backend\db\init_db.py

# Pruebas
$env:DATABASE_URL='postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_test'
.\.venv\Scripts\python.exe backend\db\init_db.py --seed-only --skip-create
```

### 12.8 Cambiar la identidad de equipos (IMEI, códigos y reingreso)

1. La lógica está en `backend/python/services/device_identity.py`; no duplicar
   reglas en los servicios de inventario o compras.
2. Si agregas un tipo nuevo con código interno (por ejemplo consolas):
   - Añadir el prefijo a `PREFIX_BY_KIND` y a `GENERATED_RE`.
   - Añadirlo a `category_kind()` y a `allows_generated_serial()`.
   - Extender `devices_imei_chk` en `schema.sql` **y** con una migración nueva.
   - Actualizar `allowsGeneratedSerial`, `isGeneratedSerial` y
     `generatedPrefix` en `frontend/js/device-catalog.js`.
   - Ajustar los textos de ayuda de `inventory.js` y `purchases.js`.
3. No cambiar el formato de los códigos ya guardados sin migrar los registros:
   etiquetas impresas y búsquedas dependen del texto exacto.
4. Probar siempre: tablet/reloj sin IMEI, teléfono sin IMEI (debe fallar),
   duplicado activo (`409`), reingreso de un vendido, compra con códigos
   generados, y rótulo «Código» en etiqueta, ticket y factura.

---

## 13. Pruebas y verificación

### 13.1 Verificación rápida

```powershell
.\.venv\Scripts\python.exe -m compileall -q backend
Get-ChildItem frontend\js\*.js | ForEach-Object { node --check $_.FullName }
```

La batería de regresión real son los `verify_*.py` de
`backend/db/migrations/`: cada uno arma un escenario completo dentro de **una
sola transacción**, imprime `OK`/`FAIL` por comprobación, termina con
`ERRORS:<n>` y en el `finally` hace `db.rollback()` total, así que **no deja
datos** en la base donde corre. Se ejecutan con `python` del venv (no hay
`python` en el `PATH`) y con `PYTHONPATH` apuntando a `backend/python` y a
`backend`:

```bash
cd backend/python
export PYTHONPATH="$(pwd):$(pwd)/.." PYTHONIOENCODING=utf-8
../../.venv/Scripts/python.exe ../db/migrations/verify_capital.py
```

Estado local del 2026-11-03 (todos `ERRORS:0`):

| Script | Comprobaciones | Tema |
| --- | ---: | --- |
| `verify_capital.py` | 46 | plante por tipo, ajustes, gastos personales (§13.11) |
| `verify_debt_closing.py` | 57 | Cuadre Pendientes acumulado, estados y abonos (§13.12) |
| `verify_external_maintenance.py` | 46 | mantenimiento externo y factura (§13.13) |
| `verify_laptops.py` | 46 | portátiles, ficha técnica y catálogo (§13.14) |
| `verify_talonario_position.py` | 44 | talonario, posición, obsequios, descuentos por línea, transferencias, caja (§13.10) |
| `verify_warranties.py` | 58 | garantías y reclamos (§13.9) |
| `verify_edit_device.py` | 29 | edición de equipo por admin/super |
| `verify_sim_debt.py` | 15 | SIM y deuda pendiente al ingresar |
| `verify_debt_pending_v2.py` | 11 | deuda pendiente (segunda versión) |
| `verify_purchase_sim.py` | 3 | compra con SIM |

### 13.2 Pruebas de API

Las pruebas de regresión se ejecutaron contra PostgreSQL 16 con una base
`monster_test` separada. Resultados finales:

| Fase | Comprobaciones API | Resultado |
| --- | ---: | --- |
| 1 | 75 | 0 fallos |
| 2 | 92 | 0 fallos |
| 3 | 158 | 0 fallos |
| 4 | 95 | 0 fallos |
| 5 | 197 | 0 fallos |
| 6 | 101 | 0 fallos |
| Reparación pendiente + etiqueta inmediata | 31 | 0 fallos |
| Dispositivos por usuario (3 roles, CRUD + validación) | 32 | 0 fallos |
| Identidad de equipos (códigos, lookup y reingreso) | 9 | 0 fallos |

### 13.3 Pruebas visuales

Verificación en Chrome real (Playwright) a 390×844 (iPhone) y escritorio:

| Fase | Comprobaciones | Resultado |
| --- | ---: | --- |
| 3 | 67 | 0 fallos |
| 4 | 102 | 0 fallos |
| 5 | 144 | 0 fallos |
| 6 | 53 | 0 fallos |
| Dispositivos (escritorio 1440×960 y móvil 390×844) | 12 | 0 fallos |

Cubren: cero desbordes horizontales, sidebar, modales, tablas, formularios,
comprobante 58/80, etiquetas, PWA, banner offline y bloqueo por rol.

Última pasada (2026-10-30) sobre el rediseño «Bisel» y la corrección de
campos numéricos y totales:

- 17 rutas autenticadas × 1280 / 1024 / 768 / 390 / 360 px: 0 desbordes,
  0 errores JS.
- Rutas clave a 320 px y a 390 px (cajón de navegación, paleta `Ctrl+K`,
  login): 0 desbordes.
- Compras de usados: total en vivo con 1 y 2 equipos, escritorio y móvil.
- Préstamos: total con equipo (×1) y producto (×3), edición de precio y de
  ganancia en vivo, sin pérdida de foco y sin decimales.
- Ventas: subtotal, descuento y total del carrito.
- Caja, catálogo, inventario, mantenimientos, técnicos y etiquetas: sin
  flechitas nativas y con los modales en la paleta.
- Consola: solo el `401` esperado de `/api/auth/me` en login y el `404` de la
  ruta de prueba.
- Login rediseñado a 1440×950, 1100×800, 1024×650, 768×1024, 390×844 y
  320×640: 0 desbordes y 0 errores JS; toggle VER/OCULTAR, error de validación
  y login real verificados.
- Deudas a 1440×950, 768×1024, 390×844 y 320×640: 0 desbordes y 0 errores JS;
  alta de objeto libre, abono en efectivo, detalle con historial, guardia de
  rol para vendedor y campo `debt_amount` solo para administradores.

### 13.4 Checklist manual

- `docs/PHASE1_TESTS.md`
- `docs/PHASE2_TESTS.md`
- `docs/PHASE3_TESTS.md`
- `docs/PHASE4_TESTS.md`
- `docs/PHASE5_TESTS.md`
- `docs/PHASE6_TESTS.md`

### 13.5 Estado de la base de pruebas

`monster_test` quedó restaurada al baseline del seed:

- 6 filas globales en `settings`.
- 0 filas de configuración por tienda.
- 0 filas en `user_devices` (la tabla existe tras la migración).
- `ticket_width_mm = 80`, `label_size = 50x30`,
  `loan_alert_days = 5`, `currency = COP`, `timezone = America/Bogota`.

Si una prueba modifica configuración, restaurar con `--seed-only --skip-create`.

### 13.6 Servidores

- Desarrollo: `http://127.0.0.1:5000` (puede estar corriendo).
- Pruebas: puerto `5056` (detener al terminar).
- Producción: `https://monsterpos.xyz` y `https://www.monsterpos.xyz` · VPS
  OpenCloud Estándar Plus 2 GB · Ubuntu 24.04 LTS · `186.64.113.78` · Nginx →
  Gunicorn `127.0.0.1:8000`. HTTPS activo con Let's Encrypt (renovación
  automática), HTTP/2 y redirección desde HTTP.
- Flask en modo debug usa reloader y crea procesos hijos. En Windows, para
  detenerlo por completo:
  ```powershell
  taskkill /PID <pid_padre> /F /T
  ```

### 13.7 Verificación del hardening (2026-11-01)

Ejecutado con `compileall`, `node --check` y el cliente de pruebas de Flask,
contra la base local:

- Sin errores de sintaxis Python/JS ni de validación JSON.
- El login ya no muestra credenciales demo.
- `/home` y `/html/home.html` sin sesión redirigen a `/login`.
- API sin sesión responde `401`; `/api/health` público solo expone lo mínimo.
- Cabeceras `Permissions-Policy`, COOP y CORP presentes.
- Contraseña de menos de 10 caracteres rechazada con `422`.
- 5 fallos de login seguidos → `429`; un login correcto reinicia el contador.
- Token JWT sin claim `ph` (formato anterior) rechazado con `401`.
- Exportaciones CSV/XLSX prefijan fórmulas con `'`.
- `create_admin.py` importa sin errores y nunca imprime la contraseña.
- Login real contra `monster_db`: login `200` → `/api/auth/me` `200` →
  `/home` `200` → logout sin CSRF `403`.

La base de desarrollo no se borró: solo cambió `last_login_at` y se añadieron
filas de auditoría por las pruebas. La base de producción se crea vacía.

### 13.8 Verificación de identidad de equipos (2026-11-01)

Contra la base de producción, con una sesión que se revirtió al terminar
(`rollback`), sin dejar filas de prueba:

- Tablet sin IMEI → `TAB-000001`; reloj sin IMEI → `REL-000001`.
- Segundo ingreso del mismo código en estado activo → `409` «Ya existe un
  dispositivo con ese código.».
- Equipo `vendido` reingresado → misma fila, `en_stock`, historial conservado,
  evento `reingreso`.
- Compra de usados con dos ítems sin IMEI → `TAB-000002` y `REL-000002`, con
  descripciones `… · Código TAB-…`.
- Recompra de un usado por su código → reactiva el mismo equipo.
- `GET /api/inventory/devices/lookup` responde `200` con `found`,
  `reactivable`, `serial_label` y `device`; un IMEI inexistente responde
  `found: false`.
- Restricciones en producción:
  `devices_imei_chk = CHECK (imei ~ '^[0-9]{15}$' OR imei ~ '^(TAB|REL)-[0-9]{6}$')`
  y `device_events_type_chk` incluye `reingreso`.

Navegador (Chrome, sesión real en `https://monsterpos.xyz`):

- Inventario: al escribir `356011266507372` se rellenaron marca, modelo, color,
  memoria, batería y precio; nota verde «se reactivará al guardar».
- Inventario: categoría Tablets con IMEI vacío muestra «Opcional… TAB-000001»,
  el `*` se oculta y el POST sale con `imei: ""`; el diálogo final rotula
  «Código … · código generado».
- Inventario: teléfono sin IMEI → validación «El IMEI es obligatorio para esta
  categoría.» (no se envía la petición).
- Compras: el mismo auto-relleno en `Equipo #1` (incluye precio de venta) y el
  POST envía `imei: null` para un tablet.
- Sin errores de consola; `/api/inventory/devices/lookup` `200`; assets en
  `?v=20261102a`.

### 13.9 Verificación de garantías (2026-11-02)

`backend/db/migrations/verify_warranties.py` arma un escenario completo dentro
de una transacción y hace `rollback` al final: 9 equipos de prueba con IMEI
Luhn válidos (`imei_for()`), 5 ventas, un comprador y un actor falso con rol
`vendedor`. **60 comprobaciones, `ERRORS:0` en local y en producción**; después
de correrlo la base queda intacta (mismo conteo de `devices`, `sales` y
`cash_movements`).

Cubre:

- `lookup`: vigencia, venta origen, cliente precargado, costo visible/oculto por
  rol, `days_left`, `404` con IMEI desconocido.
- Radicación: radicado `GAR-<código>-…`, equipo de vuelta en `en_stock` con
  `repair_pending=true` y presente en `maintenance_service.list_pending_repairs`,
  diferencia inicial en `0`, `409` por reclamo duplicado, `422` por falla vacía,
  `409` en un equipo que no está vendido.
- Opciones de cambio: ofrece `en_stock`, excluye el recibido, los
  `repair_pending` y los `debt_pending`; `difference = costo entregado - costo
  recibido` nunca negativa; el vendedor ve diferencias sin ver costos.
- Cambio: `422` si la diferencia positiva no trae método de pago; estado
  `cambiado` con cierre; ingreso de caja `300000` con
  `reference_type='warranty_claim'` y `reference_id` del reclamo; recibido
  vuelve a inventario pendiente de reparación y entregado queda vendido; `409`
  si el reclamo ya está cerrado; con diferencia `0` no pide pago ni mueve caja.
- Estados: `cambiado` no se puede fijar por `/status` (`409`), `en_reparacion`
  mantiene la marca, `lista` la limpia, `entregado` cierra con `reparado` y
  devuelve el equipo a `vendido`.
- Anulación: `422` sin motivo, cierra en `anulado`, conserva el motivo en `notes`
  y el equipo vuelve a `vendido`.
- Garantía vencida: venta envejecida 400 días → `in_warranty=false` con la fecha
  en el motivo, `409` sin `allow_expired`, `409` al vendedor incluso con
  `allow_expired`, `201` al administrador con `allow_expired`.
- Listados y resumen: filtro `abiertos`, búsqueda por IMEI, totalizadores y
  `difference_charged`; payload del ticket disponible para el vendedor; la
  página `/garantias` responde.

Navegador (Chrome, sesión real en el servidor local, `?v=20261102a`):

- Radicación con escáner/manual: `353918110000045` → ficha con estado,
  cobertura 365 días, venta `CEN-000029`, `VENDIDO EL 27/10/2026`,
  `VENCE GARANTÍA 27/10/2027`, `DÍAS RESTANTES 359`, costo de compra y avisos de
  vigencia; cliente «Ana Torres» precargado.
- Guardado → modal «Reclamo registrado GAR-CEN-000012» con **Imprimir ticket**;
  la tarjeta de la lista y los contadores del héroe se actualizan.
- Detalle → **A reparación** deja `en_reparacion` y mueve los contadores.
- Cambio por iPhone 13 → el bloque de pago aparece solo con diferencia positiva,
  `A COBRAR AL CLIENTE $ 1.000.000`, modal «Equipo cambiado» y el ingreso en
  caja confirmado en la base.
- Ticket `?width=58` y `?width=80`: ancho 58 mm real (`219px`), fuente 9,4 px,
  banda «EQUIPO CAMBIADO», bloque de cambio con costos, diferencia y forma de
  pago.
- Segunda radicación (`353918120000027`) y **Anular reclamo** con motivo →
  tarjeta `ANULADA`, hero «1 anulados» y ticket con la banda
  «RECLAMO ANULADO» y el motivo.
- Los dos reclamos de prueba y su movimiento de caja se borraron después; el
  usuario QA de pruebas quedó con `deleted_at` y los equipos volvieron a su
  estado anterior.

### 13.10 Verificación de talonario y posición (2026-11-02, ampliada 2026-11-03)

`backend/db/migrations/verify_talonario_position.py` corre dentro de una
transacción con `rollback` total: **41 comprobaciones, `ERRORS:0` en local**
(25 en la primera versión; se le añadieron obsequios, transferencias múltiples y
caja cerrada el 2026-11-03).
 Levanta una tienda QA, un comprador, categorías de teléfono y tablet, equipos
con IMEI Luhn válidos, una caja abierta y deudas reales.

Cubre:

- **Posición:** solo cuenta teléfonos `en_stock` (la tablet queda fuera); `cost`
  es la suma de `purchase_price`; `paid_*` y `debt_*` quedan separados y
  `cost = paid_cost + debt_cost`; un `debt_pending` aporta `$1` y se cuenta en
  `undefined_units`; `debt_owed` es el saldo real (no el monto original) tras
  un abono; la venta de un teléfono lo saca del panel; `cash.available` sube con
  la apertura y el ingreso de la venta; sin caja abierta el efectivo es `0`; con
  `store_id = None` el superadministrador suma todas las tiendas.
- **Talonario:** `422` al vender un teléfono sin talonario; se guarda
  normalizado (`" ta 12 /3-x "` → `TA12/3-X`); `422` con caracteres inválidos;
  opcional y `NULL` en una venta de solo productos; `talonario_number` aparece
  en el objeto serializado, en el HTML del ticket (`/ventas/<id>/comprobante`),
  en la factura PDF (`invoice_service._meta_block` añade la fila
  **N° DE TALONARIO** solo cuando existe) y como `Tal. …` en el detalle del
  historial; `search` lo encuentra.
- **Obsequios (punto 6, modelo de §8.20):** la línea marcada `is_gift` queda con
  `line_total` `0`, `discount` `0` y guarda el valor regalado en `gift_value`
  (`2 × $60.000 = 120.000`); el equipo **se cobra a precio normal**
  (`unit_price` `1.000.000`, `line_total` `1.000.000`, `discount` `0`), el total
  de la venta **no** descuenta el regalo (`subtotal = total = 1.000.000`,
  `gift_total` `120.000`) y el ingreso de caja es el precio completo del equipo.
  Cuatro comprobaciones más (**descuento**) verifican que un descuento de
  `150.000` escrito en la línea del equipo se queda ahí (`line_total` `850.000`),
  que la línea regalada no lo recibe y que `total = Σ line_total`. `422` si el
  obsequio acompaña un equipo no regalable, `422` si la venta de obsequios no
  incluye equipo y `422` si el valor regalado supera el de los equipos.
- **Varias transferencias (punto 8):** `payment_breakdown` con
  `transferencia_1` / `transferencia_2` se guarda, cuadra y no toca la caja; la
  clave simple `transferencia` sigue funcionando; un desglose que no suma el
  total da `422`; una venta mixta (efectivo + dos transferencias) sube la caja
  solo por el efectivo.
- **Caja cerrada (punto 10):** tras `cash_service.close_cash`, una venta nueva
  levanta `409`.
- **Permisos:** el vendedor recibe `403` en `/api/inventory/position`; admin y
  super `200`; el admin ve la misma posición de su tienda. El vendedor no tiene
  `inventory` en sus permisos.
- **Páginas:** `/inventario` responde.

En el navegador (`?v=20261102c`) se revisó además: el panel pinta los 6 tarjetas
con datos reales y se oculta para el vendedor; el POS pone `required` en
`#cart-talonario` solo con equipos en el carrito, bloquea el cobro con el aviso
«Falta el número de talonario», rechaza `!!malo#1` con el mensaje del backend,
acepta `ta 12 /3-x` y lo muestra normalizado; el ticket imprime la fila
«Talonario»; el historial busca por `ta12`, muestra `Tal. TA12/3-X` en la tabla y
la fila «Talonario» en el detalle. La venta, el equipo y la deuda de prueba se
borraron después (`sales` 50, `devices` 26, `debt_pending` QA eliminado,
`invoice_sequences` de la tienda 2 devuelto a 20 y el Xiaomi de vuelta a
`en_stock`).

### 13.11 Verificación del plante (2026-11-03)

`backend/db/migrations/verify_capital.py`: **46 comprobaciones, `ERRORS:0` en
local**, rollback total. Monta una tienda QA, caja abierta, un teléfono con
deuda, uno propio, un accesorio con obsequio y un arreglo externo.

Cubre:

- **Base:** `set_base` guarda una fila por tienda y tipo (`equipos`,
  `accesorios`) y señala `fixed_at`; el plante arrancado en cero y la base de
  accesorios independiente del de equipos.
- **Derivaciones:** el plante de equipos es `base + ventas + arreglos − costos
  de arreglo + ajustes manuales − gastos − personales`; una venta de equipo sube
  el plante; la venta de un accesorio con obsequio descuenta el valor regalado
  del plante de equipos y lo suma al de accesorios; un equipo con deuda no
  entra; el cobro de un arreglo externo suma y su costo resta; un arreglo
  interno también resta su costo y no cobra al cliente.
- **Movimientos:** `ajuste_manual` de efectivo adicional sube el plante y
  eliminarlo lo devuelve; `list_movements` devuelve el detalle.
- **Gastos personales (punto 3):** solo el usuario con
  `can_personal_expenses` puede registrarlos; con la bandera de afectar el
  plante lo descuenta y marcada sin efecto no lo toca; el admin ve todos, el
  vendedor solo los suyos.
- **Factura del arreglo:** la plantilla `maintenance_invoice.html` incluye
  cliente, IMEI externo y el cobro en formato COP (`$ 120.000`).
- **Aislamiento:** el administrador solo ve su tienda; el superadministrador
  recorre todas; el panel reporta tiendas con plante fijado, estado
  `parcial`/`completo` y la suma de bases solo de las tiendas fijadas.

### 13.12 Verificación del Cuadre Pendientes (2026-11-03)

`backend/db/migrations/verify_debt_closing.py`: **57 comprobaciones,
`ERRORS:0` en local**, rollback total. Empezó con 47 sobre el cierre de un solo
día y llegó a 57 con el rehecho acumulado (§8.19).

Cubre: la venta de un equipo con `debt_pending` registra el pendiente y factura
su precio; **no** entra al cuadre de caja del día; el cierre exige tienda
(`422`); `list_day_items` y `get_closing` coinciden; cada ítem trae cliente,
talonario, valor pendiente de la línea y estado (`sin_deuda` → `pendiente` →
`pagada`, con etiquetas "Deuda por definir" / "Deuda definida por pagar" /
"Pagada") según la deuda definida y sus abonos; `close_day` crea una sola fila
por tienda y día en `debt_closings`, guarda notas, estado y quién lo hizo, y
volver a cerrar actualiza la misma fila; `list_closings` lo historiza; el
detalle del reporte de ventas marca el equipo como pendiente y no le asigna
método de pago.

Acumulado (las 10 nuevas): una venta corrida 5 días atrás sigue apareciendo en el
cuadre de hoy (`arrastre: la venta de hace 5 días sigue en el cuadre de hoy`),
`days_open = 5`, `sold_date` coincide con `business_date − 5 días`,
`first_sold_date` es la fecha más vieja entre los ítems mostrados, el resumen se
anuncia `accumulated`, `counts` separa `sin_deuda` / `pendiente` / `pagada`,
`supplier_balance` reporta lo realmente adeudado al proveedor (0 mientras la
deuda no esté definida), el filtro `from_date` de hoy excluye esa venta vieja y
un `from_date` inválido responde `400`; al final se restaura `sale.created_at`
para que el resto del arnés siga viendo su jornada. El `paid_amount` se suma
**hasta** la fecha elegida, no solo el día, para que los abonos de la semana no
desaparezcan del cuadre.

### 13.13 Verificación del mantenimiento externo (2026-11-03)

`backend/db/migrations/verify_external_maintenance.py`: **46 comprobaciones,
`ERRORS:0` en local**, rollback total.

Cubre: una orden externa no liga equipo del inventario y guarda marca, modelo,
color, IMEI válido de 15 dígitos (o serial libre cuando no lo es), nombre y
teléfono del cliente, con `invoice_path` y cobro inicial en `0`; el filtro
`externa` devuelve solo las de afuera (y viceversa); al registrar el cobro
quedan el valor, la forma de pago y su movimiento de caja, sin alterar las
ventas del día, y el cobro por transferencia no entra a caja; la factura
imprimible muestra el cobro, el color y el cliente; la garantía previa de un
equipo vendido antes del sistema lo liga, lo pone en servicio con costo de
entrada `0`, conserva marca y color externos y devuelve el cobro a caja; la
reparación de un equipo propio no es externa y **suma el valor del arreglo al
precio de compra** del dispositivo.

### 13.14 Verificación de portátiles (2026-11-03)

`backend/db/migrations/verify_laptops.py`: **46 comprobaciones, `ERRORS:0` en
local**, rollback total.

Cubre: la categoría Portátiles creada por el sistema produce `kind = laptop`;
el catálogo lista marcas (con `option_type`) y modelos (con su marca), permite
crear marca y modelo, filtrar por marca, renombrar, desactivar y eliminar; el
portátil se identifica con código `LAP-######` (etiqueta «Código», no «IMEI») y
la secuencia avanza (`otro` portátil recibe otro código); la ficha técnica
guarda serial del fabricante, procesador, RAM, almacenamiento y pulgadas, se
devuelve en la API, encuentra el equipo por búsqueda de serial o código y se
puede corregir; el portátil no usa SIM; genera SKU y código de barras propios;
la compra registra el portátil con su código y su ficha.

### 13.15 Verificación de descuentos y efectivo escrito a mano (2026-11-03)

Dos fallas reportadas por el negocio: el descuento "cae en la línea equivocada" y
los números de las ventas con equipos no cuadran en reportes ni en caja. Se
reprodujeron y se arreglaron con `assets 20261103c` (§8.20, §8.25).

- **Lectura del dinero (`App.parseMoney`), probada en consola contra el build
  servido:** `50.000 → 50000`, `10.000 → 10000`, `10,000 → 10000`,
  `10000 → 10000`, `1.234.567 → 1234567`, `10,50 → 10.5`, `10.50 → 10.5`,
  `1.234,56 → 1234.56`, `25000.55 → 25000.55`, `""`/`"abc" → NaN`.
  Antes, con `type="number"`, escribir `10.000` en el campo registraba `$ 10`.
- **POS real** (`/ventas`, tienda Monster Centro, equipo `device:25`
  `$ 849.999,82` + `product:11` vidrio `$ 25.000` marcado Obsequio): se escribió
  `50.000` en el descuento **del equipo** y la pantalla quedó
  subtotal `$ 850.000` · descuento `$ 50.000` · obsequios `$ 25.000` ·
  total `$ 800.000`, con la línea del vidrio en `$ 0`. El descuento deshabilitado
  de la línea regalada se ve como `0`.
- **Persistido** (venta `CEN-000033`, anulada después como limpieza):
  `sales.subtotal 849999.82`, `discount 50000.00`, `total 799999.82`,
  `gift_total 25000.00`, `debt_pending_total 0.00`; `sale_items` del equipo
  `unit_price 849999.82 / discount 50000.00 / line_total 799999.82` (el precio
  unitario **ya no se rebaja**) y la del vidrio `line_total 0 / is_gift t /
  gift_value 25000.00 / discount 0`; `cash_movements` ingreso `799999.82` igual
  al total. `total = Σ line_total`.
- **Servicio:** `verify_talonario_position.py` con 44 comprobaciones
  (`ERRORS:0`) cubre obsequio a precio normal del equipo, caja por el precio
  completo y descuento que no salta de línea (§13.10).
- **Plante:** `verify_capital.py` con 46 comprobaciones `ERRORS:0`. Ojo: este
  arnés usa la **primera tienda real** y retrasa `fixed_at` 5 minutos, así que
  deja de ser `ERRORS:0` si hay ventas reales en esa ventana; no es un defecto
  de la app. Correrlo con la tienda limpia (en local se anularon las dos ventas
  de prueba `CEN-000032` y `CEN-000033` antes del cotejo definitivo).
- **Comprobantes:** el ticket térmico (`receipt.html`), la factura PDF
  (`invoice_service`) y el historial (`sales_history.js`) ahora muestran la
  etiqueta **Obsequio · valor …** en la línea regalada, la fila **Obsequios** en
  los totales y, cuando la venta tiene deuda pendiente, las filas
  **Deuda pendiente** (−) e **Ingresa a caja** (`total − deuda`).

### 13.16 Verificación de la reclasificación de deuda perdida (2026-11-03)

`backend/db/migrations/20261106_reclassify_pending_debt_sales.sql` (§18.14).

- En local se simuló el caso histórico: a un equipo ya vendido (`device 9`,
  venta `CEN-000031`, total `2.648.000`, 2 equipos) se le puso
  `devices.debt_pending = true` sin fila en `debts`, exactamente como quedó la
  venta del VPS.
- Resultado tras `apply_migration.py`: solo esa línea quedó `debt_pending`,
  `sales.debt_pending_total = 1.399.000`, el ingreso de caja bajó de
  `2.648.000` a `1.249.000` (= total − pendiente) y el concepto quedó
  `Venta CEN-000031 (deuda pendiente por definir)` una sola vez.
- **Idempotencia:** segunda corrida → los tres `UPDATE` no cambian nada (el
  guard `cm.amount = s.total` ya no coincide). La venta 48 con un solo equipo
  pendiente (`debt_pending_total = total`) no toca la caja porque el guard exige
  `debt_pending_total < total`.
- La reclasificación saca el equipo del plante (`_equipment_sales` excluye
  `debt_pending`) y lo mete al cierre de equipos con deuda
  (`debt_closing_service._load_day`), que es lo que el negocio pedía.
- **La simulación local queda a propósito** (venta `CEN-000031` / `device 9` con
  `debt_pending` y su `cash_openings` del día): es el caso acumulado que permite
  ver el Cuadre Pendientes con arrastre en `http://127.0.0.1:5000/deudas`. En
  producción no hay simulación: la reclasificada es la venta `MON001-000001`.
  Si algún arnés local falla por movimientos recientes, revisar primero si esta
  venta cae dentro de su ventana (§18.13 nota de `verify_capital`).

---

## 14. Trampas conocidas y cuidados

1. **No usar SQLite.** El proyecto es PostgreSQL 16 puro. `config.py` rechaza
   cualquier URL que no empiece por `postgresql`.
2. **`init_db.py` es destructivo.** `schema.sql` hace `DROP` de tablas. Nunca
   ejecutarlo sobre datos reales sin backup.
3. **CSRF obligatorio.** Toda petición no segura a `/api/*` necesita
   `X-CSRF-Token`; el login es la única excepción.
4. **La cookie CSRF no es `HttpOnly`.** Es intencional (double-submit). No
   guardar secretos en ella.
5. **Aislamiento por tienda en backend.** Ocultar un botón no es suficiente.
   Usar `resolve_store_for_actor`, `ensure_store_access` o
   `resolve_store_filter`.
6. **No romper ids ni `data-*`.** Están documentados en `docs/UI_CONTRACT.md`.
7. **Subir versión de assets.** Si cambias CSS/JS y no cambias `?v=` ni
   `sw.js VERSION`, los clientes con PWA pueden seguir viendo la versión vieja.
8. **HTML con BOM UTF-8.** Los HTML se guardaron como UTF-8 con BOM. Mantener
   esa codificación y verificar que no aparezcan caracteres `Ã` o `Â`
   (mojibake).
9. **No cachear API ni HTML autenticado.** El service worker solo cachea
   estáticos y `/offline`.
10. **Modelos y esquema deben coincidir.** `models.py` no se genera
    automáticamente; si cambias `schema.sql`, actualiza el modelo.
11. **Los servicios hacen `flush`, no `commit`.** El commit es responsabilidad
    de la ruta.
12. **No hay relaciones ORM.** Usar `select()` explícito y `db.get()`.
13. **Dinero con `Decimal`/`NUMERIC`, nunca `float`.**
14. **Fechas con zona horaria.** Usar `TIMESTAMPTZ` y la zona de la tienda.
    Algunas instalaciones de prueba no traen datos de zonas horarias; si falla
    `America/Bogota`, usar `UTC` solo en la base de pruebas.
15. **El seed usa `America/Bogota`.** No cambiarlo en el archivo entregado.
16. **Vendedor sin acceso a usuarios, tiendas, costos, caja, reportes,
    anulaciones, mantenimientos, configuración ni auditoría.** Respetar la
    matriz de permisos.
17. **El administrador solo gestiona vendedores de su tienda.** No puede
    cambiar roles ni mover usuarios.
18. **No eliminar el último superadministrador activo.**
19. **Pago mixto:** el desglose debe sumar exactamente el total y usar al menos
    dos métodos.
20. **Venta de serializado:** exige comprador y equipo `en_stock` en la tienda.
21. **Préstamo a persona:** el precio no puede ser menor al costo; el cobro
    genera una venta real.
22. **Solo se cancela un préstamo `pendiente_recepcion`.**
23. **Caja:** una apertura/cierre por tienda y fecha; no se permiten
    movimientos con cierre activo.
24. **Configuración:** el override `?width=` no persiste; la configuración real
    está en `settings`.
25. **`json/settings.json` y `json/repair_types.json` no se leen en runtime.**
    No son la fuente de verdad.
26. **Windows/PowerShell:** usar rutas con `.\.venv\Scripts\python.exe` y
    comillas si hay espacios. Evitar `&&`; usar comandos separados.
27. **Git y respaldos:** usar el historial para revisar cambios de código.
    Respaldar PostgreSQL antes de migraciones o cambios de datos. Ver §2.6 y §7.4.
28. **El total visible no se calcula con la función de validación.** En compras
    de usados, `updateTotal()` reutilizaba `collectItems()`, que descarta los
    equipos sin IMEI, marca o modelo; como esos campos se llenan después del
    costo, el total se quedaba en `$ 0`. Los totales leen los campos escritos y
    la validación completa corre al guardar.
29. **Todo ítem de un total necesita cantidad.** `draftTotal()` de préstamos
    multiplicaba por `item.quantity`, pero `deviceDraftItem()` no la definía:
    los equipos sumaban cero. Un equipo cuenta siempre como una unidad; un
    producto, por su cantidad.
30. **Nada de coma flotante en los campos de dinero.** Restar precio y costo
    produce valores como `349999,81999999995`. En el cliente se redondea a
    pesos enteros (`toPesos()` en `loans.js`); el backend sigue guardando
    `Decimal`/`NUMERIC`.
31. **El total debe refrescarse mientras se escribe.** Escuchar `input`, no
    solo `change`, y actualizar sin rehacer los campos (rehacerlos pierde el
    cursor y el foco).
32. **Los campos numéricos no llevan flechitas.** Se ocultan en `theme.css`
    (`appearance: textfield` + `::-webkit-inner-spin-button`). No agregar
    estilos locales que las revivan.
33. **Una impresora USB con driver de Windows no se puede detectar desde el
    navegador.** Al instalar el driver, Windows la reclama (`usbprint.sys`) y
    WebUSB deja de verla: `requestDevice()` no la lista y `open()` falla con
    `SecurityError`. Es una regla de Chrome/Edge en Windows, no un bug de
    MONSTER. La impresión no depende de la detección: sale por `window.print()`
    y el usuario elige el equipo en el diálogo. Si se detectó antes de instalar
    el driver, la fila queda guardada y aparece como «No detectado»; eso no
    impide imprimir.
34. **El driver de la impresora debe tener el tamaño real del rollo.** El
    `4BARCODE 3B-365B` (familia TSC/TSPL) venía con `USER (76.2 × 101.6 mm)`
    (3.1 × 4 in) y sin tamaño de 50 × 30; al imprimir, Chrome maquetaba una
    página de 4 pulgadas y la etiqueta de 30 mm solo recibía una franja del
    código de barras. Se agregó el material **50 × 30 mm** en
    *Preferencias de impresión → Preparar página → Nuevo* (el ancho total queda
    en 52.5 mm por las anchuras expuestas de 1.3 mm por lado). Si se cambia de
    rollo, hay que crear el material con su medida; la app solo ajusta el
    `@page`, no el driver.
35. **En el servidor nunca se ejecuta el seed.** `init_db.py --production`
    crea el esquema vacío; el administrador se crea con `create_admin.py`. El
    seed con credenciales demo es exclusivo de desarrollo y pruebas.
36. **El límite de login vive en memoria y por worker.** Gunicorn corre 2
    workers, así que el límite efectivo es aproximado y se reinicia al
    reiniciar el servicio. No sustituye a Fail2ban/Cloudflare contra ataques
    distribuidos.
37. **Cambiar `SECRET_KEY` o la contraseña invalida sesiones.** El claim `ph`
    del JWT se deriva de `SECRET_KEY` + `password_hash`; al cambiar cualquiera
    de los dos, los tokens anteriores dejan de valer (es intencional).
38. **Nginx sobrescribe `X-Forwarded-For` con `$remote_addr`.** No cambiarlo a
    `$proxy_add_x_forwarded_for`: permitiría falsificar la IP y saltarse el
    límite por IP. `ProxyFix` solo se activa con `FLASK_ENV=production`.
39. **El `.env` del servidor va con `chmod 600` y dueño `monster`.** No se sube
    a repositorios ni se comparte; contiene la contraseña de PostgreSQL y la
    `SECRET_KEY`.
40. **Las actualizaciones no usan `init_db.py` sobre datos reales.** Aplicar
    solo los `.sql` pendientes de `backend/db/migrations/` después de un
    respaldo (`pg_dump`).
41. **HTTPS es obligatorio para la PWA.** Sin HTTPS no hay service worker,
    instalación ni caché offline; Certbot debe quedar activo antes de probar
    desde móvil.
42. **El código interno vive en `devices.imei`.** No hay columna nueva: tablets
    y relojes guardan `TAB-000001` / `REL-000001` en la misma columna que los
    IMEI de 15 dígitos. Por eso la restricción `devices_imei_chk` debe aceptar
    ambos formatos; si se recrea el esquema a mano sin la migración, guardar un
    tablet sin IMEI falla con `CheckViolation`. No agregar una columna
    `internal_code` sin migrar búsquedas, escaneo, etiquetas y comprobantes.
43. **`reingreso` debe existir en `device_events_type_chk`.** Reactivar un
    equipo vendido inserta un evento con ese tipo. La migración
    `20261101_device_internal_codes.sql` lo agrega; sin ella el `flush` falla y
    la compra/ingreso se revierte entero.
44. **Escribir un IMEI existente manda sobre la categoría elegida.** El lookup
    aplica la categoría real del equipo encontrado. Si el usuario quiere
    registrar otra cosa, primero debe borrar el IMEI y luego cambiar la
    categoría; si no, la selección vuelve a la categoría del equipo. Es el
    comportamiento esperado, no un bug.
45. **El lookup es de solo lectura y por tienda.** No crea ni reactiva nada; los
    roles admin/vendedor solo ven equipos de su tienda y el superadministrador
    puede ver cualquiera. La reactivación entre tiendas está reservada al
    superadministrador; no relajar `assert_reactivable`.
46. **Un código generado no es un IMEI.** La UI, etiquetas, tickets y facturas
    usan `serial_label` para rotular «Código» en lugar de «IMEI». No imprimir
    «IMEI» sobre un `TAB-`/`REL-` ni validarlo con Luhn.
47. **`garantia` debe existir en `device_events_type_chk`.** Radicar un reclamo,
    cambiarlo y anularlo insertan eventos con ese tipo. La agrega
    `20261102_add_warranties.sql`, que **recrea el CHECK completo**; las
    migraciones `20261101_*` también lo recrean pero sin `garantia`. Deben
    aplicarse en orden cronológico y la de garantías la última.
48. **`difference` es columna generada.** `GREATEST(exchange_value - credit_value, 0)`
    `persisted=True`: no se puede escribir desde SQLAlchemy ni desde el cliente,
    y el `INSERT` explícito de esa columna falla. El rule «no se cobra
    diferencia negativa» vive ahí, junto al CHECK que exige `payment_method`
    cuando `difference <> 0`.
49. **El reclamo referencia el movimiento de caja, no al revés.**
    `warranty_claims.cash_movement_id` es FK hacia `cash_movements`. Borrar
    primero el movimiento falla con `ForeignKeyViolation`; el orden correcto es
    `warranty_claims` → `device_events` → `cash_movements` → `audit_log`.
50. **Fechas sin hora se pintan ancladas al mediodía UTC.**
    `warranty_expires_on` y `sold_on` llegan como `YYYY-MM-DD`.
    `new Date('2027-10-27')` es medianoche UTC y en `America/Bogota` se muestra
    un día antes. `warranties.js` lo resuelve en `dateText()`
    (`texto + 'T12:00:00Z'`), igual que `reports.js` y `cash.js`.
51. **La diferencia del cambio no es una venta.** Se registra como `ingreso` en
    caja con `reference_type='warranty_claim'`; no crea fila en `sales` ni
    consume correlativo de comprobante. En Reportes de ventas no va a aparecer.
52. **`?auto=1` bloquea la pestaña.** `window.print()` abre el diálogo nativo y
    deja sin respuesta el automation del navegador (`navigate_page`,
    `take_screenshot` y `evaluate_script` agotan el tiempo de espera). Para
    revisar el ticket en pruebas abrir la ruta **sin** `auto=1`.
53. **`warranty_text` no tiene respaldo en código.** Con la tabla `settings`
    vacía el ticket de garantía sale sin el párrafo de cobertura. En producción
    la fila global se insertó a mano (ver §18.10); `warranty_days` sí cae en
    `Config.WARRANTY_DAYS`.
54. **`create_sale` exige `talonario_number` si hay equipos.** Desde el
    2026-11-02 una venta con `items[].type == "device"` sin talonario responde
    `422`. Cualquier script o verificación que venda equipos debe enviarlo
    (`verify_warranties.py` ya lo hace); sin la migración
    `20261102_add_sale_talonario.sql` el `INSERT` falla con
    `UndefinedColumn`.
55. **La posición de inventario solo mira teléfonos.** `_phone_category_ids`
    decide por nombre de categoría (`category_kind == 'phone'`); tablets,
    relojes y portátiles quedan fuera del panel aunque sean equipos
    serializados, porque el pedido fue «inventario total de teléfonos». Un
    `debt_pending` entra con `purchase_price = 1`: su `$1` es intencional y
    desaparece al definir la deuda.
56. **El plante no se almacena derivado.** `store_capital` solo guarda la
    **base** por tienda y tipo; `equipos` y `accesorios` se recalculan en cada
    lectura desde `capital_movements` posteriores a `fixed_at`. Cambiar una
    venta, un arreglo o un movimiento sin tocar el plante es correcto: si se
    guardara el total derivado, cualquier movimiento antiguo desincronizaría el
    panel. Por eso `fixed_at` es la frontera: los movimientos anteriores a fijar
    la base ya están dentro del número que digitó el administrador.
57. **Sin `relationships` y con `autoflush=False`, una edición de catálogo
    necesita `db.flush()`.** `device_catalog_service.update_option` y
    `delete_option` modifican la fila y luego vuelven a leer el árbol de marcas
    y modelos para devolverlo; sin el `flush` intermedio la respuesta sale con
    los valores viejos (los servicios no hacen `commit`). El `commit` sigue
    siendo de la ruta.
58. **El filtro por marca del catálogo conserva la fila de la marca.** En
    `/api/device-catalog/options` con `brand`, la condición es
    `option_type == 'marca' OR (option_type == 'modelo' AND brand == …)`. Si se
    filtra solo por `brand` a secas, la propia marca desaparece y el frontend
    no tiene dónde anclar los modelos.
59. **`.is-cards` sin `data-label` en cada `<td>` no sirve.** En móvil
    (`max-width:760px`) las tablas marcadas `table-wrap is-cards` ocultan el
    `<thead>` y cada celda imprime su cabecera con
    `td[data-label]::before { content: attr(data-label) }`. Una celda sin el
    atributo queda huérfana: sin etiqueta y sin fila de referencia. Las cinco
    tablas de `/inventario` (stock, equipos, movimientos, plante y gastos
    personales) están cubiertas; cualquier tabla nueva que se marque
    `is-cards` debe recibir `data-label` en todas sus celdas.
60. **La barra superior fija en móvil necesita su par de `padding-top`.**
    `position: sticky` convive mal con la isla dinámica del iPhone; en
    `max-width:899px` la `.topbar` pasa a `position: fixed` con altura
    `calc(var(--topbar-h) + env(safe-area-inset-top))`. Como sale del flujo, la
    `.app-shell` debe recibir el mismo `padding-top`, o el contenido queda
    tapado por la barra. Cambiar uno sin el otro reproduce el bug reportado.
61. **Las plantillas imprimibles usan el filtro `cop`, no `%.2f`.** La
    convención del proyecto son pesos enteros (`{{ total|cop }}` →
    `$ 120.000`). Un `'%.2f'|format(...)` en un comprobante o factura imprime
    centavos y desentona con el resto; `verify_capital.py` comprueba ahora el
    texto `$ 120.000` para que ninguna plantilla vuelva a imprimir centavos.
62. **Un `setText('id-que-no-existe', …)` es un no-op silencioso.** `setText` y
    `el()` simplemente no encuentran el nodo y la pantalla queda con el valor por
    defecto sin ningún error en consola; así se perdió el hint `#cap-repairs-hint`
    del plante y el contador `#stat-loans-pending` de `/prestamos` (borrado,
    porque `/prestamos` solo tiene cuatro tarjetas). Para detectarlos se puede
    escanear `frontend/js/*.js` buscando las literales de `el('…')`,
    `setText('…')` y `getElementById('…')` y comprobar que el id aparece en algún
    `id="…"` de `frontend/html/*.html`, `backend/templates/*.html` o del propio
    JS que construye el modal. Dos falsos positivos son legítimos: `tab-` en
    `inventory.js` (prefijo concatenado) y `label-print-page` en `labels.js`
    (un `<style>` creado a mano).
63. **`<input type="number">` no sirve para dinero escrito en `es-CO`.** El
    navegador interpreta `10.000` como **diez** (`valueAsNumber === 10`), así se
    registraban descuentos y pagos de una centésima parte. Todos los campos
    monetarios del POS son `type="text"` + `inputmode="decimal"` y se leen con
    `App.parseMoney` (§8.25).
64. **Un obsequio no es un descuento.** Prorratear `gift_total` como descuento de
    los equipos rebajaba `sale_items.unit_price` y pintaba en el ticket un
    descuento que nadie escribió, además de cobrarle al cliente el regalo. El
    modelo correcto (§8.20) deja el equipo a precio normal, `gift_total` es
    informativo y el valor del regalo viaja del plante de equipos al de
    accesorios.
65. **`discount` en la raíz del payload de venta no se reparte entre las
    líneas.** `create_sale` lo suma al descuento de la venta
    (`global_discount`, tope `subtotal − Σ descuentos de línea`), así que
    `sales.total ≠ Σ sale_items.line_total` cuando se usa. El POS nunca lo envía
    (solo manda `items[].discount`); quien lo use desde API o pruebas debe saber
    que la diferencia vive en la venta, no en una fila.
66. **Un cuadre de un solo día esconde los pendientes viejos.** El Cuadre
    Pendientes (§8.19) filtra por `Sale.created_at <= Hasta`, no `= día`: una
    venta con deuda que el vendedor no definió ese día seguía apareciendo solo el
    día de la venta y al otro día desaparecía del cuadre, que es como la deuda
    del IMEI `352472591662379` se "perdió". Si se cambia el rango, hay que mover
    también `_payments_through` (los abonos se suman en la misma ventana) y
    `close_day`, que guarda exactamente lo que muestra `get_closing`.
67. **No listar toda la tabla `people` como proveedores.** En `people` conviven
    clientes finales de ventas de mostrador y proveedores mayoristas. Cualquier
    consulta de proveedores debe filtrar estrictamente por `Person.is_supplier.is_(True)`
    (`GET /api/people?is_supplier=1`). Si se consulta `list_people` sin filtro,
    todos los clientes de las ventas POS se mezclan en el desplegable de deudas
    y en el directorio de proveedores (§8.26).
68. **`App.guard` y permisos múltiples.** Si una pantalla puede ser vista por
    usuarios con permisos alternativos (ej. `suppliers`, `debts` o `purchases`),
    `can()` debe recibir un array o una cadena separada por comas y evaluar con
    `.some()`. Si se usa `state.permissions.includes('debts,purchases')`, la
    comparación busca la cadena completa literal y falla, bloqueando a roles
    autorizados como el `administrador`.
69. **Puerto SSH del servidor de producción (OpenCloud VPS).** El VPS en
    `186.64.113.78` rechaza conexiones en el puerto 22. Debe usarse siempre el puerto
    no estándar `39214` (`ssh -p 39214` o `scp -P 39214`) junto con la llave
    `monster_deploy` y la opción `-o IdentitiesOnly=yes`.

---

## 15. Glosario rápido

| Término | Significado |
| --- | --- |
| `serializado` | Categoría/equipo controlado por IMEI. |
| `por_cantidad` | Producto controlado por stock. |
| `en_stock` | Equipo disponible para vender/prestar. |
| `en_servicio` | Equipo en mantenimiento. |
| `prestado` | Equipo fuera por préstamo. |
| `vendido` | Equipo vendido. |
| `pendiente_recepcion` | Traslado creado, destino aún no confirma. |
| `abierto` | Préstamo activo. |
| `pagado` | Préstamo a persona cobrado con venta. |
| `devuelto` | Préstamo/orden devuelto. |
| `anulada` | Venta anulada. |
| `repair_pending` | Equipo usado pendiente de reparación. |
| `TAB-######` / `REL-######` | Código interno secuencial para tablet/reloj sin IMEI; se guarda en `devices.imei`. |
| `serial_label` | Rótulo que decide si el serial se imprime como «IMEI» o «Código». |
| `reingreso` | Evento al reactivar un equipo `vendido` que vuelve al inventario. |
| `lookup` | Consulta de solo lectura por IMEI/código para autocompletar formularios. |
| `ticket` | Comprobante térmico de venta. |
| `etiqueta` | Sticker CODE128 con datos del equipo/producto. |
| `shell` | Sidebar + topbar + campana + footer comunes. |

---

## 16. Documentos relacionados

| Documento | Contenido |
| --- | --- |
| [[MONSTER]] | Índice de la bóveda: estado, rutas, arranque y convenciones. |
| [[README]] | Guía humana: instalación, fases, pruebas, seguridad. |
| [[context]] | Este traspaso técnico para IA. |
| [[docs/OPERACION_ACTUAL\|Cambios recientes y verificación]] | Implementación de retoma, proveedor por equipo, garantías históricas, Plante y migraciones de noviembre. |
| [[UI_CONTRACT\|docs/UI_CONTRACT.md]] | Contrato de API, roles, ids del DOM y `data-*`. |
| [[PHASE1_TESTS\|docs/PHASE1_TESTS.md]] | Checklist Fase 1. |
| [[PHASE2_TESTS\|docs/PHASE2_TESTS.md]] | Checklist Fase 2. |
| [[PHASE3_TESTS\|docs/PHASE3_TESTS.md]] | Checklist Fase 3. |
| [[PHASE4_TESTS\|docs/PHASE4_TESTS.md]] | Checklist Fase 4. |
| [[PHASE5_TESTS\|docs/PHASE5_TESTS.md]] | Checklist Fase 5. |
| [[PHASE6_TESTS\|docs/PHASE6_TESTS.md]] | Checklist Fase 6 (PWA, impresión, configuración). |
| [[README_DB\|backend/db/README_DB.md]] | PostgreSQL, Docker, backups y reinicio. |
| [[deploy/README\|deploy/README.md]] | Despliegue paso a paso en Ubuntu 24.04 (DNS, PostgreSQL, Gunicorn, Nginx, Certbot, UFW, respaldos). |

La carpeta del proyecto **es** la bóveda de Obsidian. El índice es `MONSTER.md`;
cada nota declara `up: "[[MONSTER]]"` en sus propiedades y los enlaces internos
usan la sintaxis de doble corchete. `.venv/`, `__pycache__/`, `node_modules/`,
`*.pyc` y `*.log` quedan excluidos de la búsqueda y del grafo. Los `.md` van en
UTF-8 sin BOM y con saltos de línea LF.

---

## 17. Checklist para una IA antes de modificar

1. Leer este `context.md` y `docs/UI_CONTRACT.md`.
2. Identificar el módulo y su servicio/ruta/JS.
3. Verificar permisos y alcance de tienda.
4. Revisar `git status -sb` y proteger los cambios locales. Si se modificará una base existente, verificar el respaldo antes de migrar.
5. Implementar backend primero; probar con `curl`/PowerShell.
6. Implementar frontend respetando ids y `data-*`.
7. Subir `?v=` y `sw.js VERSION` si se tocó CSS/JS.
8. Ejecutar `compileall`, `node --check` y validación JSON.
9. Probar con superadmin, administrador y vendedor.
10. Probar a 390×844 y escritorio; verificar cero scroll horizontal.
11. Actualizar `docs/UI_CONTRACT.md` y este documento si cambió el contrato.
12. Reportar qué se cambió, qué se probó y qué quedó pendiente.
13. Si el cambio afecta el servidor, actualizar `deploy/README.md` y §18
    (variables, migraciones, Nginx o servicio).

---

## 18. Producción y despliegue

### 18.1 Infraestructura

| Elemento | Valor |
| --- | --- |
| Dominio | `monsterpos.xyz` (`www` incluido), registrado y con DNS en GoDaddy |
| Registros DNS | `A @ → 186.64.113.78` y `CNAME www → monsterpos.xyz` |
| VPS | OpenCloud Estándar Plus 2 GB, renovación mensual automática |
| Sistema | Ubuntu 24.04 LTS |
| IP pública | `186.64.113.78` |
| Ruta de la app | `/srv/monster` |
| Usuario del servicio | `monster` (sin privilegios) |
| App server | Gunicorn 23.0.0, `gthread`, 2 workers × 2 hilos |
| Proxy | Nginx 1.24 + Certbot (HTTPS) |
| Certificado | Let's Encrypt para `monsterpos.xyz` y `www`; vence 2027-01-30 y se renueva con `certbot.timer` |
| Base de datos | PostgreSQL 16 local, `monster_db` |

```text
Celular / PC
   │ HTTPS 443
   ▼
Nginx  (TLS, gzip, estáticos versionados con caché, sw.js sin caché)
   │ HTTP 127.0.0.1:8000
   ▼
Gunicorn (2 workers gthread) → Flask → SQLAlchemy → PostgreSQL 16
```

Nginx es obligatorio: termina TLS (la PWA y el service worker lo exigen),
comprime para móvil, sirve estáticos sin pasar por Python y es la única
superficie expuesta a Internet. Gunicorn escucha solo en loopback.

### 18.2 Archivos de despliegue

| Archivo | Función |
| --- | --- |
| `wsgi.py` | Añade `backend/` y `backend/python/` al `sys.path` y expone `app`. |
| `requirements-prod.txt` | `requirements.txt` + `gunicorn==23.0.0`. |
| `.env.production.example` | Plantilla de `.env`; copiar, completar y `chmod 600`. |
| `deploy/gunicorn.conf.py` | Bind `127.0.0.1:8000`, 2×2, timeouts, reciclado de workers. |
| `deploy/monster.service` | Unidad systemd con `Restart=always` y endurecimiento. |
| `deploy/nginx-monster.conf` | Reverse proxy, gzip, `client_max_body_size 8m`, caché PWA. |
| `deploy/README.md` | Guía completa paso a paso (DNS → verificación). |

### 18.3 Flujo de despliegue

1. En GoDaddy, crear `A @ → 186.64.113.78` y `CNAME www → monsterpos.xyz`,
   borrar los registros que apunten a Wix y esperar la propagación.
2. Instalar en el VPS: `python3-venv`, `postgresql`, `nginx`, `certbot`,
   `python3-certbot-nginx`, `ufw`.
3. Crear el usuario `monster` y el directorio `/srv/monster`.
4. Crear el rol `monster_user` y la base `monster_db` en PostgreSQL con una
   clave larga y aleatoria.
5. Subir el proyecto (sin `.venv/`, `__pycache__/` ni `.env`) y extraerlo en
   `/srv/monster`.
6. Crear el venv e instalar `requirements-prod.txt`.
7. Copiar `.env.production.example` a `.env`, completar `DATABASE_URL`,
   `SECRET_KEY` (≥ 32 caracteres) y `FLASK_ENV=production`; luego
   `chown monster:monster .env && chmod 600 .env`.
8. `init_db.py --production` → esquema vacío, **sin seed**.
9. `create_admin.py` → crea la tienda (si aplica) y el primer usuario; la
   contraseña se pide de forma interactiva o se pasa por entorno.
10. Probar Gunicorn a mano (`curl http://127.0.0.1:8000/api/health`), luego
    copiar `monster.service`, `daemon-reload`, `enable --now monster`.
11. Copiar `nginx-monster.conf`, enlazarlo en `sites-enabled`, borrar el sitio
    `default`, `nginx -t` y `reload`.
12. `certbot --nginx -d monsterpos.xyz -d www.monsterpos.xyz --redirect` y
    verificar HTTP/2.
13. `ufw allow OpenSSH`, `ufw allow "Nginx Full"`, `ufw enable`.
14. Configurar el respaldo diario y entrar a `https://monsterpos.xyz/login`.

El detalle de cada comando está en `deploy/README.md`.

### 18.4 Operación diaria

```bash
sudo systemctl status monster          # estado del servicio
sudo systemctl restart monster         # tras cambiar .env o código
sudo journalctl -u monster -f          # logs en vivo
curl -s http://127.0.0.1:8000/api/health
sudo nginx -t && sudo systemctl reload nginx
```

### 18.5 Respaldos y actualizaciones

Respaldo diario con `pg_dump -Fc` a `/var/backups/monster`, retención de 14
días y copia fuera del VPS al menos una vez por semana:

```bash
sudo -u postgres pg_dump -Fc monster_db > /var/backups/monster/monster-$(date +%Y%m%d-%H%M).dump
```

Actualizar: respaldar → subir el nuevo código sin sobrescribir `.env` →
reinstalar dependencias → aplicar solo los `.sql` pendientes de
`backend/db/migrations/` → `systemctl restart monster`. **Nunca** ejecutar
`init_db.py` sobre una base con datos reales.

Restaurar:

```bash
sudo systemctl stop monster
sudo -u postgres pg_restore -d monster_db --clean --if-exists /ruta/monster-AAAAMMDD-HHMM.dump
sudo systemctl start monster
```

### 18.6 Verificación final

- [ ] `https://monsterpos.xyz/login` carga con candado y sin credenciales demo.
- [ ] El administrador creado inicia sesión; `/home` sin sesión redirige a `/login`.
- [ ] `/html/home.html` sin sesión también redirige (no se puede saltar el login).
- [ ] Tras 5 intentos fallidos, el login responde bloqueado durante 15 minutos.
- [ ] Al cambiar la contraseña, las demás sesiones quedan cerradas.
- [ ] La PWA se instala en el celular y abre sin conexión la página offline.
- [ ] `journalctl -u monster` no muestra errores.
- [ ] El respaldo diario aparece en `/var/backups/monster`.
- [ ] `ufw status` muestra solo OpenSSH y Nginx Full.

### 18.7 Endurecimiento operativo (recomendado)

- `unattended-upgrades` para parches de seguridad.
- Acceso SSH solo con llave (`PasswordAuthentication no`,
  `PermitRootLogin no`).
- `fail2ban` para SSH.
- Nginx con `server_tokens off` y `X-Forwarded-For` sobrescrito.
- Certbot renueva el certificado automáticamente; no editar a mano los
  bloques TLS generados.

### 18.8 Estado del despliegue (2026-11-01)

Completado en el VPS:

- Proyecto en `/srv/monster`, venv con `requirements-prod.txt` y `.env` en 600.
- PostgreSQL 16: rol `monster_user`, base `monster_db` y esquema sin seed.
- Superadministrador: `jhoansebastianc680@gmail.com` (sin tienda).
- `monster.service` activo y habilitado; Gunicorn en `127.0.0.1:8000`.
- Nginx con gzip (`text/javascript` incluido), caché de estáticos y `sw.js`
  sin caché; `server_tokens off`.
- UFW activo: OpenSSH, Nginx Full y el puerto del proveedor (39214).
- Respaldo diario probado en `/var/backups/monster`.

Actualización de identidad de equipos (2026-11-01):

- Migración `20261101_device_internal_codes.sql` aplicada en producción:
  `devices_imei_chk` acepta `TAB-`/`REL-` y `device_events_type_chk` incluye
  `reingreso`.
- El mismo `schema.sql` se subió a `/srv/monster/backend/db/` para futuras
  instalaciones.
- Código de `device_identity.py`, servicios, rutas y frontend desplegado en
  `/srv/monster`; `monster.service` reiniciado y activo.
- Assets en `?v=20261102a` (incluido `sw.js` `monster-20261102a`); verificado en
  navegador sin errores de consola.

Verificado: `/api/health`, login `200`, sesión, `/home` y `/html/home.html`
redirigen sin sesión, logout sin CSRF `403`, sin credenciales demo y
cabeceras de seguridad completas.

DNS y HTTPS (mismo día):

- Dominio registrado en **GoDaddy** (`ns39/ns40.domaincontrol.com`), no en Wix.
- `A @ → 186.64.113.78` y `CNAME www → monsterpos.xyz`; propagado en Google y
  Cloudflare DNS.
- Certificado Let's Encrypt emitido con Certbot para `monsterpos.xyz` y
  `www.monsterpos.xyz`; vence el 2027-01-30 y `certbot.timer` renueva solo.
- HTTP redirige `301` a HTTPS; HTTP/2 activo; HSTS de un año.
- Login por HTTPS conserva la sesión; `sw.js` y el manifiesto responden para la
  PWA.

Pendiente:

- Cambiar la contraseña del administrador (se compartió por chat).
- Probar la instalación de la PWA en el celular.
- Opcional: desactivar el login SSH por contraseña tras confirmar la llave.

### 18.9 Cambios de ventas y deudas (2026-11-02)

Equipos con deuda por definir:

- `inventory_service.create_device` y `update_device` fuerzan
  `purchase_price = 1` cuando `debt_pending` está activo; el precio de venta
  queda editable y ya no se bloquea.
- `inventory.js` bloquea el campo de costo (no el de venta) y envía
  `purchase_price: 1`; `debts.js` muestra “Por definir” para el costo pendiente
  y no precarga `$1` al definir la deuda.
- Desplegado en producción con assets `20261101i`; sin migración nueva porque
  el esquema ya tenía `devices.sim_type`, `devices.debt_pending`,
  `devices_sim_type_chk` y `devices_debt_pending_idx`.
- Respaldos previos: `/root/monster-deploy-backup/files-20261102-0527.tar.gz` y
  `db-20261102-0527.dump`.

Ventas (POS):

- El descuento dejó de ser global: cada fila del carrito tiene su propio
  `discount` (columna existente `sale_items.discount`), que se envía en
  `items[].discount` y se valida contra el bruto de esa línea
  (`unit_price × quantity`).
- El precio de los equipos se puede editar en el carrito. Se envía como
  `items[].unit_price` solo para `type: "device"`; el backend lo valida con
  `to_money` y **no** modifica `devices.sale_price`.
- `sales.html` reemplazó `#cart-discount` por `#cart-discount-total`; los
  inputs por fila usan `data-cart-action="price"` (equipos) y
  `data-cart-action="discount"`.
- El backend sigue aceptando el `discount` global por compatibilidad (default
  `0`), pero el POS ya no lo envía.
- Verificado con base temporal `monster_verify_sales` (schema + seed): 14/14
  comprobaciones (precio editado, descuentos por línea, rechazo de precio
  negativo y de descuento mayor al artículo, inventario intacto).

### 18.10 Despliegue de Garantías (2026-11-02)

Módulo nuevo puesto en producción sobre `https://monsterpos.xyz`.

- **Respaldo previo:** `/var/backups/monster/pre-warranties-20261102-083940.dump`
  (`pg_dump -Fc`, 253 KB). El respaldo diario del cron ya existía ese día
  (`monster-20261102-0625.dump`).
- **Código subido por `scp`** (no hay `rsync` en la máquina local):
  `backend/python/*.py`, `backend/python/services/*.py`, `backend/python/utils/*.py`,
  `backend/routes/*.py`, `backend/templates/*.html`, `backend/db/*.sql`,
  `backend/db/migrations/{20261102_add_warranties.sql,verify_warranties.py,apply_migration.py}`,
  `frontend/html/*.html`, `frontend/js/*.js`, `frontend/css/*.css` y
  `frontend/{sw.js,manifest.webmanifest,favicon.svg}`. El `.env` del servidor no
  se toca.
- **Permisos:** `chown -R monster:monster /srv/monster` y
  `find /srv/monster -name __pycache__ -type d -prune -exec rm -rf {} +` antes de
  reiniciar.
- **Migración aplicada** con el helper, como `monster`:
  `apply_migration.py backend/db/migrations/20261102_add_warranties.sql` →
  `MIGRATION_APPLIED`. Creó `warranty_claims`, sus índices, el trigger
  `updated_at` y recreó `device_events_type_chk` con `garantia`.
- **Comprobado después:** `pg_get_constraintdef` incluye `'garantia'`, y
  `information_schema.columns` confirma `difference` como
  `GENERATED ALWAYS AS GREATEST(exchange_value - credit_value, 0) STORED`.
- **Dato de configuración insertado a mano:** la tabla `settings` de producción
  estaba vacía y `warranty_text` no tiene respaldo en código, así que se creó la
  fila global con el texto de **1 año** para que el ticket salga impreso. No se
  insertó `warranty_days`: sin fila, el servicio usa `Config.WARRANTY_DAYS = 365`
  y la pantalla de Configuración ya muestra 365.
- **Reinicio:** `systemctl restart monster` → `active`, Gunicorn escuchando en
  `127.0.0.1:8000`, sin trazas en `journalctl`.
- **Rutas:** `/garantias` responde `302` a `/login` sin sesión y
  `/api/warranties` `401`; por HTTPS `https://monsterpos.xyz/garantias` `302`,
  `/js/warranties.js?v=20261102a` `200`, `/css/theme.css?v=20261102a` `200`,
  `/sw.js` `200` con `const VERSION = 'monster-20261102a'`.
- **Verificación:** `verify_warranties.py` corrido en el servidor como `monster`
  → **`ERRORS:0`** (60 comprobaciones) con `rollback` total. Conteos intactos
  después de correrlo: `devices=34`, `sales=0`, `warranty_claims=0`,
  `cash_movements=0`, eventos `garantia=0`, `settings=1`.
- **Estado funcional:** en producción todavía no hay ventas, así que no hay
  equipos elegibles para reclamar; el módulo queda operativo desde la primera
  venta `completada` de un equipo serializado.
- **Documentación:** `context.md` y `docs/UI_CONTRACT.md` actualizados y
  re-subidos a `/srv/monster` (dueño `monster:monster`); no requieren reinicio.
- **Local:** la base `monster_db` de desarrollo quedó limpia — se borraron los
  dos reclamos de prueba con sus `device_events`, el `cash_movements` del cambio
  y el `audit_log` del módulo; los equipos 12 y 16 volvieron a `vendido` y
  `en_stock`; el usuario QA `qa.warranties@monster.local` (id 6) quedó con
  `deleted_at`.

### 18.11 Despliegue de talonario y posición (2026-11-02)

Los dos cambios pedidos el 2026-11-02 quedaron en `https://monsterpos.xyz` con
assets `20261102c`.

- **Respaldo previo:** `/var/backups/monster/pre-talonario-20261102-134017.dump`
  (`pg_dump -Fc`, 281 KB) y
  `/root/monster-deploy-backup/files-20261102-134017.tar.gz` (25,9 MB).
- **Código subido por `scp`:** `backend/python/models.py`,
  `backend/python/utils/serializers.py`,
  `backend/python/services/{inventory_service,sales_service,invoice_service}.py`,
  `backend/routes/inventory.py`, `backend/templates/receipt.html`,
  `backend/db/schema.sql`,
  `backend/db/migrations/{20261102_add_sale_talonario.sql,verify_talonario_position.py,verify_warranties.py}`,
  `frontend/html/*.html`, `frontend/js/*.js` y `frontend/sw.js`. El `.env` no se
  toca.
- **Migración aplicada** como `monster` con `apply_migration.py` →
  `MIGRATION_APPLIED`. Confirmado después: `sales.talonario_number character
  varying(30)` e índice parcial `sales_talonario_idx` presentes.
- **Permisos y caché:** `chown -R monster:monster /srv/monster` y limpieza de
  `__pycache__` (sin tocar `.venv`) antes del reinicio.
- **Reinicio:** `systemctl restart monster` → `active`, Gunicorn en
  `127.0.0.1:8000`, `journalctl` limpio.
- **Rutas:** `/inventario` `302` sin sesión; `/api/inventory/position` y
  `/api/sales` `401`; `/js/inventory.js?v=20261102c` y
  `/css/theme.css?v=20261102c` `200`; `/sw.js` `200` con
  `const VERSION = 'monster-20261102c'`.
- **Verificación:** `verify_talonario_position.py` corrido en el servidor como
  `monster` → **`ERRORS:0`** (25 comprobaciones) con `rollback` total. Conteos
  intactos: `devices=34`, `sales=0`, `debts=0`, `warranty_claims=0`,
  `cash_movements=0`.
- **Local:** la base `monster_db` de desarrollo quedó limpia después de las
  pruebas de navegador — se borraron la venta `NOR-000020` con su `sale_items`,
  `cash_movements` y `device_events`, el equipo QA `debt_pending` con su deuda y
  abono, y `invoice_sequences` de la tienda 2 volvió a `20`.
- **Documentación:** `context.md` y `docs/UI_CONTRACT.md` actualizados y
  re-subidos a `/srv/monster` (dueño `monster:monster`); no requieren reinicio.

### 18.12 Estado local pendiente de despliegue (2026-11-03)

> **Ya desplegado:** este estado quedó superado por §18.13, que subió el lote
> completo a producción el mismo 2026-11-03. Se conserva como inventario del
> contenido del lote (migraciones, archivos tocados y verificación local).

El lote de los 11 puntos (plante, mantenimientos externos, gastos personales,
cierre de equipos con deuda, obsequios, varias transferencias, caja cerrada,
portátiles y móvil) está **terminado y verificado en local** pero **no ha
subido a producción**. Nada de esto existe todavía en `https://monsterpos.xyz`.

- **Migraciones aplicadas en la `monster_db` local y NO en el servidor**, en
  este orden:
  1. `20261102_add_store_capital.sql` — tabla `store_capital` (base de dinero
     por tienda) con su índice único, `fixed_at` y el trigger de `updated_at`.
  2. `20261103_add_extended_operations.sql` — la grande, en un solo
     `BEGIN`/`COMMIT`: columnas de equipo `sku`, `barcode`, `serial_number`,
     `processor`, `ram_gb`, `storage_gb`, `screen_inches` y
     `devices_imei_chk` ampliada a `^(TAB|REL|LAP)-[0-9]{6}$`; `code_sequences`
     (consecutivos compartidos de SKU y código de barras); `device_catalog_options`
     (marcas y modelos editables); `maintenance_orders` con
     `is_external`, `customer_name/phone/document`, `external_brand/model/serial`,
     `serial_kind`, `customer_charge`, `payment_method`, `cash_movement_id`,
     `warranty_intake`, `added_to_inventory` (y `device_id` deja de ser `NOT
     NULL`, con `maintenance_target_chk` que obliga a los datos mínimos cuando
     es externa); el tipo de reparación **Cambio de flex** (batería, pantalla y
     tapa trasera ya venían del seed); `sale_items` con `is_gift`, `gift_value`,
     `debt_pending` y `sales` con `gift_total`, `debt_pending_total`;
     `store_capital.capital_type` (`equipos`/`accesorios`) con su nuevo índice
     único por tienda y tipo, `capital_movements` y `personal_expenses`;
     `debt_closings`; la categoría **Portátiles** y las marcas/modelos de
     portátiles iniciales.
  3. `20261104_add_personal_expense_flag.sql` — `users.can_personal_expenses`.
  4. `20261105_add_external_color.sql` — `maintenance_orders.external_color`.
  Verificado en local leyendo `information_schema`: las tablas nuevas
  (`store_capital`, `capital_movements`, `personal_expenses`, `debt_closings`,
  `device_catalog_options`, `code_sequences`), `users.can_personal_expenses` y
  las cuatro columnas `maintenance_orders.external_*` existen, y `repair_types`
  ya trae los tipos pedidos.
- **En producción sí están** ya `20261102_add_warranties.sql` y
  `20261102_add_sale_talonario.sql` (§18.10 y §18.11).
- **Código y migración viajan juntos:** `models.py`, `utils/serializers.py` y
  los servicios ya leen/escriben esas columnas. Subir el código sin aplicar las
  cuatro migraciones da `UndefinedColumn` en el primer guardado de mantenimiento
  externo, venta con obsequio o plante; aplicar las migraciones sin el código
  es inofensivo (son aditivas).
- **Assets locales:** `?v=20261103b` en los 147 enlaces de los HTML y
  `frontend/sw.js` con `const VERSION = 'monster-20261103b'`. En el servidor
  todavía se sirve `20261102c`.
- **Archivos tocados en este lote** (los que hay que subir):
  `backend/python/app.py`, `backend/python/models.py`, los servicios `capital`,
  `cash`, `catalog`, `code`, `debt_closing`, `device_catalog`, `device_identity`,
  `inventory`, `invoice`, `maintenance`, `purchase`, `report`, `sales` y `user`,
  `backend/python/utils/labels.py` y `utils/serializers.py`, las rutas
  `__init__.py`, `capital.py`, `cash.py`, `debts.py`, `device_catalog.py`,
  `inventory.py` y `maintenance.py`, la plantilla `maintenance_invoice.html`,
  `backend/db/schema.sql`, `backend/db/seed.sql`, las cuatro migraciones `.sql`,
  los `verify_*.py` nuevos o ampliados, `frontend/css/styles.css`, los
  `frontend/html/*.html`,
  `frontend/js/{app,catalog,debts,device-catalog,inventory,loans,maintenance,purchases,sales,users,warranties}.js`,
  `frontend/sw.js` y `docs/UI_CONTRACT.md`. El `.env` del servidor no se toca.
- **Verificación local completa (2026-11-03):** los diez `verify_*.py` con
  `ERRORS:0` — `verify_capital` 46, `verify_debt_closing` 47,
  `verify_external_maintenance` 46, `verify_laptops` 46,
  `verify_talonario_position` 41, `verify_warranties` 58, `verify_edit_device`
  29, `verify_sim_debt` 15, `verify_debt_pending_v2` 11, `verify_purchase_sim`
  3. Los 30 `frontend/js/*.js` pasan `node --check`.
- **Documentación cerrada (2026-11-03):** `docs/UI_CONTRACT.md` quedó sincronizado
  con el código en los once puntos — §2.6 (equipos y ficha técnica), §2.10 (venta
  con obsequio, transferencias `transferencia_N` y `409` por caja sin apertura o
  cerrada), §2.11 (mantenimiento externo y factura), §2.17 (`/api/cash/status`,
  que faltaba), §2.22 (cierre de equipos con deuda), §2.24 (plante y gastos
  personales), §2.25 (catálogo de portátiles), §3.1 (topbar fija y `.is-cards`),
  §3.5, §3.7, §3.8 (plante, gastos personales, ficha de portátil), §3.11 (POS:
  obsequio, transferencias y caja), §3.14 (recepción externa y factura), §3.19 (el
  ingreso `Reparación externa #n` en caja), §3.26 (pendientes por definir y cierre)
  y las reglas nuevas 14–16 de §4. Se validó por programa que los **648 ids**
  documentados existen en el código y que ningún `el()`/`setText()` apunta a un id
  fantasma (trap 62); al hacerlo aparecieron `#cap-repairs-hint` (faltaba el `id`
  en `inventory.html`) y `#stat-loans-pending` (escritura muerta en `loans.js`,
  eliminada).
- **Pendiente de probar en un teléfono real:** la barra superior fija y las
  tablas de fichas en móvil (§8.24) están validadas por CSS y por contrato, no
  en un iPhone físico; conviene revisarlas allí antes de dar el punto 9 por
  cerrado.

### 18.13 Despliegue del lote extendido (2026-11-03)

El lote de §18.12 quedó en `https://monsterpos.xyz` con assets `20261103b`.

- **Acceso al VPS:** la llave es `~/.ssh/monster_deploy` y hay que pasarla
  explícita con `-o IdentitiesOnly=yes`; sin eso `ssh` ofrece solo `id_rsa` y
  el servidor responde `Permission denied (publickey,password)`. Usuario `root`
  por el puerto 22.
- **No se puede smoke-testear desde la red local:** el filtro web corporativo
  devuelve `403` con una página de bloqueo idéntica (35.165 b) para **todas**
  las rutas del dominio, incluidas las que sí existen. Los `curl` de
  verificación se corren **dentro del VPS** contra `https://127.0.0.1` con
  `-k -H Host:monsterpos.xyz`, que atraviesa el mismo stack Nginx + Gunicorn.
- **Respaldo previo:** `/var/backups/monster/pre-extended-ops-20261103-144152.dump`
  (`pg_dump -Fc`, 282 KB, 319 entradas de TOC, `pg_restore --list` limpio) y
  `/root/monster-deploy-backup/files-20261103-144152.tar.gz` (547 KB, 188
  entradas, `.env` y `.venv` excluidos). El respaldo diario del cron ya existía
  (`monster-20261103-0625.dump`).
- **Paquete:** `tar` local de 164 entradas / 479 KB con `backend/python/*`
  (incluidos los servicios nuevos `capital`, `code`, `debt_closing`,
  `device_catalog`), `backend/routes/*.py` (nuevos `capital.py`,
  `device_catalog.py`), `backend/templates/*` (nuevo `maintenance_invoice.html`),
  `backend/db/{schema,seed}.sql`, las 4 migraciones `.sql` + `apply_migration.py`
  + los `verify_*.py`, `frontend/{html,js,css}`, `frontend/sw.js`,
  `manifest.webmanifest`, `favicon.svg`, `context.md`, `docs/UI_CONTRACT.md`,
  `wsgi.py` y los `requirements*`. `scp` con `sha256sum` iguales en ambos lados
  (`e140294d…`) y extracción con `tar -xzf` en `/srv/monster`.
- **`.env` intacto:** mismo `mtime` (`2026-11-01 06:10:23`), tamaño 304 y modo
  600 antes y después. No hubo que reinstalar dependencias
  (`requirements-prod.txt` idéntico) y el `from app import app` con el venv del
  servidor demuestra que no falta ningún paquete.
- **Pre-vuelo:** con el código ya subido pero **antes** de migrar, la app
  importó `ok` con 24 blueprints y 172 reglas, y el escrutinio de
  `information_schema` marcó 34 objetos faltantes de las 4 migraciones. Después
  de aplicarlas: `MISSING_OBJECTS: 0`.
- **Migraciones aplicadas en orden** como `monster` con `apply_migration.py`,
  todas `MIGRATION_APPLIED`: `20261102_add_store_capital.sql`,
  `20261103_add_extended_operations.sql`,
  `20261104_add_personal_expense_flag.sql`, `20261105_add_external_color.sql`.
  `devices_imei_chk` quedó `^[0-9]{15}$` **o** `^(TAB|REL|LAP)-[0-9]{6}$`.
- **Falsos negativos propios al verificar:** `lower(name) LIKE 'portat%'` no
  encuentra **Portátiles** porque la quinta letra es `á`, no `a`; la categoría
  sí estaba. Para cotejar datos con acentos hay que listar y comparar, no
  escribir el patrón sin tildes.
- **Permisos y caché:** `find … -name __pycache__ -prune -exec rm -rf {} +`
  (sin tocar `.venv`) y `chown -R monster:monster /srv/monster`.
- **Reinicio:** `systemctl restart monster` a las 14:46:40 UTC → `active`, 3
  procesos Gunicorn escuchando en `127.0.0.1:8000`, `/api/health` con
  `database: connected` y `journalctl` sin `error` ni `traceback` desde el
  arranque. Solo hay 2 respuestas `5xx` en todo `access.log` y son de las
  04:51/05:00 UTC, antes de este despliegue.
- **Paridad de rutas:** volcado del `url_map` local y del servidor → **172
  reglas idénticas** (`diff` limpio normalizando remates de línea; Windows
  escribe CRLF y el servidor LF). Esto reemplaza el intento de adivinar rutas:
  `/api/inventory`, `/api/settings`, `/api/purchases` y `/api/reports/summary`
  **no existen** (las reales son `/api/inventory/devices`,
  `/api/settings/print`, `/api/purchases/used`, `/api/reports/sales`) y
  `/api/capital/base` solo acepta `POST`.
- **Rutas desde el propio VPS:** `/inventario`, `/ventas`, `/mantenimientos`,
  `/deudas`, `/prestamos`, `/configuracion`, `/home`, `/garantias` → `302` a
  `/login`; `/api/*` de lectura → `401`; `POST /api/capital/base` sin token →
  `403`; `/mantenimientos/1/factura` → `302` (pide sesión). Estáticos `200` con
  `cache-control: max-age=2592000`, `/sw.js` `200` con `no-cache` y
  `const VERSION = 'monster-20261103b'`; HTTP/2 activo, `301` de HTTP a HTTPS y
  certificado válido hasta el 2027-01-30.
- **Conteos de producción antes y después (idénticos):** `stores=1`,
  `users=3`, `devices=61`, `sales=3`, `debts=2`, `debt_payments=0`,
  `maintenance_orders=2`, `loans=0`, `cash_movements=3`, `store_capital=0`,
  `capital_movements=0`, `personal_expenses=0`, `debt_closings=0`,
  `warranty_claims=0`, `device_events=127`, `device_catalog_options=32`,
  `code_sequences=2`, `audit_log=223`.
- **Verificaciones en el servidor:** los diez `verify_*.py` devolvieron
  `ERRORS:0`, corridos como `monster` (todos cierran con `db.rollback()` y
  ninguno hace `commit`, así que no dejan rastro). `verify_external_maintenance`
  ejercita la factura imprimible —`invoice_path`, total `120.000`, color `Azul`
  y cliente— y el resto cubre lo mismo que en local, porque los archivos
  `verify_*.py` son exactamente los mismos en las dos máquinas.
- **`verify_capital` ajustado (no era un defecto de la app):** asumía una
  segunda tienda (`other`) para el bloque multi-tienda y en producción hay **una
  sola**, así que `superadmin recorre todas las tiendas` y `estado parcial`
  fallaban. La sección ahora bifurca: con `other` exige `stores >= 2` y
  `partial is True`; sin `other` exige `stores == 1`, `partial is False` y
  `fixed is True`. El mismo archivo corre `ERRORS:0` en local (2 tiendas) y en
  producción (1), y esa versión ya está en las dos máquinas.
- **Paridad de archivos:** `sha256sum` de las 154 rutas subidas (`backend/*`,
  `frontend/{html,js,css}`, `frontend/sw.js`, `docs/UI_CONTRACT.md`,
  `context.md`) idénticas entre local y servidor. Lo único que existe en el
  servidor y no en el repo es `frontend/html/receipt.html`, un sobrante de la
  plantilla Jinja del comprobante subida a la carpeta estática (muestra
  `{{ sale.receipt_number }}` literal si alguien abre `/html/receipt.html`); no
  lo enlaza ningún módulo y se dejó intacto.
- **Pendiente del lado del negocio en producción:** `store_capital` está vacío,
  o sea que el **plante no se ha fijado** en ninguna tienda y `POST
  /api/capital/base` es el primer paso habilitante. `caja` tampoco tiene
  apertura del día, así que el POS responderá `409` hasta que se registre.
  `users.can_personal_expenses` es `FALSE` para los 3 usuarios y hay que
  habilitarlo por usuario para que existan gastos personales. `repair_types`
  solo tiene `Gym` (prueba de un usuario) y `Cambio de flex` porque el VPS nunca
  corrió `seed.sql`; los tipos se crean desde la pantalla de Mantenimientos o
  por `POST /api/repair-types`. Las categorías difieren del desarrollo: el VPS
  tiene `Vidrios` y `Cargadores`, le falta `Carcasas` y `Vidrios templados`
  aparece con otro nombre — el alta fue manual, no desde `seed.sql`.
- **Sigue sin probarse en un teléfono real** la topbar fija y las fichas en
  móvil (§8.24), igual que en §18.12.

---

### 18.14 Reclasificación de la venta con deuda perdida (2026-11-03)

El iPhone `352472591662379` (equipo `65`, tienda 1) se vendió el **2026-11-02**
en `MON001-000001` cuando su deuda con el proveedor todavía no estaba definida.
La venta se registró con el build anterior a la contabilidad de deuda pendiente,
así que `sale_items.debt_pending=false` y `sales.debt_pending_total=0`: los
`1.050.000` del equipo quedaron contabilizados como si ya hubieran entrado a caja, el
plante de equipos los sumaba como ingreso de un equipo cuyo `purchase_price` aún
era el `1.00` del marcador y el cierre de equipos con deuda nunca listaba la
venta.

- **Respaldo previo:** `/var/backups/monster/pre-reclassify-20261103-105451.dump`
  (`pg_dump -Fc`, 179 KB).
- **Migración:** `20261106_reclassify_pending_debt_sales.sql`, corrida con
  `sudo -u postgres psql -d monster_db -1 -v ON_ERROR_STOP=1 -f` desde `/tmp`
  (el `/root` no es atravesable por el usuario `postgres`). Los tres `UPDATE`
  tocaron **1 fila cada uno**.
- **Qué hace (y por qué es idempotente):** marca `debt_pending` en las líneas de
  equipo vendido cuya deuda sigue sin definir (equipo `debt_pending`, venta
  `completada`, sin fila en `debts`); recalcula `sales.debt_pending_total` como
  `Σ line_total` de esas líneas; y baja el `cash_movements` de ingreso
  (`payment_method efectivo`, venta `efectivo`) a `total − debt_pending_total`
  anotando `(deuda pendiente por definir)` en el concepto. Los guard
  `si.debt_pending = FALSE`, `debt_pending_total <> Σ` y `cm.amount = s.total`
  hacen que volver a correrlo no cambie nada. Con el código actual una venta de
  equipo con deuda ya nace bandera, así que el patrón solo existe en datos
  históricos.
- **Estado final en producción:**
  `sales 8`: `total 1.060.000`, `debt_pending_total 1.050.000`, entra a caja
  `10.000`; `sale_items 8` (equipo 65) `debt_pending = t`, `sale_items 9`
  (accesorio) sigue en `f`; `cash_movements 10` = `10.000,00` con el concepto
  anotado. Caja del 2026-11-02: `10.000 + 2.010.000 + 1.450.000 = 3.470.000`.
- **No se tocó:** `devices.debt_pending` del equipo 65 sigue `true` y no tiene
  fila en `debts`, o sea que el equipo sigue apareciendo en Deudas → Pendientes
  hasta que el negocio defina el costo real con el proveedor. **El monto de esa
  deuda nunca lo dio el usuario**; sigue pendiente.
- **Pendiente de desplegar (build `20261103c`):** las correcciones de §8.20,
  §8.25 y §13.15 estaban en local (backend `sales_service`, `capital_service`,
  plantillas `receipt.html` / `invoice_service.py`, `sales.js`, `app.js`,
  `sales_history.js`, `sales.html` y `sw.js` `monster-20261103c`) y la
  reclasificación de datos sí se aplicó primero, porque es SQL plano y el build
  desplegado (`20261103b`) ya entiende `debt_pending_total`. **Ya quedó
  desplegado en §18.15.**

---

### 18.15 Despliegue del Cuadre Pendientes y del POS corregido (2026-11-03)

El lote `monster-20261103c` (§8.19 acumulado, §8.20 obsequios, §8.25 dinero
escrito a mano, §13.15 y §13.16) quedó en `https://monsterpos.xyz` a las
**16:19:25 UTC**.

- **Respaldo previo:** `/var/backups/monster/pre-cuadre-pendientes-20261103-161701.dump`
  (`pg_dump -Fc`, 179.603 bytes, 371 entradas de TOC) y
  `/root/monster-deploy-backup/files-20261103-161701.tar.gz` (645.957 bytes, 208
  entradas, `.env`, `.venv` y `__pycache__` excluidos).
- **Sin migraciones pendientes:** la única `.sql` nueva desde el despliegue
  anterior es `20261106_reclassify_pending_debt_sales.sql`, que es **solo de
  datos** y ya se había corrido en §18.14. El escrutinio de
  `information_schema` confirmó `sale_items(debt_pending,is_gift,gift_value)=3`,
  `sales(gift_total,debt_pending_total,talonario_number)=3`,
  `debt_closings/store_capital/capital_movements/personal_expenses/warranty_claims=5`
  y `users.can_personal_expenses=1`. No hubo que reinstalar dependencias.
- **Paquete:** `tar` de 165 entradas / 497.500 bytes con `backend/python`,
  `backend/routes`, `backend/templates`, `backend/db/{schema,seed}.sql` + las 13
  migraciones `.sql` + `apply_migration.py` + los 10 `verify_*.py`,
  `frontend/{html,js,css}`, `frontend/sw.js`, `manifest.webmanifest`,
  `favicon.svg`, `context.md`, `docs/UI_CONTRACT.md`, `wsgi.py` y los
  `requirements*`. `sha256` idéntico en las dos máquinas
  (`c49ac18d…`), extracción con `tar -xzf` en `/srv/monster`.
- **`.env` intacto:** mismo `mtime` (`2026-11-01 06:10:23.448152033`), tamaño 304
  y modo 600 antes y después de extraer. Permisos: `__pycache__` limpiado sin
  tocar `.venv` y `chown -R monster:monster /srv/monster`.
- **Pre-vuelo con el venv del servidor:** `IMPORT_OK blueprints= 24 rules= 172`
  (idéntico a local) y `SERVICIO_OK acumulado= True labels= Deuda por definir`,
  o sea que el código nuevo ya estaba cargado antes de reiniciar.
- **Reinicio:** `systemctl restart monster` → `active`, 3 procesos Gunicorn y
  `/api/health` con `database: connected`. `journalctl --since "-1 min"` sin
  coincidencias de `error|traceback|exception` (**0**).
- **Smoke desde el propio VPS** (el filtro corporativo da `403` desde la red
  local, §18.13): `/deudas`, `/ventas`, `/inventario`, `/home`, `/configuracion`
  → `302`; `/login` → `200`; `/api/debts/closings/summary` sin sesión → `401`;
  `/js/debts.js?v=20261103c` y `/sw.js` → `200`; el `sw.js` servido reporta
  `const VERSION = 'monster-20261103c'` y los estáticos siguen con
  `cache-control: max-age=2592000`.
- **Verificaciones en el servidor:** los diez `verify_*.py` devolvieron
  `ERRORS:0` corridos como `monster` (todos cierran con `db.rollback()`).
- **Paridad de archivos:** `sha256sum` de las **157 rutas** subidas idénticas
  entre local y servidor. Cuidado al comparar: el `sha256sum` de Git Bash marca
  binario (`hash *ruta`) y el de Linux usa dos espacios, así que un `diff` sin
  normalizar reporta las 157 líneas cambiadas sin que haya diferencia real.
- **Conteos de producción antes y después (idénticos):** `stores=1`, `users=3`,
  `devices=61`, `sales=3`, `sale_items=5`, `debts=2`, `debt_payments=0`,
  `debt_closings=0`, `cash_movements=3`, `cash_openings=1`, `store_capital=0`,
  `capital_movements=0`, `audit_log=226`. La anotación
  `(deuda pendiente por definir)` aparece **una sola vez** en `cash_movements`.
- **Prueba de negocio del Cuadre Pendientes** (solo lectura, `get_closing` con
  rollback): `business_date 2026-11-03`, `accumulated True`,
  `first_sold_date 2026-11-02`, `counts {sin_deuda:1, pendiente:0, pagada:0}`,
  `calculated {total 1.050.000, paid 0, pending 1.050.000, supplier_balance 0}`,
  `closing None` (todavía no se guarda ningún cuadre) y el ítem
  `MON001-000001 · Apple iPhone 13 · IMEI 352472591662379 · days_open 1 ·
  Deuda por definir`. Con `from_date` de hoy la lista queda en **0 ítems**, lo
  que confirma que el arrastre multi-día es lo que devuelve la venta a la pantalla.
- **Los números ahora dan (SQL de producción):** `caja_neta = 3.470.000` =
  `Σ (total − debt_pending_total)` de las ventas en efectivo = `Σ line_total` de
  las líneas sin deuda. De esos `3.470.000`, `3.450.000` son equipos sin deuda
  (líneas 10 y 12) y `20.000` accesorios (líneas 9 y 11); el pendiente del
  iPhone (`1.050.000`) no está en caja ni en el plante, solo en Cuadre
  Pendientes. Antes de §18.14 caja reportaba `4.520.000` y el plante sumaba un
  equipo cuyo costo real nunca se definió.
- **Sigue pendiente del lado del negocio:** definir la deuda del equipo 65 con su costo
  real al proveedor, y habilitar `can_personal_expenses` por usuario. No se
  probó en un teléfono real la topbar fija ni el POS con dinero escrito a mano.

---

### 18.16 Despliegue del nuevo modelo de Plante y obsequios POS (2026-11-03)

El paquete `monster-20261103d` implementa la solicitud del usuario de rediseñar
el panel y cálculo del Plante en `/inventario` y corregir el flujo de obsequios
en el POS. Desplegado y verificado en `https://monsterpos.xyz` a las **17:28 UTC**.

- **Respaldo previo:**
  - Base de datos: `/var/backups/monster/pre-plante-v2-20261103-172153.dump`
    (`pg_dump -Fc`, 336.198 bytes, 386 entradas TOC verificadas con `pg_restore --list`).
  - Archivos: `/root/monster-deploy-backup/files-pre-plante-20261103-172202.tar.gz`.
- **Cálculo del Plante en producción:**
  - **Equipos:**
    - Costo de compra en stock: `$ 63.510.017,00` (suma de los 57 equipos en stock).
    - Capital adicional del admin: `$ 56.770.000,00` (preserva la base fijada por el admin).
    - Total Plante: `$ 120.280.017,00`.
    - Deducciones: `$ 66.910.018,00` de dispositivos ingresados en inventario.
    - Plante Neto: `$ 53.369.999,00`.
  - **Accesorios:**
    - Costo de compra en stock: `$ 612.000,00`.
    - Capital adicional del admin: `$ 0,00` (editable en cualquier momento).
    - Total Plante: `$ 612.000,00`.
    - Deducciones: `$ 624.000,00` de compras de accesorios ingresados al inventario.
    - Accesorios regalados pendientes: `$ 0,00`.
    - Plante Neto: `-$ 12.000,00`.
- **Flujo de Obsequios en el POS (`sales.js` y `sales_service.py`):**
  - Al marcar "Obsequio" en un accesorio, la interfaz valida inmediatamente que
    exista al menos un teléfono en el carrito. Si no hay teléfono, bloquea la
    selección con alerta SweetAlert.
  - La casilla "Valor obsequio" permite ajustar el valor del regalo, el cual se
    descuenta directamente del valor de venta del teléfono en el carrito y en
    el registro de la venta.
  - El monto del obsequio se registra en el Plante de Accesorios como
    "Accesorios regalados pendientes de pagárselo al plante de accesorios".
- **Verificación en el servidor:**
  - Los 10 scripts de verificación en `backend/db/migrations/verify_*.py`
    (incluyendo `verify_capital.py` y `verify_talonario_position.py`) pasaron con
    **`ERRORS:0`**.
  - Servicio Gunicorn reiniciado sin errores (`active (running)`).
  - Assets cacheados actualizados con versión `?v=20261103d`.

---

### 18.17 Despliegue de etiqueta de proceso y nuevos tipos de reparación (2026-11-04)

El paquete `monster-20261104a` implementa la solicitud del usuario de:
1. Una etiqueta térmica diferente para celulares que se ingresan como
   **pendiente de reparación** (`repair_pending=true` o `status='en_servicio'`).
2. Nuevos tipos de reparación para el selector de mantenimiento:
   - `Cambio de batería` (4 h)
   - `Cambio de pantalla` (6 h)
   - `Cambio de coca trasera` (6 h)
   - `Cambio de flex` (6 h, existente preservado).

Desplegado en producción (`https://monsterpos.xyz`) a las **15:05 UTC**.

- **Respaldos en producción:**
  - Base de datos: `/var/backups/monster/pre-process-labels-.dump` (177 KB, 386 entradas TOC verificadas).
  - Archivos: `/root/monster-deploy-backup/files-pre-process-labels-.tar.gz` (644 KB).
- **Migración aplicada:**
  - `backend/db/migrations/20261107_add_repair_types.sql` insertó los nuevos
    tipos de reparación en `repair_types` garantizando idempotencia con
    `WHERE NOT EXISTS (SELECT 1 FROM repair_types WHERE lower(name) = lower(...))`.
  - La tabla `repair_types` en producción quedó con 5 registros activos (Gym,
    Cambio de flex, Cambio de batería, Cambio de pantalla, Cambio de coca trasera).
- **Diseño de la Etiqueta de Proceso:**
  - Replica el boceto en físico del usuario:
    - Cabecera: `MONSTER MANIZALES` (o tienda activa) ocupa todo el ancho superior
      centrado y sin recortarse (eliminado el badge `[PROCESO]`).
    - Tipo de reparación: renglón destacado `CAMBIO DE PANTALLA`, `CAMBIO DE BATERÍA`,
      `CAMBIO DE COCA TRASERA`, `CAMBIO DE FLEX`, etc., visible completo.
    - Ficha técnica: Nombre y modelo del equipo (`Apple iPhone 11`) +
      `IMEI: <número>` (con cascadia mono) y detalles (color / memoria si tiene).
    - Código de barras: Code128 de alta resolución ocupando el área inferior.
    - Sin precio de venta (al tratarse de un equipo para taller técnico / proceso interno).
  - En `/etiquetas`:
    - Detección automática: si el equipo tiene `repair_pending=true` o
      `status='en_servicio'`, se renderiza directamente la etiqueta de Reparación.
    - Selector interactivo en la previsualización para elegir o cambiar el tipo de
      reparación en vivo con un desplegable y botón para alternar entre "Reparación" y "Venta".
    - Nuevo filtro en selector de tipo: `Equipos en proceso (taller)` (`kind=process`).
    - Parámetro de URL `?device=<id>` garantizado: `list_candidates` coloca el equipo
      específico de primero en la lista.
  - En `/inventario`:
    - Al marcar "Reparación pendiente", se despliega el selector "Tipo de reparación"
      cargado desde `/api/repair-types`.
    - Guarda `devices.repair_type_id` (migración `20261108_add_device_repair_type.sql`).
    - Totalmente compatible con celulares que tengan deuda (`has_debt=true` o
      `debt_pending=true`).
- **Verificación en el servidor:**
  - Los 11 scripts de verificación en `backend/db/migrations/verify_*.py`
    (incluyendo `verify_process_label_and_repair_types.py`) pasaron con
    **`ERRORS:0`**.
  - Servicio Gunicorn reiniciado sin errores (`active (running)`).
  - Versión de caché web y Service Worker actualizada a `monster-20261104b`.

### 18.18 Corrección modal "Nuevo dispositivo" y refinamiento de etiqueta (2026-11-04)

El paquete `monster-20261104c` corrige la incidencia reportada por el usuario en `/inventario`
y aplica el ajuste final de diseño en la etiqueta térmica:

- **Incidencia corregida:**
  - El botón "Nuevo dispositivo" (`btn-new-device`) no abría el modal debido a un
    `ReferenceError: repairOptsHtml is not defined` en `frontend/js/inventory.js`.
  - Corregido declarando `repairOptsHtml` directamente dentro de `deviceForm(existing)`
    a partir de `local.repairTypes` con fallback seguro de opciones por defecto.
  - Además, se carga `/api/repair-types` al inicio en `boot()` para tener la lista
    actualizada desde base de datos.
- **Refinamiento de Etiqueta Térmica de Proceso:**
  - Eliminado el recuadro/palabra `PROCESO` que ocupaba espacio.
  - Nombre de la tienda (`MONSTER MANIZALES`) ahora centrado a ancho completo (2.7 mm).
  - Renglón dedicado para el **Tipo de reparación** (`CAMBIO DE BATERÍA`, `CAMBIO DE PANTALLA`,
    `CAMBIO DE COCA TRASERA`, `CAMBIO DE FLEX`, etc.) en mayúsculas y visible completo sin cortes.
  - Selector interactivo de reparación en la previsualización de `/etiquetas`.
- **Respaldos en producción (`186.64.113.78`):**
  - Base de datos: `/var/backups/monster/pre-btn-fix-20261104-161409.dump` (388 entradas TOC verificadas).
  - Archivos: `/root/monster-deploy-backup/files-pre-btn-fix-20261104-161409.tar.gz`.
- **Verificación en el servidor:**
  - Los 11 scripts de verificación en `backend/db/migrations/verify_*.py` pasaron con **`ERRORS:0`**.
  - Servicio Gunicorn reiniciado sin fallos (`active (running)`).
  - Versión de caché web y Service Worker actualizada a `monster-20261104c`.

### 18.19 Cobro interno de obsequios al teléfono y ganancia en plante de accesorios (2026-11-04)

El paquete `monster-20261104d` implementa la lógica solicitada para los accesorios marcados
como obsequio en el punto de venta (POS) y su reflejo contable entre ambos plantes:

- **Módulo de Ventas (`sales.js` y `sales_service.py`):**
  - Al marcar un accesorio como `[x] Obsequio`:
    - El campo de descuento se convierte en **"Cobro al teléfono (obsequio)"** con la indicación
      explícita de que este valor se resta del valor de venta del teléfono y entra al plante de accesorios.
    - Si el usuario ya había escrito un valor (ej: `10.000`), el sistema lo toma automáticamente como
      el valor del obsequio.
    - El accesorio se presenta al cliente final como obsequio (`$ 0` a pagar por esa línea).
    - En la línea del teléfono, se muestra el distintivo `−$ 10.000 obsequio` y su valor neto
      resultante (`$ 990.000` si costaba `$ 1.000.000`).
    - Al registrar la venta:
      - El cliente paga el valor neto acordado en caja.
      - La venta registra `gift_total` con el monto del obsequio.
      - El equipo serializado descuenta internamente el valor del obsequio de su venta.
- **Plante de Accesorios (`capital_service.py` e `inventory.js`):**
  - En el panel de capital de trabajo (`/inventario`), al conmutar a **Accesorios**:
    - La tarjeta antes llamada "Obsequios pendientes" ahora se titula **`Ganancia de obsequios`**
      con valor en verde (`+$ 10.000`, `text-success`) y leyenda: *"Cobrado al teléfono como accesorio vendido"*.
    - Se habilita la tarjeta adicional **`Ventas de accesorios`** (`+$ ...`, `text-success`) para
      mostrar los accesorios vendidos directamente en caja.
    - El **Plante corriente** de accesorios suma las ganancias generadas por los obsequios cobrados
      a los teléfonos (`net_plante = total_plante - accessory_purchases + gift_earnings`).
- **Respaldos en producción (`186.64.113.78`):**
  - Base de datos: `/var/backups/monster/pre-gifts-fix-20261104-172431.dump` (388 entradas TOC verificadas).
  - Archivos: `/root/monster-deploy-backup/files-pre-gifts-fix-20261104-172431.tar.gz`.
- **Verificación en el servidor:**
  - Los 11 scripts de verificación en `backend/db/migrations/verify_*.py` pasaron con **`ERRORS:0`**.
  - Servicio Gunicorn reiniciado sin fallos (`active (running)`).
  - Versión de caché web y Service Worker actualizada a `monster-20261104d`.

### 18.20 Corrección definitiva del cobro al cliente y traspaso contable del obsequio (2026-11-04)

El paquete `monster-20261104e` alinea exactamente la lógica del punto de venta con la regla
del usuario:

- **Cobro al cliente:**
  - A la persona se le sigue cobrando exactamente el valor acordado del teléfono (ej: `$ 550.000`).
  - El accesorio regalado **no añade valor al total ni al subtotal a cobrar** (`cartSubtotalCents` y
    `cartTotalCents` excluyen los ítems marcados como obsequio).
  - El total de la venta para el cliente es **`$ 550.000`** (corregido el fallo previo que sumaba
    erróneamente el valor del cable y mostraba `$ 560.000`).
- **Traspaso interno:**
  - Los `10.000` ingresados en la casilla de obsequio se descuentan internamente del valor de venta
    del teléfono que se guarda en la base de datos:
    - `SaleItem` del teléfono: `line_total = $ 540.000`, `discount = $ 10.000`.
    - `SaleItem` del accesorio: `line_total = $ 10.000`, `is_gift = True`, `gift_value = $ 10.000`.
    - Total de la venta y efectivo en caja: `540.000 + 10.000 = $ 550.000`.
- **Reflejo en los Plantes:**
  - **Plante de Equipos:** Guarda `$ 540.000` de la venta del teléfono (descontados los `$ 10.000`).
  - **Plante de Accesorios:** Muestra **`+ $ 10.000`** en la tarjeta **Ganancia de obsequios** y los
    suma al Plante corriente.
- **Respaldos en producción (`186.64.113.78`):**
  - Base de datos: `/var/backups/monster/pre-gift-fix2-20261104-180551.dump` (388 entradas TOC).
  - Archivos: `/root/monster-deploy-backup/files-pre-gift-fix2-20261104-180551.tar.gz`.
- **Verificación en el servidor:**
  - Los 11 scripts de verificación en `backend/db/migrations/verify_*.py` pasaron con **`ERRORS:0`**.
  - Servicio Gunicorn reiniciado y activo.
  - Versión de caché web y Service Worker actualizada a `monster-20261104e`.

### 18.21 Módulo de Proveedores, integración con Deudas y separación estricta Clientes vs Proveedores (2026-11-05)

El paquete `monster-20261105a` responde a la solicitud del usuario de:
1. Crear una pestaña dedicada de **Proveedores** (`/proveedores`) para registrar y administrar mayoristas con todos sus datos (Razón social, NIT/CC, teléfono, correo, dirección, notas) y ver su saldo pendiente en tiempo real.
2. Integrar los proveedores directamente con **Deudas** (`/deudas`), mostrando las tarjetas métricas de «Total que debo en total» y «¿Cuánto le debo a cada proveedor?».
3. Eliminar por completo la mezcla entre clientes del POS y proveedores mayoristas en el selector desplegable de deudas y en la lista de proveedores.
4. Habilitar al rol `administrador` (además de `superadministrador`) para operar el módulo de proveedores sin restricciones de acceso.

```mermaid
flowchart TD
    subgraph Frontend ["Frontend Web / PWA"]
        NAV["Sidebar: ADMINISTRACIÓN"] --> P_SUP["/proveedores (suppliers.html)"]
        NAV --> P_DEB["/deudas (debts.html)"]
        P_DEB -->|"GET /api/people?is_supplier=1"| D_SELECT["Dropdown Proveedores Guardados"]
        P_DEB -->|"+ Crear nuevo proveedor"| D_MODAL["Modal Rápido Proveedor"]
    end

    subgraph Backend ["Backend Flask REST"]
        R_SUP["/api/people (purchases.py)"]
        R_DEB["/api/debts (debts.py)"]
        AUTH["Permisos: 'suppliers,debts,purchases'"]
        SVC_P["purchase_service.py"]
        SVC_D["debt_service.py"]
        SVC_S["sales_service.py"]
    end

    subgraph DB ["PostgreSQL 16"]
        TAB_P[("people\nis_supplier: BOOL\nis_customer: BOOL")]
        TAB_D[("debts\ncreditor_person_id\ncreditor_name\nbalance")]
    end

    P_SUP -->|CRUD Proveedores| R_SUP
    D_MODAL -->|"POST /api/people (is_supplier=True)"| R_SUP
    R_SUP --> AUTH --> SVC_P --> TAB_P
    R_DEB --> AUTH --> SVC_D
    SVC_D --> TAB_D
    SVC_D --> TAB_P
    SVC_S -->|"Ventas POS (is_customer=True, is_supplier=False)"| TAB_P
```

#### Cambios implementados

1. **Migración de base de datos (`backend/db/migrations/20261105_add_people_supplier_customer_flags.sql`):**
   - Agregadas las columnas `is_supplier BOOLEAN NOT NULL DEFAULT FALSE` e `is_customer BOOLEAN NOT NULL DEFAULT TRUE` a la tabla `people`.
   - Creado el índice parcial `people_is_supplier_idx ON people (is_supplier) WHERE deleted_at IS NULL`.
   - Backfill automático: Se marcaron con `is_supplier = TRUE` todas las personas registradas previamente como acreedores en la tabla `debts`.

2. **Modelos y serializadores backend (`backend/python/models.py`, `backend/python/utils/serializers.py`):**
   - Entidad `Person`: incorporados los campos `is_supplier` e `is_customer`.
   - `serialize_person(person)`: expone `is_supplier` e `is_customer` en las respuestas JSON.

3. **Aislamiento en Servicios (`purchase_service.py`, `sales_service.py`, `debt_service.py`):**
   - `list_people()` admite filtros `is_supplier=True/False` e `is_customer=True/False`.
   - `_resolve_buyer()` en ventas POS crea clientes con `is_customer=True, is_supplier=False`. Ningún comprador de mostrador contamina la lista de proveedores.
   - `get_debts_by_supplier()` en `debt_service.py` consulta estrictamente personas con `Person.is_supplier.is_(True)` o acreedores con deudas abiertas (`balance > 0`).

4. **Permisos y Control de Acceso (`backend/python/utils/permissions.py`, `backend/routes/`):**
   - Permiso `"suppliers"` otorgado formalmente a los roles `superadministrador` y `administrador`.
   - Endpoints de deudas y personas adaptados para validar `require_any_permission(actor, "debts", "suppliers")`.
   - Función `App.can()` en `frontend/js/app.js` mejorada para procesar permisos combinados por coma (`data-permission="suppliers,debts,purchases"`).

5. **Experiencia de Usuario (UI/UX en `/proveedores` y `/deudas`):**
   - Vista dedicada `/proveedores` con búsqueda por texto, tarjetas de estadísticas (Total proveedores, Con saldo pendiente, Total adeudado), tabla responsiva con badges y acciones completas (Crear, Editar, Eliminar protegido contra saldo > 0).
   - Selector en modal de nueva deuda (`#btn-new-debt`):
     - Muestra un `<optgroup label="Proveedores guardados">` exclusivamente con proveedores reales y su NIT/CC.
     - Muestra un `<optgroup label="Acreedores de deudas anteriores">` para deudas históricas sin ficha creada.
     - Botón `+ Crear nuevo proveedor` dentro del mismo modal para dar de alta un mayorista al instante sin perder los datos de la deuda.

#### Validación y Despliegue en Producción (`186.64.113.78`)

- **Migración ejecutada:** `backend/db/migrations/20261105_add_people_supplier_customer_flags.sql` aplicada sobre `monster_db`.
- **Verificación en el servidor:**
  - `all_suppliers = 0`, `all_customers = 7`.
  - Los 7 clientes de compras POS quedaron aislados con `is_supplier = False`.
  - La tarjeta «¿Cuánto le debo a cada proveedor?» lista únicamente los 4 acreedores reales con deudas activas (`master case`, `YAMIT`, `Yamit`, `El plante`).
- **Servicio Gunicorn:** Reiniciado con éxito (`systemctl restart monster.service`), logs limpios.

### 18.22 Gastos personales en Plante de equipos y suite de reportes aislada (2026-11-05)

El paquete `monster-20261105c` implementa la solicitud del usuario para:
1. Incorporar el botón **«Agregar gasto personal»** (`#btn-capital-personal`) en el panel de Plante de equipos (`/inventario`), ubicado al lado de «Quitar efectivo».
2. Restar automáticamente del Plante corriente (`net_plante`) y de las deducciones totales los gastos personales marcados con afectación al plante.
3. Incorporar una nueva tarjeta de deducción en la cuadrícula del Plante: **Gastos personales** (`#cap-personal-card` / `#cap-personal-val`), completando dos filas simétricas de 4 tarjetas en la vista.
4. Crear una suite de reportes de gastos personales **totalmente independiente y aislada de los reportes del negocio** en `/reportes`:
   - Pestaña de navegación en `/reportes`: `[Reportes del negocio]` vs `[Gastos personales]`.
   - Filtros por tienda, rango de fechas y efecto en el plante.
   - Resumen financiero de gastos (Total gastos, Restan al plante, No restan, Cantidad).
   - Tabla detallada con opción de borrado seguro.
   - Exportación dedicada a CSV y Excel (`.xlsx`) mediante `GET /api/reports/export?report=personal_expenses`.

```mermaid
flowchart TD
    subgraph Inventario ["/inventario (Plante de equipos)"]
        B_ADD["Botón: Agregar gasto personal"] -->|POST /api/capital/personal-expenses| API_EXP["capital_service.create_personal_expense"]
        API_EXP -->|affects_plante = true| DED["Deducciones del Plante (+ personal)"]
        DED --> PLANTE["Plante Corriente = Total Plante - Deducciones"]
        PLANTE --> CARD["Stat Card: Gastos personales (-$ X)"]
        LINK_REP["Enlace: Ver reportes de gastos"] -->|/reportes?tab=personal| REP_VIEW
    end

    subgraph Reportes ["/reportes (Suite Aislada)"]
        TAB_BIZ["Pestaña: Reportes del negocio\n(Ventas, Inventario, Compras,\nMantenimientos, Préstamos, Caja)"]
        TAB_PER["Pestaña: Gastos personales\n(Aislado al 100% del negocio)"]
        TAB_PER --> REP_VIEW["Vista de Gastos Personales"]
        REP_VIEW --> REP_API["GET /api/reports/personal-expenses"]
        REP_VIEW --> EXP_CSV["GET /api/reports/export?report=personal_expenses&format=csv"]
        REP_VIEW --> EXP_XLS["GET /api/reports/export?report=personal_expenses&format=xlsx"]
    end
```

### 18.23 Rediseño del Plante: Eliminación de Plante Corriente y Capital Adicional como Efectivo Real Disponible (2026-11-05)

El paquete `monster-20261105d` implementa la reestructuración financiera solicitada por el usuario para reflejar con exactitud el efectivo disponible en caja/cuentas:

1. **Eliminación definitiva de «Plante corriente»**:
   - Se removió por completo la métrica `#cap-current` tanto del backend como del DOM y JavaScript.
   - La fórmula anterior (`total_plante - deducciones`) duplicaba deducciones e introducía confusión contable.

2. **Capital Adicional como Efectivo Real Disponible (`admin_capital`)**:
   - Representa el dinero físico/bancario exacto que el administrador debe tener a la mano para el plante de equipos:
   $$\text{Capital Adicional} = \text{Base Fijada} + \text{Ventas Equipos} + \text{Ingresos Manuales} - \text{Deducciones Totales}$$
   - **Suma**: Todas las ventas de equipos registradas desde la fijación (`+ equipment_sales`).
   - **Resta**: Todo lo gastado del plante desde la fijación: compras de usados (`used_purchases`), costos de técnicos en garantías (`warranty_costs`), dispositivos ingresados a inventario (`direct_device_purchases`), gastos personales (`personal_expenses`) y egresos manuales (`manual_expense`).
   - Todas las deducciones y ventas aplican estrictamente el filtro `created_at >= fixed_at` para no restar compras históricas anteriores a la base.

3. **Total Plante unificado**:
   $$\text{Total Plante} = \text{Costo de Compra en Stock} + \text{Capital Adicional (Efectivo Disponible)}$$
   Representa el patrimonio completo del plante: valor de los equipos físicos en vitrina más el efectivo disponible.

4. **Cuadrícula simétrica de 8 tarjetas en `/inventario`**:
   - **Fila 1 (Activos y Entradas)**:
     1. `#cap-stock-cost`: Costo de compra en stock (suma automática de equipos en stock).
     2. `#cap-admin-extra`: Capital adicional admin (efectivo real disponible; pista muestra el aporte base).
     3. `#cap-total-plante`: Total plante (costo en stock + capital adicional).
     4. `#cap-sales-card`: Ventas de equipos (`+$`, suma al capital adicional).
   - **Fila 2 (Deducciones que descuentan del efectivo)**:
     1. `#cap-deduction-1-card`: Compras de usados (`-$`).
     2. `#cap-deduction-2-card`: Costos de garantías (`-$`).
     3. `#cap-deduction-3-card`: Dispositivos ingresados (`-$`).
     4. `#cap-personal-card`: Gastos personales (`-$`).

```mermaid
flowchart TD
    BASE["Base Fijada por Admin\n($ 56.770.000)"] --> ADM["Capital Adicional Admin\n(Efectivo Disponible = $ 34.411.994)"]
    VENTAS["+ Ventas de Equipos\n(+$ 7.600.000)"] --> ADM
    ING_MAN["+ Ingresos Manuales"] --> ADM
    
    subgraph DED ["Deducciones desde fixed_at (-$ 29.958.006)"]
        D1["- Compras Usados ($ 0)"]
        D2["- Costos Garantías ($ 0)"]
        D3["- Dispositivos Ingresados (-$ 29.930.006)"]
        D4["- Gastos Personales (-$ 28.000)"]
        D5["- Egresos Manuales ($ 0)"]
    end
    
    DED --> ADM
    
    STOCK["Costo Compra en Stock\n($ 92.010.021)"] --> TOTAL["Total Plante = Stock + Capital Adicional\n($ 126.422.015)"]
    ADM --> TOTAL
```

---

### 18.24 Escáner de Códigos de Barras / IMEI con Cámara Móvil y Optimización UI/UX Móvil (Nov 2026)

1. **Módulo universal `camera-scanner.js` (`/js/camera-scanner.js`)**:
   - Integrado con la API global `App.openCameraScanner(callback, options)`.
   - Soporte para aceleración por hardware con la `BarcodeDetector` API nativa del navegador (Android Chrome, Edge, Chromium).
   - Motor fallback autónomo offline con `ZXing` (`/js/zxing.min.js`), garantizando compatibilidad con iOS Safari y navegadores de escritorio.
   - Incluye activación/desactivación de linterna (`torch`), alternador de cámara (trasera / frontal), sonido de confirmación sintetizado con Web Audio API (1850 Hz) y vibración háptica con `navigator.vibrate`.
   - Animación de retícula y láser de lectura de alta visibilidad con indicador de éxito en verde esmeralda.

2. **Integración en todas las áreas de escaneo**:
   - **Ventas (POS)**: input `#pos-scan`, botón rápido `[📷 Cámara]` e icono en input.
   - **Inventario**: input `#scan-input`, botón `[📷 Cámara]` y formulario de creación de equipos (`#dev-imei`).
   - **Préstamos**: modal de préstamos en `#loan-scan`.
   - **Garantías**: búsqueda de ventas por IMEI/comprobante `#gar-code`.
   - **Compras de usados**: captura directa de IMEI en cada fila de equipo registrado.
   - **Catálogo**: registro y edición de productos (`#prod-barcode`) y búsqueda general.
   - **Servicio técnico**: campo IMEI/serial de orden externa y búsqueda.
   - **Dispositivos**: prueba interactiva de lectura de cámara desde `/dispositivos`.
   - **Etiquetas e Historial**: búsqueda de artículos y comprobantes por código de barras.

3. **Optimizaciones de responsividad móvil (UI/UX)**:
   - Resuelto solapamiento entre la barra fija inferior (`.mobile-nav`) y la barra de checkout (`.pos-checkout`).
   - Acceso flotante al carrito en Punto de Venta móvil con desplazamiento suave (`scrollIntoView`).
   - Cuadrícula responsiva de 8 tarjetas y botones de acción en el Plante de `/inventario`.
   - Modales `SweetAlert2` adaptados a pantallas táctiles pequeñas con acciones verticales accesibles y formularios en columna única.
   - El service worker precarga el escáner y ZXing. La versión inicial fue
     `monster-20261105e`. En la revisión del 19 de noviembre, `frontend/sw.js`
     declara `monster-20261116a`.

---

**Fin del contexto.**



