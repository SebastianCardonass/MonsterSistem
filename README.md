---
up: "[[MONSTER]]"
tags:
  - monster
  - guia
  - arquitectura
  - pos
  - deudas
  - proveedores
aliases:
  - Guía General
  - README
updated: 2026-11-05
---

# MONSTER — Sistema de gestión multi-tienda

Sistema POS y de administración integral para una cadena de tiendas de tecnología y celulares en
Colombia. Backend **Python + Flask REST JSON**, base de datos **PostgreSQL 16**,
frontend **HTML/CSS/JS sin frameworks** (mobile-first, PWA instalable) y
**SweetAlert2** para avisos.

> [!abstract] Mapa de navegación en Obsidian
> - **Índice central de la bóveda:** [[MONSTER]]
> - **Traspaso técnico detallado:** [[context]]
> - **Despliegue en producción:** [[deploy/README|Despliegue VPS Ubuntu 24.04]]
> - **Base de datos y migraciones:** [[backend/db/README_DB|PostgreSQL 16]]
> - **Contrato de UI y Endpoints:** [[docs/UI_CONTRACT|UI Contract]]

```mermaid
graph LR
    subgraph Modulos ["Módulos Principales"]
        POS["🛒 Ventas POS & Comprobantes"]
        INV["📦 Inventario & IMEI"]
        DEB["💰 Deudas & Proveedores"]
        SRV["🛠️ Servicio Técnico"]
        REP["📊 Dashboard & Reportes"]
    end
    subgraph Core ["Infraestructura"]
        Flask["🐍 Flask REST API"]
        PG[("🐘 PostgreSQL 16")]
    end
    Modulos --> Flask --> PG
```

> [!tip] Estado actual del sistema (Noviembre 2026)
> **Fase 7 completada y desplegada en producción (`https://monsterpos.xyz`)**. Incluye catálogo,
> inventario serializado, compras de usados con deuda opcional, **módulo de Proveedores** (`/proveedores`),
> **Deudas por objeto** (`/deudas`), separación estricta entre Clientes y Proveedores en `people`,
> punto de venta con obsequios y planes contables, historial con anulaciones, garantías (`/garantias`),
> mantenimientos, técnicos, préstamos, alertas, dashboard, caja con arqueo y reportes con exportación CSV/XLSX.

---

## 1. Qué incluye la Fase 6

- **PWA instalable**: `manifest.webmanifest`, iconos 192/512 y maskable, service
  worker con caché solo de estáticos, página `/offline` y botón **Instalar app**
  en el pie del menú. El service worker nunca guarda HTML autenticado ni
  respuestas de `/api/*`. En iPhone/iPad la instalación se explica con los pasos
  de Safari (Compartir → Agregar a pantalla de inicio).
- **Impresión configurable**: la tabla `settings` guarda `ticket_width_mm`,
  `warranty_text` y `label_size`. El `superadministrador` edita el alcance global
  o una tienda; el `administrador` solo su tienda. Los valores de tienda
  sobrescriben los globales.
- **Pantalla `/configuracion`**: ancho 58/80 mm, texto de garantía con contador,
  tamaño predeterminado de etiquetas, vista previa del ticket y botón para abrir
  un comprobante real. Requiere el permiso nuevo `settings`.
- **Comprobante 58/80 mm**: la plantilla del comprobante respeta el ancho
  configurado y agrega un selector **58 mm / 80 mm** que recarga la vista con
  `?width=58` u `?width=80`. La garantía se imprime al final del ticket.
- **Pulido final**: áreas seguras de iOS, foco visible, regla de 16 px para evitar
  el zoom automático en iPhone, respeto a `prefers-reduced-motion`, banner de
  conexión, aviso de actualización del service worker y corrección de la
  codificación UTF-8 de las pantallas existentes.
- **Dispositivos por usuario**: `/dispositivos` permite seleccionar, guardar y
  probar la impresora térmica, la impresora de etiquetas y el escáner de códigos
  de barras. Usa WebUSB, Web Serial y WebHID cuando el navegador lo permite, con
  respaldo en el diálogo de impresión del sistema y el escáner tipo teclado. La
  selección se guarda por usuario en `user_devices` y las pruebas quedan
  registradas con fecha y hora.

### Ajustes posteriores a la Fase 6

- **Permiso `devices`** para los tres roles: todos los usuarios pueden abrir
  `/dispositivos`, incluso los vendedores.
- **Migración**: aplicar una sola vez
  `backend/db/migrations/20261027_add_user_devices.sql` en bases existentes. Las
  bases creadas desde `schema.sql` ya incluyen la tabla, el índice y el trigger.
- **Impresión**: el navegador no puede preseleccionar una impresora de Windows.
  La selección guardada identifica y prueba el equipo, pero la impresora final se
  elige en el diálogo del sistema. La impresión directa sin diálogo requeriría un
  agente local, fuera del alcance del proyecto.
- **Página de prueba**: `/dispositivos/prueba` imprime un ticket térmico o una
  etiqueta 50 × 30 mm con Code128 y registra el resultado cuando el usuario
  confirma que la prueba salió bien.
- **Módulo de deudas (`/deudas`) e integración con Proveedores**: cuentas por pagar
  ligadas a un dispositivo, un producto o un objeto libre, con acreedor vinculado
  o libre, abonos individuales y total general. Permite ver el hero metric **«Total
  que debo en total»** y la tarjeta interactiva **«¿Cuánto le debo a cada proveedor?»**
  con saldo adeudado, monto abonado y deudas vencidas. Solo para `administrador` y
  `superadministrador`.
- **Módulo de Proveedores (`/proveedores`)**: pestaña dedicada bajo el grupo
  **ADMINISTRACIÓN** en la barra lateral. Permite registrar, editar, buscar y listar
  proveedores mayoristas con todos sus datos (Razón social, NIT/CC, teléfono,
  correo, dirección, notas) y ver su saldo pendiente en vivo.
- **Separación estricta entre Clientes y Proveedores**: en la tabla `people` se
  incorporaron las columnas `is_supplier` e `is_customer`. Los clientes que compran
  en el punto de venta POS quedan marcados como `is_customer = true, is_supplier = false`,
  evitando que aparezcan mezclados en la lista de proveedores o en el desplegable de
  deudas. Al crear proveedores desde `/proveedores` o desde el botón rápido `+ Crear nuevo proveedor`
  en deudas, se guardan con `is_supplier = true`.
- **Desplegable de proveedores en Deudas**: al registrar una deuda (`#btn-new-debt`),
  el selector agrupa con `<optgroup>` los **Proveedores guardados** (con su NIT/CC)
  y los **Acreedores de deudas anteriores** (historial libre), permitiendo vincular
  la deuda mediante `creditor_person_id` y `creditor_name`.
- **Protección contra borrado con saldo**: no se permite eliminar un proveedor
  (`DELETE /api/people/<id>`) si tiene deudas activas con saldo pendiente > 0.
- **Compras de usados con deuda**: el administrador puede indicar `debt_amount`
  por equipo. Se crea una deuda por equipo y el egreso de caja en efectivo se
  reduce a `total - debt_total`.
- **Rediseño de interfaz 2026 · «Bisel»**: capa `frontend/css/theme.css` sobre
  `styles.css` con una dirección de aparato: bisel negro (barra superior y riel
  lateral), superficie de papel cálida y el amarillo del logo como única señal
  luminosa; el rojo queda para la acción principal. La marca se reconstruye con
  el wordmark hueco `MONSTER` y un teléfono en lugar de la «o» (Poppins 800
  autoalojada). El menú lateral se agrupa en Operación, Inventario, Servicio y
  Administración; se agrega búsqueda de páginas con `Ctrl/Cmd + K` o `/`, barra
  inferior en móvil y un inicio con estado del sistema, accesos por área, sesión
  y estado del proyecto plegable. Todo se implementa en `frontend/js/shell.js` y
  en el HTML sin renombrar ids ni atributos `data-*`, y sin tocar el backend.

### Fase 5 (anterior)

- **Dashboard** (`/dashboard`): ventas de hoy y del mes, ticket promedio y, para
  `superadministrador` y `administrador`, costo y utilidad estimados. Incluye
  tendencia de 7 a 31 días, desglose por medio de pago, inventario (equipos,
  unidades, bajo mínimo, costo y valor), operación (mantenimientos, préstamos y
  alertas), resumen de caja del día, productos más vendidos, ventas recientes y
  lista de productos bajo mínimo.
- **Caja** (`/caja`): apertura por tienda y fecha de negocio, movimientos
  manuales de `ingreso`/`egreso` (solo efectivo), cierre con foto de ventas por
  medio de pago, otros ingresos, egresos, efectivo esperado, efectivo contado y
  diferencia. El efectivo esperado se calcula como
  `apertura + ingresos en efectivo - egresos en efectivo`. Las ventas generan
  movimientos de caja automáticos. Una caja cerrada rechaza movimientos y solo
  puede reabrirse con un motivo; el cierre conserva el motivo y el estado
  `reabierta`.
- **Reportes** (`/reportes`): ventas (por día, medio de pago, vendedor o
  producto), inventario, compras, mantenimientos, préstamos y caja. El rango por
  defecto es el mes actual. El `superadministrador` puede ver todas las tiendas o
  filtrar una; el `administrador` queda limitado a la suya.
- **Exportaciones**: CSV en UTF-8 con BOM y separador `;` (compatible con Excel
  en español) y XLSX con `openpyxl`, con el mismo alcance y filtros del reporte
  visible.
- **Permisos nuevos**: `dashboard` para los tres roles; `cash` y `reports` solo
  para `superadministrador` y `administrador`. Los vendedores ven el dashboard
  sin costos, utilidad, valor de inventario ni tarjeta de caja, y no acceden a
  caja ni reportes.
- **Seed coherente**: las aperturas del día se insertan antes de los movimientos
  y las ventas generan sus movimientos de caja, de modo que el efectivo esperado
  coincide con los movimientos registrados.

### Ajustes posteriores a la Fase 5

- **Reparación pendiente**: al ingresar un equipo usado se puede marcar la casilla
  *Reparación pendiente*. El indicador queda en `devices.repair_pending` y el
  equipo aparece en la sección **Pendientes de reparación** de `/mantenimientos`.
  Desde allí se puede enviar a servicio con el equipo preseleccionado o marcar la
  reparación como resuelta sin crear una orden. Al devolver una orden de servicio
  el indicador se limpia automáticamente; si la orden se cancela, el equipo sigue
  pendiente.
- **Etiqueta inmediata**: después de registrar una compra de usados, un
  dispositivo nuevo (teléfono o tablet) o un producto de catálogo, la interfaz
  ofrece imprimir la etiqueta en el momento y abre `/etiquetas` con el equipo o
  producto preseleccionado.
- **Migración**: las bases existentes deben aplicar
  `backend/db/migrations/20261027_add_repair_pending.sql` una sola vez. Las bases
  creadas desde `schema.sql` ya incluyen la columna y su índice parcial.

### Fase 4 (anterior)

- **Mantenimientos** (`/mantenimientos`): envío de equipos en stock a servicio
  técnico, cálculo de vencimiento por horas estimadas, contacto con el técnico,
  aplazamiento de la entrega, devolución con costo y cancelación con motivo. El
  equipo sale del stock al enviarse y vuelve a `en_stock` al devolverse o
  cancelarse; cada movimiento deja un `device_event`.
- **Técnicos y tipos de reparación** (`/tecnicos`): CRUD de técnicos por tienda
  con activación/desactivación y borrado lógico, y catálogo global de tipos de
  reparación con horas estimadas por defecto.
- **Préstamos** (`/prestamos`): los préstamos **a persona** son **ventas a
  crédito** con un plazo en días definido al crearlos. El equipo queda reservado
  (`prestado`) y el cliente puede pagar en cualquier momento: al cobrar se genera
  una **venta real** con comprobante, método de pago y movimiento de caja, el
  equipo pasa a `vendido` y el préstamo a `pagado`. Si el cliente devuelve los
  ítems antes de pagar, vuelven al stock y el préstamo queda `devuelto`. Los
  **traslados entre tiendas** siguen quedando `pendiente_recepcion` hasta que la
  tienda destino confirma; entonces el equipo cambia de tienda. Al crear el
  préstamo, el **lector de códigos** permite buscar el equipo por IMEI o el
  producto por código de barras/SKU y agregarlo al borrador con Enter.
- **Precios de préstamo**: el precio mínimo de cada ítem es su costo de compra.
  El administrador ve el costo y botones de ganancia (`$0`, `$10.000`, `$20.000`,
  `$50.000`, `$100.000`) más un campo personalizado; el vendedor solo ve el precio
  de venta sugerido, editable. El backend valida `unit_price >= unit_cost`.
- **Alertas globales**: campana en todas las pantallas autenticadas. Agrupa
  mantenimientos vencidos y préstamos vencidos: los préstamos a persona usan la
  fecha de pago (`due_date`) y los traslados entre tiendas usan
  `LOAN_ALERT_DAYS` (5) desde `loan_date`. Cada usuario puede marcarlas como
  `pendiente`, `contactado`, `pospuesto` o `resuelto`; el estado es por usuario y
  las resueltas o pospuestas con fecha futura se ocultan del contador.
- **Permisos nuevos**: `maintenance`, `technicians`, `repair_types`, `loans`,
  `loans_request` y `alerts`. Los vendedores solo pueden solicitar préstamos a
  personas y consultar sus alertas; no ven mantenimientos, técnicos ni costos.
- Reglas de alcance por tienda en todos los endpoints: un administrador no puede
  operar órdenes, técnicos, préstamos ni alertas de otra tienda.

### Fase 3 (anterior)

- **Punto de venta** (`/ventas`) mobile-first: búsqueda por marca, modelo, SKU o
  nombre, pestañas *Todo / Equipos / Productos* y escaneo de IMEI o código de
  barras con lector USB/Bluetooth.
- Carrito con cantidades para productos por cantidad, equipos serializados
  únicos, descuento por artículo, precio de venta editable en los equipos y
  total calculado en el navegador con validación final en el servidor.
- **Cliente obligatorio** para equipos con IMEI: búsqueda por nombre, cédula o
  teléfono, o registro rápido sin salir de la venta. Los productos por cantidad
  no lo exigen.
- **Pagos**: efectivo, transferencia, tarjeta o mixto. El pago mixto exige al
  menos dos métodos con monto mayor que cero y una suma exacta al total.
- **Comprobante imprimible** en `/ventas/<id>/comprobante`, plantilla Jinja2 de
  58 u 80 mm (`TICKET_WIDTH_MM`), con botón *Imprimir*, cierre de ventana y
  autoimpresión con `?auto=1`. Los métodos de pago se muestran en español.
- **Historial** (`/ventas/historial`) con filtros por texto (comprobante,
  cliente, cédula o IMEI), estado, método de pago y rango de fechas (últimos 30
  días por defecto), estadísticas y detalle completo de cada venta.
- **Anulación** solo para `superadministrador` y `administrador`: motivo de 5 a
  500 caracteres, devolución de equipos a `en_stock`, reposición de stock,
  movimientos `devolucion`, eventos `anulacion`, egreso de caja por la parte en
  efectivo y registro de `cancelled_by`, `cancelled_at` y `cancellation_reason`.
- Comprobantes correlativos por tienda desde `invoice_sequences` con bloqueo de
  fila (`CEN-000001`, `NOR-000001`).
- Permisos nuevos: `sales` (POS e historial) y `sales_cancel` (anulaciones).
- Auditoría de `create_sale` y `cancel_sale`; el comprobante se sirve con
  `Cache-Control: no-store`.

### Fase 2 (anterior)

- Catálogo de categorías y productos con SKU/código de barras únicos, precios,
  costo, atributos JSON y activación.
- Inventario por tienda: stock por cantidad, stock mínimo, movimientos y equipos
  serializados por IMEI con validación Luhn y trazabilidad (`device_events`).
- Compras de equipos usados con persona vendedora, varios equipos y creación
  automática de dispositivos.
- Etiquetas Code128 con tamaños configurables y vista previa; las etiquetas de
  equipos muestran estado (`Nuevo`, `Exhibición`, `Recibido`), color, memoria y
  batería.
- Pantallas `/catalogo`, `/inventario`, `/compras-usados` y `/etiquetas`, con
  selector de tienda para el superadministrador.
- Permisos `catalog`, `inventory`, `inventory_view`, `purchases`,
  `purchases_used` y `labels`.

### Fase 1 (anterior)

- Esquema PostgreSQL completo: 25 tablas, checks, FKs `ON DELETE RESTRICT`,
  índices, índices únicos parciales, trigger `updated_at` y borrado lógico.
- Seed repetible con 2 tiendas, 5 usuarios, 10 personas, 7 categorías,
  17 productos, 24 dispositivos, 6 compras de usados, 47 ventas, técnicos,
  mantenimientos (uno vencido), préstamos (uno a persona vencido y otro devuelto)
  y cierre de caja.
- Login con JWT en cookie httpOnly + CSRF double-submit.
- Roles y alcance por tienda validados en el backend.
- Gestión de tiendas y usuarios con reglas por rol.
- Menú lateral plegable en escritorio con animación suave y preferencia
  recordada; en móvil funciona como cajón deslizante. El contenido ocupa todo
  el ancho disponible sin barra de desplazamiento horizontal.

Credenciales de prueba (solo desarrollo):

| Rol | Correo | Contraseña | Tienda |
|---|---|---|---|
| superadministrador | `superadmin@monster.test` | `Super123*` | Todas |
| administrador | `admin1@monster.test` | `Admin123*` | Monster Centro |
| administrador | `admin2@monster.test` | `Admin123*` | Monster Norte |
| vendedor | `vendedor1@monster.test` | `Vende123*` | Monster Centro |
| vendedor | `vendedor2@monster.test` | `Vende123*` | Monster Norte |

Estas cuentas **no existen en producción**: solo se crean al ejecutar `seed.sql`.
Para el servidor real usa `init_db.py --production` y `backend/db/create_admin.py`
(ver `deploy/README.md`).

---

## 2. Estructura

```
proyecto-crud/
├─ backend/
│  ├─ db/
│  │  ├─ schema.sql          DDL completo
│  │  ├─ seed.sql            datos de prueba relativos a NOW()
│  │  ├─ init_db.py          crea BD + schema + seed
│  │  ├─ migrations/         migraciones incrementales
│  │  └─ README_DB.md        instalación PostgreSQL / Docker
│  ├─ python/
│  │  ├─ app.py              entrada Flask
│  │  ├─ config.py           lectura de .env
│  │  ├─ database.py         engine y sesiones SQLAlchemy
│  │  ├─ models.py           modelos ORM
│  │  ├─ services/           auth, tiendas, usuarios, catálogo, inventario,
│  │  │                     compras de usados, etiquetas, ventas,
│  │  │                     mantenimientos, préstamos, alertas, dashboard,
│  │  │                     caja, reportes, configuración y dispositivos
│  │  └─ utils/              JWT, bcrypt, CSRF, permisos, auditoría, validaciones
│  ├─ routes/                 blueprints /api/*
│  └─ templates/              receipt.html (comprobante 58/80 mm)
├─ frontend/
│  ├─ css/                    estilos globales + SweetAlert2 + login
│  ├─ html/                   login, home, tiendas, usuarios, catálogo,
│  │                          inventario, compras de usados, ventas,
│  │                          historial de ventas, mantenimientos,
│  │                          técnicos, préstamos, etiquetas, dashboard,
│  │                          caja, reportes, configuración, dispositivos,
│  │                          prueba de impresión, offline, 404
│  ├─ js/                     app.js + alerts.js + scripts por pantalla +
│  │                          code128.js + pwa.js
│  ├─ icons/                  iconos PWA (192, 512, maskable, apple-touch)
│  ├─ manifest.webmanifest    manifiesto PWA
│  ├─ sw.js                   service worker
│  └─ favicon.svg
├─ json/
│  ├─ repair_types.json      catálogo inicial de reparaciones
│  ├─ label_sizes.json       tamaños de etiqueta y Code128
│  └─ settings.json          valores por defecto del sistema
├─ docs/
│  ├─ UI_CONTRACT.md         endpoints, ids y data-* estables (Fases 1 a 6)
│  ├─ PHASE1_TESTS.md        checklist de la Fase 1
│  ├─ PHASE2_TESTS.md        checklist y prueba automática de la Fase 2
│  ├─ PHASE3_TESTS.md        prueba automática y verificación visual de la Fase 3
│  ├─ PHASE4_TESTS.md        prueba automática y verificación visual de la Fase 4
│  ├─ PHASE5_TESTS.md        prueba automática y verificación visual de la Fase 5
│  └─ PHASE6_TESTS.md        prueba automática y verificación visual de la Fase 6
├─ context.md                contexto completo para otra IA
├─ .env                      configuración local (no versionar)
├─ .env.example              plantilla
├─ .gitignore
├─ README.md
└─ requirements.txt
```

`backend/templates` contiene la plantilla Jinja2 del comprobante. Es el único
punto donde se usa Jinja2; el resto del frontend es HTML/CSS/JS estático.

---

## 3. Instalación rápida

### 3.1 PostgreSQL

Sigue **`backend/db/README_DB.md`**. Incluye:

- instalación de PostgreSQL 16 en Windows,
- creación del rol `monster_user` y la base `monster_db`,
- alternativa con Docker,
- verificación, backups y problemas frecuentes.

Resumen con Docker:

```powershell
docker run --name monster-postgres `
  -e POSTGRES_DB=monster_db `
  -e POSTGRES_USER=monster_user `
  -e POSTGRES_PASSWORD=monster_pass_2026 `
  -p 5432:5432 `
  -d postgres:16
```

### 3.2 Python

Desde `proyecto-crud/`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edita `.env`:

```dotenv
DATABASE_URL=postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_db
SECRET_KEY=<genera_una_clave_larga>
FLASK_ENV=development
LOAN_ALERT_DAYS=5
STORE_TIMEZONE=America/Bogota
TICKET_WIDTH_MM=80
SESSION_HOURS=12
```

Genera la clave:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

### 3.3 Crear y poblar la base

```powershell
python backend/db/init_db.py
```

El comando crea `monster_db` si falta, ejecuta `schema.sql` (destructivo) y
`seed.sql`. Para reiniciar todo, se vuelve a ejecutar el mismo comando.

### 3.4 Levantar Flask

```powershell
python backend/python/app.py
```

Abre <http://127.0.0.1:5000/login>.

Verificación directa:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

**PWA**: el botón **Instalar app** aparece en el pie del menú lateral. El
service worker y la instalación requieren `localhost` o HTTPS. En iPhone/iPad
abre la app en **Safari**, toca **Compartir** y elige **Agregar a pantalla de
inicio**; en Android/Chrome usa el menú del navegador o el botón de instalación.

---

## 4. Pruebas

La Fase 1 fue probada contra **PostgreSQL 16.2** temporal con 75 comprobaciones
de esquema, seed, API, CSRF y permisos. Resultado: **0 fallos**.

La Fase 2 se probó contra una instancia PostgreSQL 16 temporal con **92
comprobaciones**: páginas, permisos, aislamiento por tienda, catálogo,
inventario, dispositivos, escaneo, personas, compras de usados, etiquetas
(estado, color, memoria y batería) y auditoría. Resultado: **0 fallos**.

La Fase 3 se probó contra una instancia PostgreSQL 16 temporal con **158
comprobaciones**: páginas y recursos, permisos `sales`/`sales_cancel`,
aislamiento por tienda, catálogo del POS, escaneo, ventas de productos y de
equipos, cliente obligatorio, pago mixto, descuentos, comprobante correlativo,
historial con filtros, detalle, anulación con devolución de stock y caja, y
auditoría. Resultado: **0 fallos**. Las regresiones de Fase 1 (**75/75**) y
Fase 2 (**92/92**) también quedaron sin fallos.

Además se verificó la interfaz en Chrome headless con **67 comprobaciones
visuales** a 390×844 (iPhone) y 1440×900 (escritorio): cero desbordes
horizontales, menú lateral plegable, cálculos del carrito, avisos de pago mixto,
modales de detalle y anulación, tabla con scroll interno en móvil y comprobante
de 80 mm. Resultado: **0 fallos**.

La Fase 4 se probó contra PostgreSQL 16.15 con **95 comprobaciones de API**:
técnicos y tipos de reparación (CRUD, duplicados, borrado lógico), flujo completo
de mantenimiento (envío, contacto, aplazamiento, devolución con costo y
cancelación), préstamos a persona como ventas a crédito (plazo, precio mínimo,
cobro con venta real, devolución y cancelación), traslados entre tiendas
(confirmación en destino y devolución), alertas (conteos por tienda, estado por
usuario, posposición y resolución), permisos de vendedor y aislamiento por
tienda. Resultado: **0 fallos**.

La interfaz de la Fase 4 se verificó en Chrome real (Playwright) con **102
comprobaciones visuales** a 390×844 y 1440×900: cero desbordes horizontales en
las tres pantallas y en todos los modales, formularios de mantenimiento,
préstamo y técnico, detalle de orden y préstamo, campana de alertas con tarjetas
y acciones, y visibilidad de menús según el rol. Resultado: **0 fallos**.

La Fase 5 se probó contra PostgreSQL 16.15 con **197 comprobaciones de API**:
permisos y aislamiento por tienda de `dashboard`, `cash` y `reports`, dashboard
para los tres roles (alcance, tendencia, medios de pago, costos ocultos para
vendedor), flujo completo de caja (apertura, ingresos, egresos, cierre con
diferencia, bloqueo de movimientos y reapertura con motivo), los seis reportes
con sus agrupaciones y validaciones de fechas, y todas las exportaciones CSV y
XLSX. Resultado: **0 fallos**.

La interfaz de la Fase 5 se verificó en Chrome real (Playwright) con **144
comprobaciones visuales** a 390×844 y 1440×900: cero desbordes horizontales en
dashboard, caja y reportes, gráficos y barras visibles, modales de ingreso y
cierre que caben en pantalla, descargas CSV/XLSX reales, menús por rol y aviso de
acceso restringido con redirección para vendedores. Resultado: **0 fallos**.

La Fase 6 se probó contra PostgreSQL 16 con **101 comprobaciones de API**:
permisos y aislamiento de `settings`, lectura global y por tienda, validaciones de
ancho/garantía/etiqueta, persistencia y restauración, efecto del tamaño de
etiqueta en `/api/labels/config`, comprobante con ancho configurado y override
`?width=58|80`, manifiesto, service worker, página offline, iconos y contrato de
UI en todas las páginas. Resultado: **0 fallos**.

La interfaz de la Fase 6 se verificó en Chrome real (Playwright) con **53
comprobaciones visuales** a 390×844 y 1366×900: configuración global y por
tienda, cambio de ancho con vista previa, guardado y persistencia, comprobante
58/80 real, etiqueta predeterminada, service worker registrado, botón de
instalación, banner offline, menú móvil, bloqueo de vendedores y página sin
conexión. Resultado: **0 fallos**.

Los ajustes de **reparación pendiente y etiqueta inmediata** se probaron con
**31 comprobaciones de API**: permisos y alcance por tienda del listado de
pendientes, compra de usados con y sin la casilla, aparición y salida del
listado al enviar a servicio, limpieza al devolver la orden, marcado manual como
reparado, y disponibilidad inmediata del equipo o producto recién creado en los
candidatos de etiquetas. Resultado: **0 fallos**.

Los **dispositivos por usuario** se probaron con los tres roles
(`superadministrador`, `administrador` y `vendedor`): permiso `devices`, `GET`,
`PUT`, `POST .../tested`, `DELETE`, CSRF, validación de tipo, página
`/dispositivos` y página `/dispositivos/prueba`. Resultado: **0 fallos**. La
interfaz se verificó en Chrome real (Playwright) a 390×844 y 1440×960: tres
tarjetas visibles, guardado y prueba de escáner tipo teclado, estado
`Seleccionado`, ticket térmico y etiqueta 50 × 30 mm con Code128, sin desbordes
horizontales ni errores de JavaScript.

> La instancia embebida usada para las pruebas no incluye la base de datos de
> zonas horarias; por eso el `seed.sql` de prueba se ejecutó sustituyendo
> `America/Bogota` por `UTC`. El archivo entregado conserva `America/Bogota`,
> disponible en cualquier instalación normal de PostgreSQL 16.

Checklists manuales: **`docs/PHASE1_TESTS.md`**, **`docs/PHASE2_TESTS.md`**,
**`docs/PHASE3_TESTS.md`**, **`docs/PHASE4_TESTS.md`**,
**`docs/PHASE5_TESTS.md`** y **`docs/PHASE6_TESTS.md`**.

Comandos de verificación rápida:

```powershell
# Sintaxis Python y JavaScript
.\.venv\Scripts\python.exe -m compileall -q backend
Get-ChildItem frontend\js\*.js | ForEach-Object { node --check $_.FullName }

# JSON
Get-ChildItem json\*.json | ForEach-Object {
  .\.venv\Scripts\python.exe -c "import json,sys; json.load(open(sys.argv[1], encoding='utf-8'))" $_.FullName
}
```

---

## 5. Seguridad

- Contraseñas con **bcrypt costo 12**; nunca se devuelven en la API.
- JWT firmado con HS256 en cookie **httpOnly**; no se guarda en `localStorage`.
- **CSRF double-submit** en todos los métodos de escritura, excepto login.
- Validación de rol y de tienda en cada endpoint, no solo en el frontend.
- Consultas parametrizadas mediante SQLAlchemy.
- Borrado lógico con `deleted_at`; el historial se conserva.
- Auditoría en `audit_log` para login, logout, cambios de usuarios y tiendas,
  catálogo, inventario, personas, compras de usados, etiquetas, ventas
  (`create_sale`, `cancel_sale`) y configuración de impresión
  (`update_settings`).
- Precios de venta tomados del servidor (nunca del navegador); el comprobante y
  los endpoints de venta se sirven con `Cache-Control: no-store`.
- Anulación con motivo obligatorio, devolución de stock y egreso de caja
  registrados en la misma transacción.
- Cabeceras CSP, `X-Frame-Options`, `X-Content-Type-Options` y
  `Referrer-Policy`.
- `.env` fuera de Git; `.env.example` no contiene la clave real.

En producción:

1. Cambia todas las contraseñas del seed.
2. Usa HTTPS y `FLASK_ENV=production` para activar cookies `Secure`.
3. Sirve Flask detrás de un proxy (Nginx/Caddy) y no lo dejes en modo debug.
4. Oculta o elimina el bloque de credenciales de prueba del login.

---

## 6. Fases

| Fase | Alcance | Estado |
|---|---|---|
| 1 | Estructura, PostgreSQL, login/roles, tiendas y usuarios | **Entregada** |
| 2 | Catálogo, inventario, compras de usados, etiquetas y escaneo | **Entregada** |
| 3 | Ventas, comprobante, historial y anulaciones | **Entregada** |
| 4 | Mantenimientos, técnicos, préstamos y alertas | **Entregada** |
| 5 | Dashboard, caja, reportes y exportaciones | **Entregada** |
| 6 | PWA, impresión 58/80 mm, pulido y contrato final de UI | **Entregada** |

Cada fase se entrega y queda a la espera de la confirmación del usuario antes de
continuar.

---

## 7. Limpieza de duplicados

El espacio de trabajo estaba vacío al iniciar el proyecto. Se verificó:

- no existía `SweetAlerts.css` duplicado; solo se usa
  `frontend/css/SweetAlert.css`;
- no existía una carpeta `venv` en la raíz;
- se creó únicamente `.venv`, que está excluido por `.gitignore` y no forma
  parte del código entregable;
- en la Fase 2 se eliminó un `.venv` duplicado en `backend/python/` (45,6 MB) y
  las carpetas `__pycache__` generadas durante las pruebas.

No se eliminaron archivos del usuario porque no había archivos previos.

---

## 8. Documentos relacionados

- [[MONSTER]]: índice de la bóveda (estado, rutas, arranque y convenciones).
- [[context]]: contexto completo del proyecto para otra IA o para retomarlo
  sin releer todo el código (arquitectura, permisos, API, recetas de cambio).
- [[README_DB|backend/db/README_DB.md]]: PostgreSQL, Docker, reinicio y backups.
- [[UI_CONTRACT|docs/UI_CONTRACT.md]]: endpoints, roles, ids del DOM y atributos
  `data-*`.
- [[PHASE1_TESTS|docs/PHASE1_TESTS.md]]: pruebas manuales de la Fase 1.
- [[PHASE2_TESTS|docs/PHASE2_TESTS.md]]: prueba automática y checklist de la
  Fase 2.
- [[PHASE3_TESTS|docs/PHASE3_TESTS.md]]: prueba automática, verificación visual
  y checklist de la Fase 3.
- [[PHASE4_TESTS|docs/PHASE4_TESTS.md]]: prueba automática, verificación visual
  y checklist de la Fase 4.
- [[PHASE5_TESTS|docs/PHASE5_TESTS.md]]: prueba automática, verificación visual
  y checklist de la Fase 5.
- [[PHASE6_TESTS|docs/PHASE6_TESTS.md]]: prueba automática, verificación visual
  y checklist de la Fase 6 (PWA, impresión y configuración).
