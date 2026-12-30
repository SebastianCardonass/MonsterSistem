---
up: "[[MONSTER]]"
tags:
  - monster
  - contrato
aliases:
  - Contrato UI
---

# Contrato de UI y API - Fases 1 a 6

Este documento fija los **endpoints**, los **ids del DOM** y los atributos `data-*`
que el frontend y el backend comparten. Cualquier fase posterior debe conservar
estos nombres; si un elemento cambia de lugar, se conserva su id.

- Fase: **6 de 6** (PWA, impresión 58/80 mm, configuración y pulido final).
- Prefijo API: `/api`.
- Formato de respuesta: JSON UTF-8.
- Zona horaria de negocio: `America/Bogota`.
- Moneda: `COP`.

---

## 1. Autenticación y seguridad

### Sesión

- Login: `POST /api/auth/login` con JSON `{ "email": "...", "password": "..." }`.
- El backend responde con una cookie **httpOnly** `monster_token` (JWT) y una cookie
  legible `monster_csrf`.
- El JWT incluye `sub`, `role`, `store_id`, `iat`, `exp`; la sesión dura
  `SESSION_HOURS` (12 por defecto).
- El frontend guarda el token CSRF en `sessionStorage` y lo envía en la cabecera
  `X-CSRF-Token`.
- **Todos** los métodos `POST`, `PUT` y `DELETE` de `/api/*` requieren la pareja
  cookie + cabecera CSRF. La única excepción es `POST /api/auth/login`.
- No se usa CORS: frontend y API son del mismo origen.
- La cookie de sesión usa `SameSite=Lax`; en producción (`FLASK_ENV=production`)
  además usa `Secure`.

### Roles y permisos

| Permiso | superadministrador | administrador | vendedor |
|---|:---:|:---:|:---:|
| `dashboard` | sí | sí | sí |
| `stores` | sí | no | no |
| `users` | sí | sí (solo vendedores de su tienda) | no |
| `catalog` | sí | sí | no |
| `inventory` (gestión) | sí | sí | no |
| `inventory_view` (consulta) | sí | sí | sí |
| `purchases` (compras de usados) | sí | sí | no |
| `purchases_used` | sí | sí | sí |
| `labels` | sí | sí | sí |
| `sales` (POS e historial) | sí | sí | sí |
| `sales_cancel` (anulaciones) | sí | sí (su tienda) | no |
| `maintenance` | sí | sí | no |
| `technicians` | sí | sí | no |
| `repair_types` | sí | sí | no |
| `loans` (gestión completa) | sí | sí | no |
| `loans_request` (solicitud) | no | no | sí |
| `alerts` | sí | sí | sí |
| `cash` (caja) | sí | sí (su tienda) | no |
| `reports` (reportes y exportaciones) | sí | sí (su tienda) | no |
| `settings` (impresión y etiquetas) | sí (global o por tienda) | sí (su tienda) | no |
| `devices` (impresoras y escáner) | sí | sí | sí |
| `debts` (deudas por objeto) | sí | sí | no |
| `suppliers` (proveedores y acreedores) | sí | sí | no |

Reglas de alcance que el backend valida siempre:

- `superadministrador`: sin tienda asignada; puede ver y operar todas las tiendas.
- `administrador`: una tienda; solo gestiona vendedores de esa tienda.
- `vendedor`: una tienda; no gestiona tiendas ni usuarios.
- Nunca se confía en el rol que envía el navegador: se lee del usuario de la BD
  asociado al JWT.
- El vendedor solo puede **crear y consultar** préstamos a personas
  (`loans_request`). Confirmar recepciones, devolver o cancelar préstamos exige
  `loans`, igual que mantenimientos, técnicos y tipos de reparación.
- `/api/people` acepta `purchases`, `purchases_used` o `loans_request` para
  listar, crear y consultar personas; el vendedor puede registrar el cliente de
  un préstamo sin acceso a compras de usados.

### Envoltura de respuestas

Éxito:

```json
{ "ok": true, "data": { } }
```

Error:

```json
{
  "ok": false,
  "message": "Mensaje en español para el usuario.",
  "errors": { "campo": "Detalle opcional." }
}
```

Códigos usados: `200`, `201`, `400`, `401`, `403`, `404`, `405`, `409`, `413`,
`422`, `500`, `503`.

---

## 2. Endpoints

### 2.1 Salud

| Método | Ruta | Rol | Descripción |
|---|---|---|---|
| GET | `/api/health` | público | Comprueba PostgreSQL y devuelve `status`, `database`, `database_version`, `server_time`, `engine`. |

### 2.2 Autenticación

| Método | Ruta | Rol | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| POST | `/api/auth/login` | público | `email`, `password` | `{ user, permissions, csrf_token, config }` + cookies |
| GET | `/api/auth/me` | autenticado | — | Igual que login; crea cookie CSRF si faltaba |
| POST | `/api/auth/logout` | autenticado (+CSRF) | — | Mensaje y cookies borradas |
| POST | `/api/auth/change-password` | autenticado (+CSRF) | `current_password`, `new_password` | Mensaje de éxito |

Objeto `user`:

```json
{
  "id": 1,
  "full_name": "Andrea Administradora Centro",
  "email": "admin1@monster.test",
  "role": "administrador",
  "phone": "3000000002",
  "is_active": true,
  "store_id": 1,
  "store_name": "Monster Centro",
  "store_code": "CEN",
  "store_timezone": "America/Bogota",
  "last_login_at": "2026-10-26T14:00:00-05:00",
  "created_at": "2026-09-01T09:00:00-05:00",
  "updated_at": "2026-10-26T14:00:00-05:00"
}
```

Objeto `config`:

```json
{
  "timezone": "America/Bogota",
  "currency": "COP",
  "loan_alert_days": 5,
  "ticket_width_mm": 80,
  "session_hours": 12
}
```

### 2.3 Tiendas

| Método | Ruta | Rol | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/stores` | autenticado | `include_inactive=true` opcional | Lista de tiendas visibles según rol |
| GET | `/api/stores/<id>` | autenticado | — | Tienda; 403 si es de otra tienda |
| POST | `/api/stores` | superadministrador (+CSRF) | `name`, `code`, `address?`, `phone?`, `email?` | Tienda creada (`201`) |
| PUT | `/api/stores/<id>` | superadministrador (+CSRF) | `name?`, `address?`, `phone?`, `email?`, `is_active?` | Tienda actualizada |
| DELETE | `/api/stores/<id>` | superadministrador (+CSRF) | — | Borrado lógico; falla si hay usuarios activos o dispositivos |

- `code` es inmutable después de crear la tienda y se usa como prefijo del
  comprobante.
- Crear una tienda también crea su fila en `invoice_sequences`.
- Una tienda inactiva no permite iniciar sesión a sus usuarios.

Objeto `store`:

```json
{
  "id": 1,
  "name": "Monster Centro",
  "code": "CEN",
  "address": "Calle 10 # 5-20, Local 101",
  "phone": "3101110001",
  "email": "centro@monster.test",
  "timezone": "America/Bogota",
  "is_active": true,
  "created_at": "2026-09-01T09:00:00-05:00",
  "updated_at": "2026-09-01T09:00:00-05:00"
}
```

### 2.4 Usuarios

| Método | Ruta | Rol | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/users` | superadministrador / administrador | `store_id?`, `role?`, `search?`, `include_inactive?` | Lista filtrada por alcance |
| GET | `/api/users/<id>` | superadministrador / administrador | — | Usuario permitido |
| POST | `/api/users` | superadministrador / administrador (+CSRF) | `full_name`, `email`, `password`, `role?`, `store_id?`, `phone?` | Usuario creado (`201`) |
| PUT | `/api/users/<id>` | superadministrador / administrador (+CSRF) | `full_name?`, `email?`, `phone?`, `role?`, `store_id?`, `is_active?` | Usuario actualizado |
| POST | `/api/users/<id>/reset-password` | superadministrador / administrador (+CSRF) | `new_password` | Mensaje de éxito |
| DELETE | `/api/users/<id>` | superadministrador / administrador (+CSRF) | — | Borrado lógico; no permite autoeliminarse |

Reglas:

- El administrador que crea usuarios fuerza `role=vendedor` y
  `store_id=su tienda`, aunque envíe otros valores.
- El administrador solo puede ver/editar/resetear vendedores de su tienda.
- Un superadministrador no tiene tienda (`store_id=null`).
- No se puede desactivar/eliminar al último superadministrador activo.
- El correo es único sin distinguir mayúsculas.
- La contraseña exige mínimo 10 caracteres, al menos una letra y un número,
  y máximo 72 bytes.

### 2.5 Catálogo

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/catalog/categories` | `catalog` o lectura de inventario/usados/etiquetas | `include_inactive?`, `search?` | Lista de categorías |
| POST | `/api/catalog/categories` | `catalog` (+CSRF) | `name`, `description?`, `control_type`, `allows_used?`, `has_battery?`, `has_memory?`, `is_active?` | Categoría creada (`201`) |
| GET | `/api/catalog/categories/<id>` | `catalog` | — | Categoría con conteos |
| PUT | `/api/catalog/categories/<id>` | `catalog` (+CSRF) | campos parciales | Categoría actualizada |
| DELETE | `/api/catalog/categories/<id>` | `catalog` (+CSRF) | — | Borrado lógico; falla si tiene productos o dispositivos |
| GET | `/api/catalog/products` | `catalog` | `store_id?`, `category_id?`, `search?`, `include_inactive?`, `low_stock?` | Lista de productos con stock de la tienda |
| POST | `/api/catalog/products` | `catalog` (+CSRF) | `category_id`, `name`, `brand?`, `sku`, `barcode`, `suggested_price?`, `cost?`, `attributes?`, `is_active?`, `initial_stock?`, `min_quantity?`, `stock_store_id?` | Producto creado (`201`) |
| GET | `/api/catalog/products/<id>` | `catalog` | — | Producto con stock |
| PUT | `/api/catalog/products/<id>` | `catalog` (+CSRF) | campos parciales | Producto actualizado |
| DELETE | `/api/catalog/products/<id>` | `catalog` (+CSRF) | — | Borrado lógico; falla si tiene existencias |

Reglas:

- `control_type`: `serializado` o `por_cantidad`; no se puede cambiar si la
  categoría ya tiene productos o dispositivos.
- `sku` y `barcode` son únicos sin distinguir mayúsculas (índices parciales).
- El nombre de la categoría es único sin distinguir mayúsculas.
- Crear un producto inicializa `stock_levels` en todas las tiendas. Si se envía
  `stock_store_id`, esa tienda recibe `initial_stock` y `min_quantity`.
- `store_id` en la consulta solo lo usa el superadministrador; los demás roles
  quedan limitados a su tienda.

Objeto `product` (resumen):

```json
{
  "id": 18,
  "category_id": 4,
  "category_name": "Audífonos",
  "name": "Bocina Bluetooth",
  "brand": "Monster",
  "sku": "BOC-BT1",
  "barcode": "7709999000011",
  "suggested_price": "180000.00",
  "cost": "90000.00",
  "attributes": { "conexion": "Bluetooth" },
  "is_active": true,
  "stock": { "quantity": 7, "min_quantity": 3 },
  "stock_total": 7,
  "low_stock": false,
  "created_at": "2026-10-26T14:00:00-05:00",
  "updated_at": "2026-10-26T14:00:00-05:00"
}
```

### 2.6 Inventario

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/inventory/summary` | `inventory` o `inventory_view` | `store_id?` | Totales de stock y equipos |
| GET | `/api/inventory/position` | `inventory` | `store_id?`, `include_capital?` | Teléfonos en stock y cuentas por pagar. Devuelve también `cash` y `plante` salvo con `include_capital=0`. |
| GET | `/api/inventory/stock` | `inventory` o `inventory_view` | `store_id?`, `category_id?`, `search?`, `low_stock?`, `include_zero?` | Filas de `stock_levels` |
| GET | `/api/inventory/movements` | `inventory` o `inventory_view` | `store_id?`, `product_id?`, `limit?` | Movimientos de stock |
| POST | `/api/inventory/adjust` | `inventory` (+CSRF) | `store_id`, `catalog_product_id`, `movement_type`, `quantity`, `reason`, `unit_cost?`, `min_quantity?` | Fila de stock actualizada |
| PUT | `/api/inventory/min-stock` | `inventory` (+CSRF) | `store_id`, `catalog_product_id`, `min_quantity` | Fila de stock actualizada |
| GET | `/api/inventory/devices` | `inventory` o `inventory_view` | `store_id?`, `category_id?`, `status?`, `search?`, `limit?` | Dispositivos serializados |
| GET | `/api/inventory/devices/lookup` | `inventory`, `inventory_view`, `purchases` o `purchases_used` | `imei` (o `code`) | `{found, reactivable, serial_label, device}`; solo lectura |
| POST | `/api/inventory/devices` | `inventory` (+CSRF; `debts` si `has_debt`) | `store_id`, `category_id`, `imei` (vacío en tablet/reloj/portátil), `brand`, `model`, `color?`, `memory_gb?`, `battery_percent?`, `condition?`, `purchase_price?`, `sale_price?`, `observations?`, `has_debt?`, `debt_amount?`, `debt_creditor_name?`, `debt_due_date?`, `debt_notes?`, `serial_number?`, `processor?`, `ram_gb?`, `storage_gb?`, `screen_inches?` | Dispositivo creado (`201`) o reactivado; incluye `reactivated`, `sku`, `barcode` y `debt` si se registró deuda |
| GET | `/api/inventory/devices/<id>` | `inventory` o `inventory_view` | `include_events?` | Dispositivo |
| PUT | `/api/inventory/devices/<id>` | `inventory` (+CSRF) | campos parciales (incluye los cinco de ficha técnica) | Dispositivo actualizado |
| GET | `/api/inventory/devices/<id>/events` | `inventory` o `inventory_view` | — | Historial del equipo |
| POST | `/api/inventory/scan` | `inventory` o `inventory_view` (+CSRF) | `code` (o `imei` / `barcode`), `store_id?` | `scan_type`: `device` o `product` |

Reglas:

- `movement_type`: `entrada`, `salida` o `ajuste`. `entrada`/`salida` exigen
  `quantity >= 1`; `ajuste` fija la cantidad final y falla si no cambia.
- Una `salida` mayor al stock devuelve `409`.
- El IMEI se valida con Luhn y es único global. En categorías de tablet o reloj
  el campo puede ir vacío y el backend genera `TAB-######` / `REL-######`
  (también acepta un código de ese formato escrito a mano).
- `GET /api/inventory/devices/lookup` no modifica nada: devuelve `found`,
  `reactivable` (solo si el equipo está `vendido`), `serial_label` y el
  `device`. Admin/vendedor solo ven equipos de su tienda.
- `POST /api/inventory/devices` con un IMEI/código de un equipo `vendido` lo
  reactiva en la misma fila (`reactivated: true`); con cualquier otro estado
  responde `409`.
- El escaneo busca primero el IMEI y luego el código de barras, respetando la
  tienda activa. Sin coincidencia devuelve `404`.
- Todo ajuste o registro deja un `stock_movements` / `device_events` y una
  entrada de auditoría.
- `GET /api/inventory/position` es solo para `inventory` (administrador y
  superadministrador); el vendedor responde `403`. Devuelve
  `{store_id, phones, cash, debts}`:
  - `phones`: cuenta únicamente dispositivos `en_stock` cuya categoría es
    teléfono (`category_kind = 'phone'`), valorados con `purchase_price`.
    `units`/`cost` es el total; `paid_units`/`paid_cost` son los de plata
    propia; `debt_units`/`debt_cost` los que tienen deuda; `debt_owed` es el
    saldo real por pagar de esos equipos; `undefined_units` cuenta los que aún
    están con `debt_pending`. Un equipo con deuda sin definir vale `$1` hasta
    que Deudas resuelva su costo, así el costo total nunca se mezcla con la
    plata propia.
  - `cash`: `{available, stores, open_stores}`; `available` es la suma del
    efectivo esperado (`cash_service.get_current`) de cada tienda del alcance.
    Las tiendas sin caja abierta aportan `0`.
  - `debts`: la misma forma que `GET /api/debts/summary`
    (`balance`, `active_count`, `overdue_count`, …).
- **Portátiles** (`category_kind = 'laptop'`): son equipos serializados. El
  identificador interno es `LAP-######` (nunca IMEI) y la etiqueta que devuelve
  `serial_label` es **Código**, no «IMEI». Aceptan la ficha técnica
  `serial_number` (serial del fabricante), `processor`, `ram_gb` (1-4096),
  `storage_gb` (1-100000) y `screen_inches` (0.1-40; fuera de rango da `422`);
  los cinco son opcionales, se guardan en `devices` y vuelven en la
  serialización. No usan SIM.
- `POST`/`PUT` de dispositivos generan `sku` y `barcode` automáticos cuando no
  se mandan (`code_service`, con consecutivos compartidos con los productos en
  `code_sequences`). `GET /api/inventory/devices?search=` también encuentra por
  `serial_number`, `sku` y `barcode`.

### 2.7 Personas

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/people` | `purchases`, `purchases_used` o `loans_request` | `search?`, `limit?` | Lista de personas |
| POST | `/api/people` | `purchases`, `purchases_used` o `loans_request` (+CSRF) | `document_type?`, `document_number`, `first_name`, `last_name`, `email?`, `phone?`, `address?`, `notes?` | Persona creada (`201`) |
| GET | `/api/people/<id>` | `purchases`, `purchases_used` o `loans_request` | — | Persona |
| PUT | `/api/people/<id>` | `purchases` (+CSRF) | campos parciales | Persona actualizada |

Reglas: documento único; `document_type` ∈ `CC`, `CE`, `NIT`, `PAS`; el
documento se valida como cédula colombiana cuando aplica.

### 2.8 Compras de usados

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/purchases/used` | `purchases` o `purchases_used` | `store_id?`, `search?`, `limit?` | Compras con ítems |
| POST | `/api/purchases/used` | `purchases` o `purchases_used` (+CSRF) | `store_id`, `person_id?` o `person?`, `payment_method?`, `notes?`, `items[]` | Compra creada (`201`) |
| GET | `/api/purchases/used/<id>` | `purchases` o `purchases_used` | — | Compra con ítems |

`items[]` requiere: `category_id` (serializada y con `allows_used=true`),
`brand`, `model`, `purchase_price`; `imei` es obligatorio salvo en tablets y
relojes, donde puede ir vacío o `null` y se genera `TAB-`/`REL-`; opcionales
`color`, `memory_gb`, `battery_percent`, `condition`, `sale_price`,
`observations`, `repair_pending`, `debt_amount`.

Efectos de una compra:

1. Crea la `purchase` y sus `purchase_items`.
2. Crea un `device` en estado `en_stock` por cada equipo.
3. Añade un `device_events` con `event_type="compra"` por equipo.
4. Si `payment_method="efectivo"`, crea un `cash_movements` de tipo `egreso`.
5. Registra auditoría `create_used_purchase`.

La respuesta incluye `device_count` y `label_device_ids` para encadenar la
impresión de etiquetas.

### 2.9 Etiquetas

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/labels/config` | `labels` | `store_id?` | Tamaños, predeterminado, simbología y moneda |
| GET | `/api/labels/candidates` | `labels` | `store_id?`, `kind?` (`device`/`product`/`all`), `search?`, `limit?` | Etiquetas candidatas |
| POST | `/api/labels/print` | `labels` (+CSRF) | `size`, `copies?`, `device_ids?`, `product_ids?` | Resumen del trabajo (`201`) |

Reglas:

- Los tamaños viven en `json/label_sizes.json`; el tamaño inválido devuelve `422`.
- `copies` va de 1 a 100.
- Cada equipo imprime un evento `etiqueta` con el tamaño y las copias.
- El superadministrador puede imprimir equipos de cualquier tienda; los demás
  roles solo de la propia.
- El navegador genera el Code128 con `frontend/js/code128.js` (sin CDN).
- Los candidatos de equipo incluyen `condition`, `color`, `battery_percent` y
  `memory_gb`. La etiqueta muestra el estado (`Nuevo`, `Exhibición`, `Recibido`),
  el color, la memoria y la batería (`Bat. 88%`); los productos omiten esos datos.
- Estado, color, memoria y batería se renderizan siempre para equipos en los
  cuatro tamaños, sin depender de los `fields` del tamaño. Así una configuración
  vieja en memoria o en caché no puede ocultarlos.
- `GET /api/labels/config` responde con `Cache-Control: no-store`.

### 2.10 Ventas

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/sales/options` | `sales` | `store_id?` (obligatorio para superadministrador), `page_size?`, `page?`, `kind?`, `search?` | `{ store_id, store_name, products[], devices[] }`. Con `page_size`, limita cada lista y agrega `page`, `has_more`, `product_count` y `device_count` de la tienda. `kind` acepta `all`, `product` o `device`. |
| GET | `/api/sales/scan` | `sales` | `code` (IMEI, código de barras o SKU), `store_id?` | `{ type: "device"\|"product", item }` |
| GET | `/api/sales` | `sales` | `store_id?`, `search?`, `status?`, `payment_method?`, `date_from?`, `date_to?`, `limit?` | Lista de ventas |
| POST | `/api/sales` | `sales` (+CSRF) | Ver cuerpo abajo | Venta creada (`201`) |
| GET | `/api/sales/<id>` | `sales` | — | Venta con ítems |
| POST | `/api/sales/<id>/cancel` | `sales_cancel` (+CSRF) | `reason` (5–500) | Venta anulada |

Cuerpo de `POST /api/sales`:

```json
{
  "store_id": 1,
  "person_id": 12,
  "person": {
    "document_type": "CC",
    "document_number": "1077777777",
    "first_name": "Cliente",
    "last_name": "Fase Tres",
    "phone": "3005557788"
  },
  "items": [
    { "type": "device", "device_id": 8, "unit_price": 1800000, "discount": 100000 },
    { "type": "product", "catalog_product_id": 3, "quantity": 2, "discount": 5000 },
    { "type": "product", "catalog_product_id": 7, "quantity": 1, "is_gift": true }
  ],
  "payment_method": "mixto",
  "payment_breakdown": { "efectivo": 249500, "transferencia_1": 150000, "transferencia_2": 99500 },
  "talonario_number": "A-0157",
  "notes": "Opcional"
}
```

Reglas:

- `store_id` es obligatorio para el superadministrador; los demás roles quedan
  atados a su tienda y reciben `403` si envían otra.
- `person_id` o `person` (datos para crear la persona) son obligatorios cuando
  hay al menos un equipo serializado; los productos por cantidad no los exigen.
- Precios: el producto usa siempre `suggested_price`. El equipo usa `sale_price`
  del inventario salvo que se envíe `unit_price`, que permite ajustar el valor en
  el momento de la venta (a veces se negocia por encima). Ese ajuste queda en la
  línea de la venta y **no** modifica el precio del inventario.
- Descuentos: `items[].discount` es el descuento de esa línea y no puede superar
  su valor bruto (`unit_price × quantity`). El `discount` global se acepta por
  compatibilidad (por defecto `0`), pero el POS actual ya no lo envía: el
  descuento se define artículo por artículo.
- `payment_method`: `efectivo`, `transferencia`, `tarjeta` o `mixto`.
  `payment_breakdown` solo aplica a `mixto` y debe tener al menos dos métodos con
  monto mayor que cero que sumen exactamente el total.
- `talonario_number` es el número de la libreta física de comprobantes usada en
  la venta. Se quitan todos los espacios y se guarda en mayúsculas; debe cumplir
  `^[A-Z0-9][A-Z0-9/._-]{0,29}$` (1 a 30 caracteres, sin espacios), si no `422`.
  Es **obligatorio** cuando la venta incluye al menos un equipo serializado
  (teléfonos, tablets, relojes, portátiles → `422` con la clave
  `talonario_number`); en ventas de solo productos por cantidad puede ir vacío
  y se almacena `NULL`. Llega serializado en el objeto de venta, se imprime en
  el ticket térmico y en el detalle del historial, y `search` lo encuentra.
- Máximo 100 ítems por venta; la cantidad de productos no puede superar el stock.
- **Obsequio** (`items[].is_gift`, solo en productos por cantidad): la línea
  regalada se guarda con `line_total = 0`, `discount = bruto` y `gift_value` con
  el valor que tenía; ese valor **se descuenta de los equipos de la misma
  venta**, prorrateado por su `line_total` (la última línea absorbe el redondeo):
  el equipo baja su `unit_price`, su `line_total` y sube su `discount`, que es la
  constancia contable del obsequio. `422` si se marca `is_gift` en un equipo, si
  la venta con obsequios no incluye ningún equipo o si el valor regalado supera
  el valor de los equipos. Se reportan `sale.gift_total` e
  `items[].gift_value`, y el obsequio no entra ni al total cobrado ni a caja.
- **Equipo con deuda**: `items[].debt_pending` no lo manda el cliente, se deriva
  del equipo (`devices.debt_pending` o una deuda vigente con saldo). Esa línea
  suma `sale.debt_pending_total`, **no se cobra** (`payable_total = total −
  debt_pending_total`), no entra al cuadre de caja ni al reporte de cobrados y sí
  aparece en el cierre aparte de Deudas (§2.22).
- `payment_breakdown` admite **varias transferencias**: claves
  `transferencia_1`, `transferencia_2`, … `transferencia_N` (también la clave
  simple `transferencia` cuando es una sola). Se guardan tal cual en el desglose
  y `GET /api/sales?search=` las respeta; solo la parte de `efectivo` genera el
  ingreso de caja.
- **Caja del día (punto 10):** `_assert_cash_open` corre antes de validar el
  carrito. Si la tienda no tiene apertura registrada responde `409`
  («La caja está cerrada. Abre la caja del día antes de vender.») y si existe un
  cierre con `status = 'cerrada'` responde `409` («La caja del día está cerrada.
  Reábrela antes de registrar ventas.»), ambas con `errors.cash`. Una caja
  reabierta (`status != 'cerrada'`) vuelve a permitir vender. No se cobra nada.
- La venta descuenta stock, registra movimientos `salida`, marca los equipos como
  `vendidos`, crea eventos `venta`, genera el ingreso de caja de la parte en
  efectivo y audita `create_sale`.
- `receipt_number` sale de `invoice_sequences` con bloqueo de fila, con formato
  `<prefijo_tienda>-<6 dígitos>`; `receipt_path` es
  `/ventas/<id>/comprobante`.
- Los equipos con IMEI solo pueden venderse una vez (`409` si ya no están
  `en_stock`); los productos serializados del catálogo no se venden por cantidad
  (`422`).

Objeto de venta (`data`):

```json
{
  "id": 48,
  "store_id": 1,
  "store_name": "Monster Centro",
  "store_code": "CEN",
  "user_id": 1,
  "user_name": "Superadministrador Monster",
  "person_id": 12,
  "person": { "id": 12, "full_name": "Cliente Fase Tres", "document_number": "1077777777" },
  "receipt_number": "CEN-000029",
  "sequence_number": 29,
  "subtotal": 500000,
  "discount": 1000,
  "total": 499000,
  "payment_method": "mixto",
  "payment_breakdown": { "efectivo": 249500, "transferencia_1": 150000, "transferencia_2": 99500 },
  "talonario_number": "A-0157",
  "gift_total": 60000,
  "debt_pending_total": 0,
  "status": "completada",
  "cancellation_reason": null,
  "cancelled_by": null,
  "cancelled_by_name": null,
  "cancelled_at": null,
  "notes": null,
  "created_at": "2026-10-27T06:24:00Z",
  "updated_at": "2026-10-27T06:24:00Z",
  "receipt_path": "/ventas/48/comprobante",
  "items": [
    {
      "id": 61,
      "item_type": "product",
      "device_id": null,
      "catalog_product_id": 3,
      "description": "Apple AirPods 1",
      "quantity": 2,
      "unit_price": 250000,
      "discount": 0,
      "line_total": 500000,
      "is_gift": false,
      "gift_value": 0,
      "debt_pending": false,
      "imei": null,
      "serial_label": null,
      "device_status": null,
      "sku": "AUD-AP1",
      "barcode": "7709999000011"
    }
  ],
  "item_count": 1,
  "device_count": 0
}
```

Anulación:

- Solo `completada` → `anulada`; una segunda anulación responde `409`.
- Motivo obligatorio de 5 a 500 caracteres (`422` si no cumple).
- Restaura equipos a `en_stock`, repone stock de productos, crea movimientos
  `devolucion` y eventos `anulacion`, registra `cancelled_by`, `cancelled_at`,
  `cancellation_reason` y audita `cancel_sale`.
- Genera un egreso de caja por la parte en efectivo del pago (si la hubo).

Comprobante:

- `GET /ventas/<id>/comprobante` (HTML, requiere sesión) renderiza
  `backend/templates/receipt.html`.
- Ancho según `TICKET_WIDTH_MM` (58 u 80 mm).
- `?auto=1` dispara la impresión al cargar.
- Responde `Cache-Control: no-store` y valida tienda: otro administrador recibe
  `403`; sin sesión redirige a `/login`.

### 2.11 Mantenimientos

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/maintenance/options` | `maintenance` | `store_id?` | Tienda, técnicos activos, tipos activos y equipos `en_stock` |
| GET | `/api/maintenance` | `maintenance` | `store_id?`, `status?`, `search?`, `overdue?`, `origin?` (`externo`/`interno`/`todos`), `limit?` | Lista de órdenes |
| POST | `/api/maintenance` | `maintenance` (+CSRF) | interna: `store_id`, `device_id`, `technician_id`, `repair_type_id`, `estimated_hours?`, `comment?`, `notes?` · externa: `is_external`, `external_brand`, `external_model`, `external_color?`, `serial_kind`, `external_serial`, `customer_name`, `customer_phone`, `customer_document?`, `customer_charge?`, `payment_method?`, `warranty_intake?`, `add_to_inventory?`, `category_id?`, `sale_price?` | Orden creada (`201`) |
| GET | `/api/maintenance/<id>` | `maintenance` | — | Orden con `events` |
| POST | `/api/maintenance/<id>/return` | `maintenance` (+CSRF) | `cost?`, `notes?`, `customer_charge?`, `payment_method?` | Orden devuelta |
| POST | `/api/maintenance/<id>/cancel` | `maintenance` (+CSRF) | `reason` (5–500) | Orden cancelada |
| POST | `/api/maintenance/<id>/contact` | `maintenance` (+CSRF) | `note` (3–500) | Orden con contacto registrado |
| POST | `/api/maintenance/<id>/postpone` | `maintenance` (+CSRF) | `postponed_until`, `note?` | Orden pospuesta |

Estados: `en_servicio`, `devuelto` y `cancelado`.

Reglas:

- Crear una orden exige un equipo `en_stock` de la misma tienda. El equipo pasa a
  `en_servicio` y sale del stock. `sent_at` es el momento del envío y `due_at` se
  calcula como `sent_at + estimated_hours`; si no se envía `estimated_hours` se
  usa `default_hours` del tipo de reparación.
- El técnico debe estar activo y pertenecer a la tienda; el tipo de reparación
  debe estar activo. Un equipo, técnico o tipo de otra tienda devuelve `403` o
  `422` según corresponda.
- Solo las órdenes `en_servicio` se pueden devolver, cancelar, contactar o
  posponer; en otro estado la API responde `409`.
- Devolver registra `cost` (`>= 0`), `returned_at` y notas; el equipo vuelve a
  `en_stock`. Cancelar exige un motivo de 5 a 500 caracteres, guarda el motivo en
  `notes` y también devuelve el equipo a `en_stock`.
- Contactar guarda `contacted_at` y `contact_note`. Posponer exige una fecha
  futura (`422` si no lo es) y actualiza `postponed_until`; una orden pospuesta
  con fecha futura deja de contar como vencida.
- El listado ordena primero las órdenes `en_servicio` y luego por `due_at`.
  `overdue=true` filtra las vencidas no pospuestas.
- Cada operación crea un `device_event` y una entrada de auditoría. El detalle
  incluye `events`, `overdue`, `hours_overdue`, `can_return` y `can_cancel`.
- **Órdenes externas (equipos que no son del inventario).** No llevan
  `device_id`; `is_external` queda en `true` y se guardan los datos mínimos:
  `external_brand`, `external_model`, `external_color`, `serial_kind`
  (`imei`|`serial`|`codigo`) con `external_serial`, `customer_name`,
  `customer_phone` y `customer_document`. Un `serial_kind = imei` exige 15
  dígitos válidos (Luhn); con `serial` o `codigo` se acepta texto libre. La
  restricción `maintenance_target_chk` del esquema obliga a que una orden
  externa tenga cliente, marca, modelo e identificador, así que `422` si falta
  alguno. `technician_id` y `repair_type_id` siguen siendo obligatorios.
- **Garantía previa de un equipo vendido antes del sistema**
  (`warranty_intake = true`): la orden se marca como garantía y, si además se
  envía `add_to_inventory = true` con `category_id` y `sale_price`, se crea el
  dispositivo en `en_servicio` con `purchase_price = 0` (costo real se registra
  después al devolver) y la orden queda ligada a ese equipo. `added_to_inventory`
  se devuelve en la serialización.
- **Cobro del arreglo.** Al devolver una orden externa, `return` recibe
  `customer_charge` (≥0) y `payment_method`
  (`efectivo`|`transferencia`|`tarjeta`|`mixto`, por defecto `efectivo`). Con
  `customer_charge > 0` y pago en efectivo se crea un `CashMovement` de `ingreso`
  con `reference_type = 'maintenance'`, que entra al cuadre de caja del día y al
  plante; por transferencia o tarjeta se registra el cobro pero **no** mueve la
  caja. La orden guarda `cash_movement_id`.
- **Costo de un arreglo de equipo propio.** `return` con `cost > 0` suma ese
  costo al `purchase_price` del dispositivo (el evento `retorno` deja la
  constancia), para que margen y plante reflejen lo invertido. Un arreglo
  interno no cobra al cliente.
- `GET /api/maintenance?origin=externo` deja solo las órdenes de afuera,
  `origin=interno` solo las del inventario y `todos` (o vacío) no filtra; otro
  valor responde `422` con la clave `origin`.
- La serialización de una orden expone `is_external`, los campos `external_*`,
  `customer_*`, `serial_kind`, `warranty_intake`, `added_to_inventory` y
  `invoice_path = /mantenimientos/<id>/factura`.

Objeto de orden (resumen):

```json
{
  "id": 7,
  "device_id": 3,
  "device": { "id": 3, "imei": "353918130000033", "title": "Samsung Galaxy A15" },
  "store_id": 1,
  "store_name": "Monster Centro",
  "technician_id": 1,
  "technician_name": "Técnico Centro",
  "repair_type_id": 1,
  "repair_type_name": "Cambio de pantalla",
  "estimated_hours": 48,
  "sent_at": "2026-10-27T11:00:00-05:00",
  "due_at": "2026-10-29T11:00:00-05:00",
  "returned_at": null,
  "cost": "0.00",
  "status": "en_servicio",
  "contacted_at": null,
  "contact_note": null,
  "postponed_until": null,
  "overdue": false,
  "hours_overdue": 0,
  "can_return": true,
  "can_cancel": true,
  "is_external": false,
  "warranty_intake": false,
  "added_to_inventory": false,
  "customer_charge": "0.00",
  "payment_method": null,
  "invoice_path": "/mantenimientos/7/factura"
}
```

Factura del arreglo:

- `GET /mantenimientos/<id>/factura` (HTML, requiere sesión) renderiza
  `backend/templates/maintenance_invoice.html` en **A4**: tienda (nombre,
  dirección, teléfono), `Orden #id` con fecha de envío, cliente (nombre, teléfono
  y documento), el equipo (marca/modelo + «Identificador <IMEI>» y serial cuando
  es del inventario; marca/modelo/color + `Serial|IMEI|Código externo` cuando es
  de afuera), la tabla Reparación · Técnico · Ingreso · Entrega · Valor, **Total a
  pagar**, notas, el aviso de garantía previa si aplica y el pie con estado,
  método de pago y línea de firma.
- El total es `customer_charge` en una orden externa y `cost` en una interna,
  formateado con el filtro `cop` (pesos enteros: `$ 120.000`).
- `?auto=1` no existe en esta ruta: la factura se imprime desde el botón
  «Imprimir» del navegador. Acceso por tienda igual que el comprobante (otro
  administrador recibe `403`, sin sesión redirige a `/login`).

### 2.12 Técnicos

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/technicians` | `technicians` | `store_id?`, `include_inactive?`, `search?` | Técnicos con órdenes activas e históricas |
| POST | `/api/technicians` | `technicians` (+CSRF) | `store_id`, `name`, `phone?` | Técnico creado (`201`) |
| PUT | `/api/technicians/<id>` | `technicians` (+CSRF) | `name?`, `phone?`, `is_active?` | Técnico actualizado |
| DELETE | `/api/technicians/<id>` | `technicians` (+CSRF) | — | Borrado lógico |

Reglas:

- El nombre es único por tienda sin distinguir mayúsculas (`409` si se repite).
- Al crear un técnico, el superadministrador debe indicar `store_id`; al listar
  puede omitirlo para ver todas las tiendas. Los demás roles solo operan su
  propia tienda (`403` fuera de alcance).
- Eliminar es lógico: desactiva el técnico y guarda `deleted_at`. No se puede
  eliminar un técnico con órdenes `en_servicio` (`409`).
- La respuesta incluye `active_orders`, `order_count`, `store_name` y
  `store_code`.

### 2.13 Tipos de reparación

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/repair-types` | `repair_types` | `include_inactive?`, `search?` | Catálogo global con conteo de órdenes |
| POST | `/api/repair-types` | `repair_types` (+CSRF) | `name`, `default_hours?`, `description?`, `is_active?` | Tipo creado (`201`) |
| PUT | `/api/repair-types/<id>` | `repair_types` (+CSRF) | `name?`, `default_hours?`, `description?`, `is_active?` | Tipo actualizado |
| DELETE | `/api/repair-types/<id>` | `repair_types` (+CSRF) | — | Borrado lógico |

Reglas:

- El catálogo es global; cualquier tienda lo consulta y el administrador lo
  mantiene.
- `default_hours` va de `0.01` a `999`; si se omite al crear, vale `24`.
- El nombre es único sin distinguir mayúsculas (`409`).
- No se puede eliminar un tipo con órdenes `en_servicio` (`409`). El borrado es
  lógico y desactiva el tipo.

### 2.14 Préstamos

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/loans/options` | `loans` o `loans_request` | `store_id?` | Equipos, productos, tiendas destino, `costs_visible`, `payment_methods`, `max_term_days` y `can_cross_store` |
| GET | `/api/loans/scan` | `loans` o `loans_request` | `code`, `store_id?` | Busca por IMEI, código de barras o SKU un equipo o producto prestable |
| GET | `/api/loans` | `loans` o `loans_request` | `store_id?`, `status?`, `loan_type?`, `search?`, `overdue?`, `limit?` | Lista de préstamos |
| POST | `/api/loans` | `loans` o `loans_request` (+CSRF) | Ver cuerpo abajo | Préstamo creado (`201`) |
| GET | `/api/loans/<id>` | `loans` o `loans_request` | - | Préstamo con ítems y `events` |
| POST | `/api/loans/<id>/confirm` | `loans` (+CSRF) | - | Recepción confirmada |
| POST | `/api/loans/<id>/return` | `loans` (+CSRF) | - | Préstamo devuelto |
| POST | `/api/loans/<id>/pay` | `loans` o `sales` (+CSRF) | `payment_method`, `payment_breakdown?` | Préstamo pagado; devuelve la venta generada |
| POST | `/api/loans/<id>/cancel` | `loans` (+CSRF) | `reason` (5-500) | Préstamo cancelado |

Cuerpo de `POST /api/loans`:

```json
{
  "store_id": 1,
  "loan_type": "persona",
  "person_id": 12,
  "days": 7,
  "items": [
    { "type": "device", "device_id": 3, "unit_price": 1499000 },
    { "type": "product", "catalog_product_id": 4, "quantity": 2, "unit_price": 25000, "notes": "Opcional" }
  ],
  "notes": "Venta a crédito a 7 días"
}
```

Para un traslado entre tiendas se envía `loan_type="entre_tiendas"` y
`destination_store_id`, sin `person_id`, `person`, `days` ni `unit_price`. Para
registrar una persona nueva se envía `person` con los mismos campos de
`/api/people`; si el documento ya existe se reutiliza la persona.

Reglas:

- El vendedor solo puede crear `persona`; si envía `entre_tiendas` recibe `403`.
- `store_id` es la tienda de origen: obligatorio para el superadministrador y
  forzado a la propia para los demás roles.
- `persona` inicia `abierto`. `entre_tiendas` inicia `pendiente_recepcion` y solo
  la tienda destino puede confirmarlo; al confirmar, el equipo cambia a la tienda
  destino y los productos suman stock allí.
- Los equipos deben estar `en_stock` en la tienda de origen y pasan a `prestado`.
  Los productos solo pueden ser `por_cantidad` y descuentan stock de inmediato;
  stock insuficiente devuelve `409`.
- Un préstamo a persona exige `days` (entero de 1 a 365) y un `unit_price`
  mayor que cero para cada ítem. El precio mínimo es el costo de compra; si es
  menor devuelve `422`. El `total` y `due_date` se calculan en el backend.
- Al cobrar un préstamo a persona se crea una venta real con comprobante,
  método de pago, ítems y movimiento de caja; el equipo pasa a `vendido`, el
  préstamo a `pagado` y se guardan `paid_at`, `sale_id` y `payment_method`. El
  stock de productos ya se descontó al crear el préstamo y no se vuelve a mover.
- Solo se cobra un préstamo a persona `abierto`. Un préstamo `pagado` no se
  puede volver a cobrar ni devolver (`409`).
- Solo se devuelve un préstamo `abierto`. La devolución regresa los equipos a la
  tienda de origen en `en_stock` y repone los productos. En un traslado ya
  confirmado, primero descuenta el stock de la tienda destino y luego lo suma al
  origen.
- Solo se cancela un préstamo `pendiente_recepcion`, con motivo de 5 a 500
  caracteres; los ítems vuelven al origen y el estado queda `cancelado`.
- Estados: `pendiente_recepcion`, `abierto`, `pagado`, `devuelto`, `vendido` y
  `cancelado`. `overdue=true` filtra los préstamos a persona con `due_date`
  cumplida y los traslados activos con antigüedad mayor o igual a
  `LOAN_ALERT_DAYS`.
- El origen y el destino pueden consultar el préstamo; una tienda ajena recibe
  `403`. Confirmar desde una tienda que no es el destino también devuelve `403`.
- El vendedor no recibe `unit_cost` en `/api/loans/options` ni en el detalle;
  el administrador y el superadministrador sí.

### 2.15 Alertas

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/alerts/summary` | `alerts` | `store_id?` | `total`, `maintenance`, `loans`, `loan_alert_days`, `generated_at` |
| GET | `/api/alerts` | `alerts` | `store_id?` | Alertas agrupadas en `maintenance[]` y `loans[]` |
| POST | `/api/alerts/state` | `alerts` (+CSRF) | `alert_type`, `alert_key`, `status`, `note?`, `postponed_until?` | Estado guardado |

Tipos y claves:

- `alert_type="mantenimiento"` con `alert_key="maintenance:<id>"`.
- `alert_type="prestamo"` con `alert_key="loan:<id>"`.
- Estados: `pendiente`, `contactado`, `pospuesto` y `resuelto`.

Reglas:

- Se generan alertas de mantenimiento para órdenes `en_servicio` con `due_at`
  vencido y sin aplazamiento futuro.
- Se generan alertas de préstamo para los préstamos a persona con `due_date`
  cumplida y para los traslados entre tiendas activos con antigüedad mayor o
  igual a `LOAN_ALERT_DAYS` (5 días por defecto).
- El estado es **por usuario**: se guarda en `alerts_state` con
  `(user_id, alert_type, alert_key)`. Un usuario puede resolver su alerta sin
  afectar la de los demás.
- Las alertas `resuelto` y las `pospuesto` con fecha futura se ocultan del listado
  y del contador. Si la fecha de aplazamiento ya pasó, vuelven a mostrarse como
  `pendiente`.
- `pospuesto` exige `postponed_until` futuro (`422` si falta o es pasado). Un
  estado inválido devuelve `422`.
- Si el actor tiene `maintenance`, marcar una alerta de mantenimiento como
  `contactado` o `pospuesto` también actualiza `contacted_at`/`contact_note` o
  `postponed_until` de la orden. Un préstamo cerrado no admite `contactado` ni
  `pospuesto` (`409`).
- `store_id` limita las alertas a la tienda indicada; el superadministrador sin
  filtro ve todas. Una alerta de otra tienda devuelve `403` y una clave
  malformada o inexistente devuelve `404`.

Objeto de alerta (resumen):

```json
{
  "alert_type": "prestamo",
  "alert_key": "loan:2",
  "entity_id": 2,
  "title": "Cliente Fase Cuatro",
  "subtitle": "Préstamo a persona · CC 1077777777 · 1 equipo · desde Monster Norte",
  "store_id": 2,
  "store_name": "Monster Norte",
  "due_at": "2026-10-19T11:00:00-05:00",
  "days_open": 8,
  "days_overdue": 3,
  "status": "pendiente",
  "note": null,
  "postponed_until": null,
  "severity": "danger",
  "url": "/prestamos?loan=2",
  "detail": "Abierto hace 8 días (alerta desde 5)"
}
```

### 2.16 Dashboard

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/dashboard` | `dashboard` | `store_id?`, `days?` (1–31, 7 por defecto) | Resumen del día y del mes, tendencia, medios de pago, inventario, operación, alertas, caja, top productos, ventas recientes y bajo mínimo |

Reglas:

- `store_id` se valida con el alcance del actor: el superadministrador puede
  omitirlo (todas las tiendas) o elegir una; el administrador y el vendedor solo
  pueden consultar su tienda (`403` en otra).
- `days` no numérico devuelve `400`; se limita al rango 1–31 y `0` usa 7.
- `sales.cost`, `sales.profit`, `inventory.cost` e `inventory.value` solo se
  calculan para `superadministrador` y `administrador`; para el vendedor son
  `null`.
- `cash` solo se incluye cuando hay tienda seleccionada y el actor tiene
  `cash`; en caso contrario es `null`.

Objeto de respuesta (resumen):

```json
{
  "generated_at": "2026-10-27T10:00:00-05:00",
  "business_date": "2026-10-27",
  "days": 7,
  "store": { "id": 1, "name": "Monster Centro" },
  "scope_label": "Monster Centro",
  "sales": {
    "today_count": 3, "today_total": 1200000.0, "today_cash": 400000.0,
    "month_count": 24, "month_total": 9037000.0, "month_cash": 1107600.0,
    "average_ticket": 376541.67, "cancelled_month": 0,
    "cost": 6311000.0, "profit": 2726000.0
  },
  "trend": [{ "date": "2026-10-21", "label": "21/10", "count": 2, "total": 500000.0 }],
  "payment_methods": [{ "method": "efectivo", "label": "Efectivo", "count": 5, "total": 1107600.0 }],
  "inventory": {
    "devices_total": 24, "devices_in_stock": 14, "devices_in_service": 1,
    "devices_loaned": 2, "devices_sold": 7, "products_units": 60,
    "low_stock": 4, "cost": 72852000.0, "value": 119716000.0
  },
  "maintenance": { "active": 2, "overdue": 1 },
  "loans": { "active": 2, "overdue": 1, "alert_days": 5 },
  "alerts": { "total": 2, "maintenance": 1, "loans": 1 },
  "cash": {
    "is_open": true, "status": "abierta",
    "opening_amount": 200000.0, "expected_cash": 950000.0, "difference": null
  },
  "top_products": [{ "description": "AirPods Pro", "quantity": 2, "total": 1700000.0 }],
  "recent_sales": [{
    "id": 47, "receipt_number": "CEN-000024", "total": 2599000.0,
    "payment_method": "efectivo", "created_at": "2026-10-27T09:30:00-05:00",
    "user_name": "Vendedor Uno", "store_name": "Monster Centro"
  }],
  "low_stock": [{
    "store_name": "Monster Centro", "product_name": "AirPods 1",
    "sku": "AIR-001", "quantity": 1, "min_quantity": 2
  }]
}
```

### 2.17 Caja

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/cash/status` | `cash` **o** `sales` | `store_id?`, `business_date?` | Resumen de lectura para el punto de venta: `store_id`, `store_name`, `business_date`, `is_open`, `is_closed`, `can_open`, `expected_cash` |
| GET | `/api/cash/current` | `cash` | `store_id?`, `business_date?` | Estado de la caja de la fecha (por defecto hoy) |
| GET | `/api/cash/movements` | `cash` | `store_id?`, `date_from?`, `date_to?`, `limit?` (1–500, 300) | Movimientos, incluidos los generados por ventas |
| GET | `/api/cash/closings` | `cash` | `store_id?`, `date_from?`, `date_to?`, `limit?` (1–500, 100) | Historial de cierres |
| GET | `/api/cash/daily-closings` | `cash` **o** `reports` | `store_id?`, `business_date?` (hoy) | `business_date`, `today`, `is_today` y `stores[]` con `status` (`sin_apertura`, `abierta`, `reabierta`, `cerrada`) y las cifras del cierre |
| GET | `/api/cash/closing.pdf` | `cash` **o** `reports` | `store_id`, `business_date?` (hoy) | PDF del cierre; **409** si la caja de esa fecha no está cerrada |
| POST | `/api/cash/open` | `cash` (+CSRF) | `store_id`, `business_date?`, `opening_amount`, `notes?` | Estado de caja — **201** |
| POST | `/api/cash/movements` | `cash` (+CSRF) | `store_id`, `business_date?`, `movement_type`, `concept`, `amount`, `payment_method?` | Estado de caja — **201** |
| POST | `/api/cash/close` | `cash` (+CSRF) | `store_id`, `business_date?`, `counted_cash`, `notes?` | Estado de caja cerrada — **200** |
| POST | `/api/cash/reopen` | `cash` (+CSRF) | `store_id`, `business_date?`, `reason` | Estado de caja reabierta — **200** |

Reglas:

- Una sola apertura y un solo cierre por `(store_id, business_date)`. Abrir una
  fecha ya abierta devuelve `409`; abrir una fecha futura devuelve `422`.
- `movement_type` solo admite `ingreso` o `egreso`; `payment_method` solo
  `efectivo` (por defecto). Concepto de 3 a 200 caracteres y monto mayor que 0.
- Sin apertura, o con la caja cerrada, los movimientos devuelven `409`.
- El cierre guarda una foto de las ventas del día por medio de pago
  (`sales_cash`, `sales_transfer`, `sales_card`, `sales_mixed`, `sales_total`),
  otros ingresos, egresos, efectivo esperado, efectivo contado y diferencia.
- `expected_cash = opening + ingresos en efectivo - egresos en efectivo`, usando
  `cash_movements` (las ventas crean sus movimientos). Si el esperado resulta
  negativo, el cierre devuelve `422`.
- Un cierre `cerrada` solo pasa a `reabierta` con un motivo de 5 a 500
  caracteres; reabrir una caja ya abierta devuelve `409`.
- `date_from > date_to` devuelve `422`; una fecha inválida devuelve `400`.

Objeto de caja (resumen):

```json
{
  "store": { "id": 1, "name": "Monster Centro" },
  "business_date": "2026-10-27",
  "is_today": true,
  "opening": { "id": 3, "opening_amount": 200000.0, "opened_at": "..." },
  "closing": null,
  "is_open": true,
  "can_open": false,
  "can_close": true,
  "can_reopen": false,
  "sales": {
    "count": 3, "total": 1200000.0,
    "cash": 400000.0, "transfer": 500000.0, "card": 300000.0, "mixed": 0.0
  },
  "movements": [{
    "id": 90, "movement_type": "ingreso", "concept": "Venta CEN-000024",
    "amount": 400000.0, "payment_method": "efectivo",
    "reference_type": "sale", "reference_id": 47, "created_at": "..."
  }],
  "totals": {
    "opening": 200000.0, "income": 400000.0, "expenses": 0.0,
    "other_income": 0.0, "expected_cash": 600000.0,
    "counted_cash": null, "difference": null
  },
  "generated_at": "..."
}
```

### 2.18 Reportes

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/reports/sales` | `reports` | `store_id?`, `date_from?`, `date_to?`, `group_by?` (`day`, `payment`, `user`, `product`) | Reporte de ventas |
| GET | `/api/reports/inventory` | `reports` | `store_id?` | Reporte de inventario (productos y resumen con equipos) |
| GET | `/api/reports/purchases` | `reports` | `store_id?`, `date_from?`, `date_to?` | Reporte de compras de usados |
| GET | `/api/reports/maintenance` | `reports` | `store_id?`, `date_from?`, `date_to?` | Reporte de mantenimientos |
| GET | `/api/reports/loans` | `reports` | `store_id?`, `date_from?`, `date_to?` | Reporte de préstamos |
| GET | `/api/reports/cash` | `reports` | `store_id?`, `date_from?`, `date_to?` | Reporte de cierres de caja |
| GET | `/api/reports/export` | `reports` | `report`, `format` (`csv`, `xlsx`), `store_id?`, `date_from?`, `date_to?`, `group_by?` | Archivo adjunto (CSV o XLSX) |

Reglas:

- Rango por defecto: del primer día del mes actual a hoy. Si solo se envía
  `date_to`, el inicio es el primer día de ese mes; si solo se envía
  `date_from`, el fin es hoy.
- Fecha inválida `400`; rango invertido o mayor a 366 días `422`; `group_by`
  inválido `422`.
- El alcance por tienda se valida en el backend: el administrador nunca puede
  consultar otra tienda (`403`); el superadministrador sin `store_id` agrega
  todas.
- En ventas, `total = cash + transfer + card`; `mixed` es un total adicional de
  ventas con pago mixto y **no** se suma otra vez.
- En inventario, el resumen de costo y valor incluye equipos; las filas solo
  cubren productos de catálogo.
- La exportación respeta los mismos filtros y alcance del reporte visible. CSV
  usa UTF-8 con BOM y separador `;`; XLSX se genera con `openpyxl`. La respuesta
  lleva `Content-Disposition: attachment`, `Cache-Control: no-store` y un nombre
  de archivo con el reporte y el rango.

Objeto de reporte (resumen):

```json
{
  "report": "sales",
  "title": "Reporte de ventas",
  "store": { "id": 1, "name": "Monster Centro" },
  "scope_label": "Monster Centro",
  "date_from": "2026-10-01",
  "date_to": "2026-10-27",
  "summary": [
    { "key": "total", "label": "Total vendido", "value": 9037000.0, "format": "money" }
  ],
  "columns": [{ "key": "date", "label": "Fecha", "format": "date" }],
  "rows": [{ "date": "2026-10-27", "count": 3, "total": 1200000.0 }],
  "breakdown": [{ "label": "Efectivo", "value": 1107600.0 }]
}
```

### 2.19 Reparación pendiente y etiquetas inmediatas

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/maintenance/pending-repairs` | `maintenance` | `store_id?` | Lista de equipos `en_stock` con `repair_pending = true` |
| POST | `/api/maintenance/pending-repairs/<device_id>/clear` | `maintenance` | `{}` | Equipo actualizado con `repair_pending = false` |

Reglas:

- `POST /api/purchases/used` acepta `repair_pending` booleano por ítem y lo
  guarda en el dispositivo creado. La respuesta sigue incluyendo
  `label_device_ids` para abrir `/etiquetas?devices=...`.
- `POST /api/inventory/devices` y `PUT /api/inventory/devices/<id>` aceptan
  `repair_pending`. `serialize_device` devuelve siempre el booleano.
- Al crear un dispositivo, `has_debt: true` exige permiso `debts` y crea una
  deuda ligada al equipo. En ese caso `debt_amount` (mayor que cero) y
  `debt_creditor_name` son obligatorios; `debt_due_date` y `debt_notes` son
  opcionales. La respuesta incluye el objeto `debt` creado.
- El listado de pendientes solo incluye equipos en stock; al enviar el equipo a
  servicio desaparece de la lista. Al devolver la orden se limpia el indicador.
  Si la orden se cancela, el equipo conserva la reparación pendiente.
- `clear` valida sesión, permiso, CSRF y tienda. Un equipo fuera de stock
  responde `409`; un equipo de otra tienda responde `403`.
- Los equipos y productos recién creados quedan disponibles de inmediato en
  `/api/labels/candidates`, por lo que la UI puede abrir la etiqueta con
  `?device=<id>` o `?product=<id>` sin esperar recargas.

### 2.20 Configuración de impresión y etiquetas

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/settings/print` | `settings` | `store_id?` | Configuración efectiva y alcance |
| PUT | `/api/settings/print` | `settings` (+CSRF) | `ticket_width_mm?`, `warranty_text?`, `label_size?` | Configuración guardada |

Reglas:

- El `superadministrador` sin `store_id` lee y edita el alcance **global**. Con
  `store_id` edita una tienda concreta. El `administrador` siempre queda atado a
  su propia tienda y recibe `403` si intenta otra.
- Los valores de tienda sobrescriben los globales. Si una tienda no tiene valor
  propio, se usa el global; si tampoco existe, se usa `TICKET_WIDTH_MM` y el
  tamaño por defecto de `json/label_sizes.json`.
- `ticket_width_mm` solo admite `58` u `80`; `label_size` debe existir en
  `json/label_sizes.json`; `warranty_text` admite hasta 1000 caracteres y vacío
  significa “sin garantía”.
- `PUT` exige al menos un campo y registra `update_settings` en `audit_log`.
- Respuesta:

```json
{
  "scope_store_id": null,
  "scope_store_name": "Todas las tiendas",
  "is_global": true,
  "ticket_width_mm": 80,
  "warranty_text": "Garantía de 30 días…",
  "label_size": "50x30",
  "label_sizes": [
    { "code": "50x30", "label": "50 × 30 mm", "width_mm": 50, "height_mm": 30 }
  ],
  "sample_sale_id": 47,
  "defaults": { "ticket_width_mm": 80, "warranty_text": "", "label_size": "50x30" },
  "can_edit_global": true
}
```

- `GET /api/labels/config` devuelve como `default_size` el `label_size` efectivo
  de la tienda, por lo que la pantalla de etiquetas abre con ese tamaño.

### 2.21 Dispositivos por usuario

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/devices` | `devices` | — | Dispositivos del usuario por tipo |
| PUT | `/api/devices/<device_type>` | `devices` (+CSRF) | `display_name`, `connection_type`, `device_key?`, `vendor_id?`, `product_id?`, `serial_number?`, `metadata?`, `connected?`, `tested?` | Dispositivo guardado |
| POST | `/api/devices/<device_type>/tested` | `devices` (+CSRF) | `connected?`, `metadata?` | Dispositivo con fecha de prueba |
| DELETE | `/api/devices/<device_type>` | `devices` (+CSRF) | — | `{ "device_type": "...", "removed": true }` |

Reglas:

- `device_type` solo admite `thermal_printer`, `label_printer` o `scanner`.
- `connection_type` solo admite `usb`, `serial`, `bluetooth`, `system`,
  `keyboard`, `hid` o `manual`.
- La selección es **por usuario**, no por tienda: cada persona trabaja con el
  equipo conectado a su propio navegador. Hay una sola fila por
  `(user_id, device_type)`.
- `display_name` es obligatorio (1–120 caracteres). Si no se envía
  `device_key`, se construye con `connection_type:display_name`.
- `connected=true` actualiza `last_connected_at`; `tested=true` y el `POST`
  de prueba actualizan `last_tested_at`.
- `POST .../tested` responde `404` si el usuario todavía no guardó ese tipo de
  dispositivo.
- `metadata` acepta hasta 30 claves planas; los valores de texto se recortan a
  300 caracteres.
- Cada operación registra `update_user_device`, `test_user_device` o
  `delete_user_device` en `audit_log`.
- Respuesta de `GET`:

```json
{
  "devices": {
    "thermal_printer": null,
    "label_printer": null,
    "scanner": {
      "id": 12,
      "user_id": 4,
      "device_type": "scanner",
      "display_name": "Honeywell 1250g caja 1",
      "connection_type": "keyboard",
      "device_key": "keyboard:keyboard-wedge",
      "vendor_id": null,
      "product_id": null,
      "serial_number": null,
      "metadata": { "detected_by": "keyboard_wedge" },
      "last_connected_at": "2026-10-27T20:53:29-05:00",
      "last_tested_at": "2026-10-27T20:53:29-05:00",
      "created_at": "2026-10-27T20:53:20-05:00",
      "updated_at": "2026-10-27T20:53:29-05:00"
    }
  },
  "device_types": [
    { "code": "thermal_printer", "label": "Impresora térmica" },
    { "code": "label_printer", "label": "Impresora de etiquetas" },
    { "code": "scanner", "label": "Escáner de códigos" }
  ]
}
```

- La detección física ocurre en el navegador (WebUSB, Web Serial, WebHID o
  teclado). El backend solo guarda identidad y estado; no abre puertos ni
  imprime directamente.

### 2.22 Deudas por objeto

Las deudas son **cuentas por pagar**: la tienda debe a un acreedor por un
equipo, un producto o un objeto libre del inventario. Cada deuda conserva su
propio saldo y sus abonos. Solo `superadministrador` y `administrador` tienen
el permiso `debts`; el vendedor recibe `403`.

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/debts` | `debts` | `store_id?`, `search?`, `status?` (`pendiente`, `pagada`, `vencida`), `limit?` | Lista de deudas |
| GET | `/api/debts/summary` | `debts` | `store_id?` | Totales de deuda |
| POST | `/api/debts` | `debts` (+CSRF) | `store_id?`, `device_id?`, `catalog_product_id?`, `description?`, `creditor_person_id?`, `creditor_name?`, `total_amount`, `due_date?`, `notes?`, `purchase_id?`, `initial_payment?`, `initial_payment_method?` | Deuda creada (201) |
| GET | `/api/debts/<id>` | `debts` | — | Deuda con `payments` |
| PUT | `/api/debts/<id>` | `debts` (+CSRF) | `creditor_person_id?`, `creditor_name?`, `description?`, `total_amount?`, `due_date?`, `notes?` | Deuda actualizada |
| DELETE | `/api/debts/<id>` | `debts` (+CSRF) | — | `{ "deleted": true }` |
| POST | `/api/debts/<id>/payments` | `debts` (+CSRF) | `amount`, `payment_method`, `notes?` | Deuda con abonos |
| GET | `/api/debts/pending-devices` | `debts` | `store_id?` | Equipos vendidos con deuda sin definir |
| POST | `/api/debts/pending-devices/<device_id>/define` | `debts` (+CSRF) | cuerpo de deuda (`creditor_name`, `total_amount`, `due_date?`, `notes?`, `initial_payment?`, `initial_payment_method?`) | Deuda creada (`201`); el equipo deja `debt_pending` |
| GET | `/api/debts/closings/summary` | `debts` | `store_id`, `business_date?` (`AAAA-MM-DD`) | Cierre del día de los equipos con deuda |
| GET | `/api/debts/closings` | `debts` | `store_id?`, `limit?` (1-500, 120 por defecto) | Historial de cierres |
| POST | `/api/debts/closings` | `debts` (+CSRF) | `store_id`, `business_date?`, `notes?`, `status?` (`abierta`\|`cuadrada`) | `{ closing, items, calculated }` |

Reglas:

- El objeto se elige con **uno** de estos caminos: `device_id` (dispositivo
  serializado), `catalog_product_id` + `store_id` (producto de catálogo) o
  `description` + `store_id` (objeto libre). No se permiten dispositivo y
  producto a la vez.
- La tienda de una deuda de dispositivo se deriva del equipo; la de un producto
  o un objeto libre se toma del `store_id` enviado. El administrador solo opera
  su tienda; el superadministrador puede elegir cualquier tienda.
- El acreedor se vincula con `creditor_person_id` (persona existente) o con
  `creditor_name` libre. Si se envían ambos, gana la persona vinculada.
- `total_amount` debe ser mayor que cero. `paid_amount` empieza en cero y
  `balance` es una columna generada (`total_amount - paid_amount`).
- `initial_payment` y cada abono aceptan `payment_method` (`efectivo`,
  `transferencia`, `tarjeta`, `mixto`). Un abono en **efectivo** crea un
  `cash_movements` de tipo `egreso` con `reference_type="debt_payment"`;
  los demás métodos no tocan la caja.
- Un abono no puede superar el saldo. El total de la deuda no puede quedar por
  debajo de lo ya abonado.
- `DELETE` solo procede si la deuda **no tiene abonos** y **no nace de una
  compra de usados**; en esos casos responde `409`. La baja es lógica
  (`deleted_at`).
- Cada alta, edición, abono y baja registra `audit_log`; las deudas de
  dispositivo también crean un `device_events` de tipo `otro`.
- Respuesta de una deuda:

```json
{
  "id": 12,
  "store_id": 1,
  "store_name": "Monster Centro",
  "store_code": "CEN",
  "target_type": "device",
  "device_id": 26,
  "device": { "id": 26, "imei": "867751078802022", "brand": "Xiaomi", "model": "Note 14 pro plus", "title": "Xiaomi Note 14 pro plus" },
  "catalog_product_id": null,
  "product": null,
  "purchase_id": null,
  "creditor_person_id": 4,
  "creditor": { "id": 4, "full_name": "Ana Torres", "document_type": "CC", "document_number": "1040404040" },
  "creditor_name": "Ana Torres",
  "description": "Xiaomi Note 14 pro plus · IMEI 867751078802022",
  "total_amount": 500000.0,
  "paid_amount": 150000.0,
  "balance": 350000.0,
  "status": "pendiente",
  "overdue": false,
  "due_date": "2026-12-31",
  "notes": null,
  "created_by": 2,
  "created_by_name": "Andrea Administradora Centro",
  "created_at": "2026-10-31T00:31:00-05:00",
  "updated_at": "2026-10-31T00:32:00-05:00",
  "payment_count": 1,
  "payments": [
    {
      "id": 3,
      "debt_id": 12,
      "store_id": 1,
      "amount": 150000.0,
      "payment_method": "efectivo",
      "notes": "Abono de prueba",
      "cash_movement_id": 11,
      "user_id": 2,
      "user_name": "Andrea Administradora Centro",
      "created_at": "2026-10-31T00:32:00-05:00"
    }
  ]
}
```

- Respuesta de `/api/debts/summary`:

```json
{
  "store_id": 1,
  "debt_count": 3,
  "active_count": 2,
  "paid_count": 1,
  "overdue_count": 1,
  "total_amount": 920000.0,
  "paid_amount": 150000.0,
  "balance": 770000.0
}
```

- `GET /api/purchases/used` y `GET /api/purchases/used/<id>` incluyen
  `debt_total` y `debt_count`, calculados sobre las deudas no eliminadas de la
  compra.

**Cierre aparte de los equipos con deuda** (`debt_closing_service`):

- Los equipos vendidos con deuda **no** entran al cuadre de caja del día ni al
  reporte de ventas cobradas: se administran en su propia pestaña de `/deudas`.
- `GET /api/debts/closings/summary` responde
  `{store_id, store_name, business_date, items[], devices_with_debt,
  devices_without_debt, calculated:{total_amount, paid_amount, pending_amount},
  closing}`. Cada `items[]` trae `sale_item_id`, `sale_id`, `receipt_number`,
  `talonario_number`, `sold_at`, `customer:{name, phone, document_number}`,
  `device:{id, imei, serial_label, brand, model, title, purchase_price,
  sale_price, status}`, `description`, `pending_value` (el `line_total` de la
  línea), `state` y `state_label`.
- `state` es `sin_deuda` (etiqueta «Deuda sin definir») mientras el equipo no
  tenga deuda registrada, `pendiente` («Pendiente de pago») con saldo mayor que
  cero y `pagada` («Pagada») cuando el saldo llega a `0`. Se recalcula en cada
  lectura; no se guarda en la venta.
- `calculated.paid_amount` suma los `debt_payments` **del día** (zona horaria de
  la tienda) de los equipos de esa venta, y `pending_amount` es
  `max(0, total − paid)`.
- `POST /api/debts/closings` toma esos números calculados, escribe o actualiza la
  única fila `debt_closings` de `(store_id, business_date)` —`store_id`,
  `user_id`, `total_amount`, `paid_amount`, `pending_amount`, `notes`,
  `status`, `closed_at`— y audita `close_debt_day`. Sin `store_id` responde
  `422` («El cierre es por tienda»), `business_date` inválido da `400` con la
  clave `business_date` y un `status` distinto de `abierta`/`cuadrada` da `422`.
- `closing` serializado devuelve además `store_name`, `closed_by` (nombre del
  usuario) y las tres cifras en `float`; es `null` cuando todavía no se ha
  cerrado ese día.
- El Excel/reporte de ventas del día lista **todos** los equipos vendidos y
  marca la línea con deuda como `Pendiente (deuda)`, sin método de pago
  asignado.

### 2.23 Garantías

| Método | Ruta | Permiso | Notas |
| --- | --- | --- | --- |
| GET | `/api/warranties` | `warranties` | `store_id`, `search`, `status`, `limit` (1-500). `status=abiertos` agrupa `recibida`, `en_reparacion` y `lista`. |
| GET | `/api/warranties/summary` | `warranties` | Contadores por estado y `difference_charged`. |
| GET | `/api/warranties/lookup` | `warranties` | `?imei=` acepta IMEI o código `TAB-`/`REL-`. `404` si no existe. |
| POST | `/api/warranties` | `warranties` | `201` con el reclamo radicado. |
| GET | `/api/warranties/<id>` | `warranties` | Detalle con `device`, `replacement`, `person` y `ticket_path`. |
| PUT | `/api/warranties/<id>` | `warranties` | Edita `customer_name`, `person_id`, `reported_fault`, `notes`. |
| POST | `/api/warranties/<id>/status` | `warranties` | `{status, notes}`; `status` nunca puede ser `cambiado` ni `anulado`. |
| POST | `/api/warranties/<id>/cancel` | `warranties` | `{reason}` obligatorio. |
| GET | `/api/warranties/<id>/replacement-options` | `warranties` | Lista simple, sin envoltorio de paginación. `409` si el reclamo ya está cerrado. |
| POST | `/api/warranties/<id>/exchange` | `warranties` | `{replacement_device_id, payment_method?, payment_breakdown?, notes?}`. |

Permisos: `superadministrador`, `administrador` y `vendedor`. El vendedor recibe
las respuestas **enmascaradas**: `credit_value` y `exchange_value` en `null` y
sin `purchase_price` en `device`/`replacement`; `difference` siempre llega.

- `POST /api/warranties`:

```json
{
  "device_id": 12,
  "sale_id": 48,
  "customer_name": "Ana Torres",
  "person_id": 4,
  "reported_fault": "No enciende.",
  "notes": "Cliente trae el ticket original.",
  "allow_expired": false,
  "warranty_days": null
}
```

Reglas: el equipo debe estar en `vendido` y haberse vendido aquí en una venta
`completada` (`409` si no); no puede haber otro reclamo abierto para el mismo
equipo (`409`); `reported_fault` es obligatorio con 3 caracteres o más (`422`);
si la cobertura ya venció se requiere `allow_expired=true` y el rol no puede ser
`vendedor` (`409`). `warranty_days` opcional sobrescribe la cobertura de ese
reclamo; si se omite, se toma `settings.warranty_days` y, en su ausencia,
`WARRANTY_DAYS` del `.env`.

- Reclamo serializado (reclamo **12**, centro, con cambio cobrado en efectivo):

```json
{
  "id": 12,
  "store_id": 1,
  "store_name": "Monster Centro",
  "store_code": "CEN",
  "claim_number": "GAR-CEN-000012",
  "sale_id": 48,
  "sale_item_id": 91,
  "sale_receipt_number": "CEN-000029",
  "sale_date": "2026-10-27T01:48:40-05:00",
  "device_id": 12,
  "device": {
    "id": 12,
    "imei": "353918110000045",
    "brand": "Apple",
    "model": "iPhone 12",
    "title": "Apple iPhone 12",
    "status": "en_stock",
    "repair_pending": true,
    "purchase_price": 1100000.0
  },
  "device_serial_label": "IMEI",
  "person_id": 4,
  "person": { "document_type": "CC", "document_number": "1040404040" },
  "customer_name": "Ana Torres",
  "reported_fault": "No enciende.",
  "status": "cambiado",
  "outcome": "cambiado",
  "replacement_device_id": 16,
  "replacement": { "id": 16, "title": "Apple iPhone 13", "status": "vendido", "purchase_price": 2100000.0 },
  "credit_value": 1100000.0,
  "exchange_value": 2100000.0,
  "difference": 1000000.0,
  "payment_method": "efectivo",
  "payment_breakdown": { "efectivo": 1000000.0 },
  "cash_movement_id": 36,
  "warranty_days": 365,
  "warranty_expires_on": "2027-10-27",
  "notes": "Cliente trae el ticket original.",
  "received_at": "2026-11-02T08:29:00-05:00",
  "resolved_at": "2026-11-02T08:31:00-05:00",
  "closed_at": "2026-11-02T08:31:00-05:00",
  "created_by": 6,
  "created_by_name": "QA Garantías",
  "created_at": "2026-11-02T08:29:00-05:00",
  "updated_at": "2026-11-02T08:31:00-05:00",
  "ticket_path": "/garantias/12/ticket"
}
```

`warranty_expires_on` es **fecha sin hora** (`YYYY-MM-DD`). Al pintarla con
`App.formatDateTime` hay que anclarla al mediodía UTC (`texto + 'T12:00:00Z'`),
si no el formato `America/Bogota` la muestra un día antes. `warranties.js`
centraliza eso en `dateText()`.

- `GET /api/warranties/summary`:

```json
{
  "store_id": 1,
  "claim_count": 2,
  "open_count": 0,
  "recibida_count": 0,
  "en_reparacion_count": 0,
  "lista_count": 0,
  "entregado_count": 0,
  "cambiado_count": 1,
  "anulado_count": 1,
  "difference_charged": 1000000.0
}
```

- `GET /api/warranties/lookup?imei=`:

```json
{
  "device_id": 12,
  "imei": "353918110000045",
  "serial_label": "IMEI",
  "title": "Apple iPhone 12",
  "status": "vendido",
  "repair_pending": false,
  "store_id": 1,
  "store_name": "Monster Centro",
  "warranty_days": 365,
  "purchase_price": 1100000.0,
  "sale": { "id": 48, "receipt_number": "CEN-000029", "created_at": "…", "line_total": 1499000.0 },
  "customer_name": "Ana Torres",
  "person_id": 4,
  "sold_on": "2026-10-27",
  "warranty_expires_on": "2027-10-27",
  "days_left": 359,
  "in_warranty": true,
  "reason": "Dentro de vigencia: faltan 359 días para que cierre la cobertura.",
  "open_claim": null,
  "previous_claims": 0
}
```

Si el equipo no está vendido, no tiene venta origen o la garantía venció,
`in_warranty` es `false` y `reason` explica el caso; `open_claim` trae `{id,
claim_number, status, received_at}` cuando ya existe un reclamo abierto.

- `GET /api/warranties/<id>/replacement-options` responde una lista de equipos
  `en_stock` de la tienda del reclamo, excluyendo el recibido y los marcados
  `repair_pending` o `debt_pending`, ordenados por marca y modelo:

```json
[
  {
    "id": 16,
    "imei": "353918100000013",
    "serial_label": "IMEI",
    "title": "Apple iPhone 13",
    "color": "Negro",
    "memory_gb": 128,
    "condition": "usado",
    "status": "en_stock",
    "store_id": 1,
    "purchase_price": 2100000.0,
    "difference": 1000000.0
  }
]
```

`difference = max(0, purchase_price - costo_del_equipo_recibido)`. Para el
vendedor `purchase_price` llega en `null` y `difference` conserva su valor.

- `POST /api/warranties/<id>/exchange` exige `payment_method` cuando la
  diferencia es positiva (`422` en caso contrario) y, si el método es `mixto`,
  un `payment_breakdown` que sume exactamente la diferencia. Con diferencia en
  `0` no se pide pago y no se mueve caja. El pago en efectivo crea un
  `cash_movements` de tipo `ingreso` con `reference_type="warranty_claim"`; la
  id de ese movimiento queda en `cash_movement_id` del reclamo (por eso el
  reclamo debe borrarse antes que su movimiento de caja).

### 2.24 Plante (capital de trabajo) y gastos personales

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/capital/position` | `inventory` | `store_id?`, `capital_type?` (`equipos`\|`accesorios`) | Posición completa del plante |
| POST | `/api/capital/base` | `inventory` (+CSRF) | `store_id?`, `capital_type?`, `base_amount` (≥0), `notes?` (≤500) | Base guardada con `previous_base_amount` |
| GET | `/api/capital/movements` | `inventory` | `store_id?`, `capital_type?`, `limit?` (1-500) | Movimientos del plante |
| POST | `/api/capital/movements` | `inventory` (+CSRF) | `store_id?`, `capital_type?`, `movement_type` (`ingreso`\|`egreso`\|`ajuste`), `amount` (>0), `concept` (≤200) | Movimiento creado (serializado con `signed_amount`) |
| DELETE | `/api/capital/movements/<id>` | `inventory` (+CSRF) | — | `{ id, deleted: true }` |
| GET | `/api/capital/personal-expenses` | autenticado | `store_id?`, `limit?` | Gastos (los propios salvo admin/super) |
| POST | `/api/capital/personal-expenses` | `users.can_personal_expenses` (+CSRF) | `description` (≤200), `observation?` (≤1000), `amount` (>0), `expense_date?`, `capital_type?`, `affects_plante?` | Gasto creado |
| DELETE | `/api/capital/personal-expenses/<id>` | `users.can_personal_expenses` (+CSRF) | — | `{ id, deleted: true }` |

Reglas:

- `capital_type` vale `equipos` (default) o `accesorios`; cualquier otro valor
  responde `422`. El plante de accesorios es **aparte** del de equipos.
- `store_capital` solo guarda la **base** por tienda y tipo; lo demás se deriva
  en cada lectura desde `capital_movements` posteriores a `fixed_at`. Por eso
  `POST /base` se usa cuando ya se cargó el inventario y volver a fijar
  reemplaza la base (devuelve `previous_base_amount`).
- `GET /position` responde `{ base, movements: { sales, sales_cash, gifts,
  gift_units, gift_discount, repairs_charged, repairs_charged_cash,
  repair_costs, manual_income, manual_expense, personal }, current, cash,
  drawer_cash, drawer_open_stores, suggested_base, fixed, partial, stores,
  stores_with_plante, stores_without_plante, stores_detail[], fixed_at,
  fixed_by, notes }`. `current` y `cash` son `null` si ninguna tienda tiene
  plante fijado; `suggested_base = drawer_cash − derived`.
- Fórmula del plante: `equipos = base + ventas + arreglos cobrados − costos de
  arreglo + ingresos manuales − egresos manuales − gastos personales que
  afectan`; `accesorios = base + ventas + obsequios + ingresos manuales −
  egresos manuales − gastos`. Las ventas de equipos con deuda y las transferencias
  no suman efectivo: `sales_cash` y `repairs_charged_cash` usan la fracción de
  `payment_breakdown.efectivo`.
- Los gastos personales los puede **listar** cualquier usuario autenticado
  (admin y superadministrador ven todos; los demás solo los propios, por tienda),
  pero **crearlos** y **borrarlos** exige `users.can_personal_expenses` activada
  (`403` con «Pide al administrador que habilite la opción» si no) y solo se
  puede borrar el gasto propio (`403` en caso contrario). `expense_date` fuera de
  `AAAA-MM-DD` responde `400` con la clave `expense_date`; `amount ≤ 0`, `422`.
- Un gasto con `affects_plante = true` descuenta del plante del `capital_type`
  elegido; con `false` queda registrado como observación sin mover el dinero.

### 2.25 Catálogo de marcas y modelos de portátiles

| Método | Ruta | Permiso | Cuerpo / query | Respuesta |
|---|---|---|---|---|
| GET | `/api/device-catalog/options` | `catalog`, `inventory`, `inventory_view` o `purchases_used` | `kind?` (`laptop` por defecto), `brand?`, `include_inactive?` | `{ kind, brands[], models[], options[] }` |
| POST | `/api/device-catalog/options` | `catalog` (+CSRF) | `kind`, `option_type` (`brand`\|`model`), `name`, `brand?` (obligatorio para `model`) | Opción creada (`201`) |
| PUT | `/api/device-catalog/options/<id>` | `catalog` (+CSRF) | `name?`, `brand?`, `is_active?` | Opción actualizada |
| DELETE | `/api/device-catalog/options/<id>` | `catalog` (+CSRF) | — | `{ id, deleted: true }` (lógico) |

Reglas:

- Cada elemento de la respuesta es
  `{ id, kind, option_type, brand, name, is_active }`; `brands` son las filas
  `option_type = 'brand'`, `models` las `'model'` con su `brand` y `options` la
  lista plana en el orden de la consulta (`option_type`, marca, nombre) — es la
  que pinta la tabla de `/catalogo`.
- `GET` con `brand` devuelve **la fila de esa marca y sus modelos** (no solo los
  modelos), para que el frontend pueda anclar el desglose.
- Marca repetida en el mismo `kind` → `409`; `option_type` inválido, modelo sin
  marca existente o `name` en blanco → `422`.
- `DELETE` es borrado lógico (`is_active = false` + `deleted_at`): la opción
  desaparece del catálogo normal pero sigue visible con `include_inactive=1`.
- El servicio hace `db.flush()` en `update_option` y `delete_option` porque la
  sesión corre con `autoflush=False`; sin él la respuesta de la misma petición
  mostraría los valores viejos.

---

## 3. Pantallas y selectores estables

### 3.0 Identidad visual y capa de tema

- **Marca**: wordmark `MONSTER` con contorno amarillo y un teléfono en lugar de
  la «o». Se reconstruye en HTML/CSS (Poppins 800 autoalojada +
  `-webkit-text-stroke` + SVG en línea); no hay archivo de imagen del logo.
- **Shell**: cada página autenticada incluye
  `<span class="brand-mark">` (insignia de 34×34 con el teléfono) y
  `<span class="brand-text" translate="no">MONSTER<small>POS</small></span>`
  dentro de `.topbar .brand`. `shell.js` no reemplaza este bloque.
- **Paleta**: bisel `#0a0a0b`, papel `#f2f2ee`, amarillo de marca `#f5e400`,
  rojo de acción `#e11d2e`. Los estados usan los tokens de `theme.css`.
- **Tipografía**: Bricolage Grotesque para títulos y cifras; cuerpo del sistema;
  Poppins 800 solo para el wordmark; números tabulares.
- `theme.css` se carga después de `styles.css` (y de `loginplantilla.css` en
  `/login`). No se renombra ningún id ni `data-*`.

### 3.1 Shell compartido (todas las pantallas autenticadas)

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-menu` | botón | Abre/cierra el menú: cajón deslizante en móvil y plegado animado en escritorio. |
| `#sidebar` | aside | Menú lateral; recibe `.is-open` en móvil. |
| `#sidebar-overlay` | div | Fondo del menú móvil, con aparición suave. |
| `#main-nav` | nav | Enlaces con `data-route` y `data-permission`. |
| `#btn-alerts` | botón | Abre alertas (Fase 4). |
| `#alerts-badge` | span | Contador de alertas; se oculta en 0. |
| `#btn-logout` | botón | Cierra sesión con confirmación. |
| `[data-field="user-name"]` | texto | Nombre del usuario. |
| `[data-field="user-role"]` | texto | Rol legible. |
| `[data-field="user-initials"]` | texto | Iniciales del avatar. |
| `[data-field="store-name"]` | texto | Tienda activa o “Todas las tiendas”; se sincroniza con `#page-store` en las pantallas de ventas. |
| `[data-field="role-badge"]` | span | Badge del rol; clases `badge-role badge-<rol>`. |
| `[data-permission]` | varios | Se oculta si el rol no tiene el permiso. |
| `#btn-install-app` | botón | Inyectado por `pwa.js` en `.sidebar-footer`; oculto si la app ya está instalada. |
| `#offline-banner` | div | Inyectado por `pwa.js`; aparece al perder conexión. |
| `#pwa-update` | div | Inyectado cuando hay un service worker nuevo; contiene `#btn-pwa-update`. |
| `#btn-command` | botón | Inyectado por `shell.js` en `.topbar-actions`; abre la paleta de búsqueda. |
| `#cmdk` | div | Inyectado por `shell.js`; paleta de páginas (`Ctrl/Cmd + K` o `/`). |
| `.mobile-nav` | nav | Inyectado por `shell.js`; barra inferior móvil. Sus enlaces respetan `hidden`. |
| `.nav-group` | div | Agrupación visual creada por `shell.js` dentro de `#main-nav`; no reemplaza los enlaces ni sus `data-*`. |

Rutas de navegación estables: `/home`, `/dashboard`, `/catalogo`, `/inventario`,
`/compras-usados`, `/deudas`, `/ventas`, `/ventas/historial`, `/etiquetas`,
`/mantenimientos`, `/tecnicos`, `/prestamos`, `/caja`, `/reportes`, `/tiendas`,
`/usuarios`, `/configuracion`, `/dispositivos`. Atributos estables de navegación:
`data-route="/..."`, `data-permission="..."`.
`data-permission` acepta varios permisos separados por coma y muestra el enlace
si el rol tiene al menos uno. Los vendedores ven `/prestamos` por
`loans_request` y `/dispositivos` por `devices`; `/deudas` queda oculto para
ellos y `/mantenimientos`, `/tecnicos` y `/configuracion` también.

El tema 2026 · «Bisel» es una capa aditiva: `frontend/css/theme.css` se carga
después de `styles.css` (y de `loginplantilla.css` en `/login`) y
`frontend/js/shell.js` después de `app.js` en las pantallas autenticadas.
`shell.js` mueve los enlaces existentes de `#main-nav` a `.nav-group` para
agruparlos, pero conserva cada `data-route`, `data-permission`, el id `#main-nav`
y el estado `.is-active` que pinta `renderShell()`. Ningún id ni atributo
documentado aquí cambia de nombre.

**Móvil (iPhone con isla dinámica).** En `max-width: 899px` la `.topbar` pasa de
`sticky` a `position: fixed; left:0; right:0` con
`height: calc(var(--topbar-h) + env(safe-area-inset-top))` y ese mismo
`padding-top`, de modo que la barra queda **siempre arriba** y por debajo de la
isla; como sale del flujo, `.app-shell` recibe el `padding-top` equivalente — son
un par: cambiar uno sin el otro tapa contenido. La `.sidebar` móvil también
descuenta `env(safe-area-inset-top)` y en escritorio arranca debajo de la barra
(`top: calc(var(--topbar-h) + env(safe-area-inset-top))`). Elementos anclados
(`.pwa-update`, `.pos-side`) usan la misma fórmula.

**Tablas legibles en móvil.** Un contenedor
`<div class="table-wrap is-cards">` se transforma en fichas apiladas debajo de
`760px`: se oculta el `<thead>`, cada `<tr>` es una tarjeta y cada `<td>` imprime
su cabecera con `td[data-label]::before { content: attr(data-label) }`. **Es
contrato:** si una tabla se marca `.is-cards`, las cinco tablas de `/inventario`
(`#stock-tbody`, `#devices-tbody`, `#movements-tbody`, `#capital-movements`,
`#personal-tbody`) generan el atributo en **todas** sus celdas desde el JS; una
celda sin `data-label` queda sin título. Las celdas de importe conservan
`.text-right` (en ficha se alinean a la derecha con su etiqueta a la izquierda) y
las de botones siguen usando `.table-actions`.

### 3.2 `/login`

| Selector | Tipo | Uso |
|---|---|---|
| `#login-form` | form | Envío de credenciales. |
| `#login-email` | input email | Correo. |
| `#login-password` | input password | Contraseña. |
| `#btn-toggle-password` | botón | Mostrar/ocultar contraseña. |
| `#login-error` | div | Error en línea; se oculta con `hidden`. |
| `#btn-login` | botón submit | Ingresar; se deshabilita durante la petición. |
| `[data-demo-email]` | botón | Rellena credenciales de prueba; `data-demo-password`. |

Flujo: valida campos → `POST /api/auth/login` → guarda CSRF → redirige a `/home`.
Si ya hay sesión, `GET /api/auth/me` redirige a `/home`.

### 3.3 `/home`

| Selector | Tipo | Uso |
|---|---|---|
| `#dashboard-user-name` | dd | Nombre. |
| `#dashboard-user-email` | dd | Correo. |
| `#dashboard-user-role` | dd | Rol legible. |
| `#dashboard-store` | dd | Tienda o “Todas las tiendas”. |
| `#dashboard-last-login` | dd | Último acceso. |
| `#dashboard-user-since` | dd | Fecha de creación. |
| `#btn-change-password` | botón | Modal de cambio de contraseña. |
| `#health-status` | span | Badge Conectada / Sin conexión. |
| `#health-database` | span | Motor detectado. |
| `#health-server-time` | span | Hora del servidor. |
| `#health-version` | span | Versión de PostgreSQL (solo el número, p. ej. `16.15`) o mensaje de error, dentro de la franja de estado; el texto completo del motor queda en el `title`. |
| `#btn-health-refresh` | botón | Reintenta `GET /api/health`. |
| `#users-card-help` | p | Texto según rol. |
| `#quick-stores`, `#quick-users` | a | Accesos directos; `#quick-stores` vive en `.quick-grid` y `#quick-users` en la tarjeta de usuarios. |

El inicio se organiza en: encabezado con CTA de venta, franja de estado
(`.status-strip`), accesos rápidos agrupados por área (`.quick-grid` con
`.quick-group-label` para Mostrador, Inventario, Servicio y Administración),
tarjeta de sesión, tarjeta de usuarios y un `<details class="project-state">`
con el estado del proyecto. Los accesos son `.quick-link` con `data-permission`;
`applyPermissions()` los oculta igual que a los enlaces del menú.

### 3.4 `/tiendas` (solo superadministrador)

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-new-store` | botón | Abre modal “Nueva tienda”. |
| `#btn-refresh-stores` | botón | Recarga la lista. |
| `#stores-tbody` | tbody | Filas de tiendas. |
| `#stores-count` | p | Contador. |
| `button[data-action="edit-store"]` | botón | Editar; `data-store-id="<id>"`. |
| `button[data-action="toggle-store"]` | botón | Activar/desactivar. |
| `button[data-action="delete-store"]` | botón | Borrado lógico. |

Ids del modal (creados dinámicamente): `#store-name`, `#store-code`,
`#store-phone`, `#store-address`, `#store-email`, `#store-active`.
El código solo se envía al crear; el backend no permite cambiarlo.

### 3.5 `/usuarios`

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-new-user` | botón | Abre modal “Nuevo usuario”. |
| `#btn-refresh-users` | botón | Recarga la lista. |
| `#filter-store` | select | Filtro por tienda; solo superadministrador. |
| `#filter-role` | select | Filtro por rol; solo superadministrador. |
| `#filter-search` | input search | Nombre o correo, con debounce. |
| `#filter-active` | select | `active` o `all`. |
| `#filter-store-wrap`, `#filter-role-wrap` | div | Se ocultan para administrador. |
| `#users-tbody` | tbody | Filas de usuarios. |
| `#users-count` | p | Contador. |
| `#users-role-notice-text` | span | Explica el alcance del rol. |
| `#users-page-help` | p | Ayuda de la pantalla. |
| `button[data-action="edit-user"]` | botón | Editar; `data-user-id="<id>"`. |
| `button[data-action="reset-user"]` | botón | Restablecer clave. |
| `button[data-action="toggle-user"]` | botón | Activar/desactivar. |
| `button[data-action="delete-user"]` | botón | Borrado lógico. |

Ids del modal: `#user-full-name`, `#user-email`, `#user-password` (solo alta),
`#user-phone`, `#user-role`, `#user-store`, `#user-active` y `#user-personal`
(checkbox «Puede registrar gastos personales (deudas propias que pueden restar
del plante)», que manda `can_personal_expenses`). Está **deshabilitado** cuando
se edita a sí mismo, para que nadie se auto-habilite; el administrador solo puede
marcarlo en los usuarios de su propia tienda y el superadministrador en todos.
Ids del modal de clave: `#reset-new-password`, `#reset-confirm-password`.

### 3.6 Shell de Fase 2 (común a las cuatro pantallas)

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Selector de tienda; visible solo para superadministrador. |
| `[data-store-picker]` | label | Contenedor del selector; se oculta si no es superadministrador. |
| `[data-admin-only]` | varios | Se oculta para vendedores. |
| `[data-permission="catalog" etc.]` | enlaces | Acepta varios permisos separados por coma. |

La tienda elegida se guarda en `sessionStorage` (`monster_store_id`) y se añade
como `store_id` en las consultas. Para roles de tienda siempre es la propia.

### 3.7 `/catalogo`

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-catalog-refresh` | botón | Recarga categorías y productos. |
| `#btn-new-category` | botón | Modal de categoría. |
| `#btn-new-product` | botón | Modal de producto. |
| `#stat-categories`, `#stat-products`, `#stat-low-stock` | strong | Resumen. |
| `#categories-count`, `#products-count` | span | Contadores. |
| `#categories-tbody` | tbody | Categorías; `data-action="edit-category"` / `"delete-category"`. |
| `#products-tbody` | tbody | Productos; `data-action="edit-product"` / `"delete-product"`. |
| `#catalog-search` | input search | Búsqueda con debounce. |
| `#catalog-category-filter` | select | Filtro por categoría. |
| `#catalog-low-stock` | checkbox | Solo stock bajo. |
| `#catalog-include-inactive` | checkbox | Incluir inactivos. |

Ids del modal de categoría: `#cat-name`, `#cat-description`, `#cat-control`,
`#cat-used`, `#cat-battery`, `#cat-memory`, `#cat-active`.
Ids del modal de producto: `#prod-name`, `#prod-brand`, `#prod-category`,
`#prod-sku`, `#prod-barcode`, `#prod-price`, `#prod-cost`, `#prod-initial`
(solo alta), `#prod-min` (solo alta), `#prod-attributes`, `#prod-active`.

**Marcas y modelos de portátiles** (`#laptop-catalog`, `catalog.js` →
`loadLaptops`):

| Selector | Uso |
|---|---|
| `#laptop-catalog` | `<article class="card">` con la tabla; se oculta con `hidden` si la API responde `403` (rol sin permiso `catalog`). |
| `#btn-new-laptop-brand`, `#btn-new-laptop-model` | abren el modal de alta (`POST /api/device-catalog/options` con `option_type = 'brand'` / `'model'`). |
| `#laptop-tbody` | filas con 5 columnas (Tipo · Marca · Modelo · Estado · Acciones); badge `badge-active`/`badge-inactive`. Vacío: `colspan="5"` con el aviso «Sin marcas de portátiles». |
| `button[data-action="edit-laptop"]` | editar nombre/marca/estado (`PUT`), con `data-id`. |
| `button[data-action="add-laptop-model"]` | solo en las filas de marca: abre el modal de modelo con la marca preseleccionada (`data-brand`). |
| `button[data-action="del-laptop"]` | borrado lógico (`DELETE`). |

La tabla pide `?kind=laptop&include_inactive=1` y pinta `options`, así que las
opciones inactivas siguen visibles con su badge (no desaparecen de la
administración). «Nuevo modelo» avisa si todavía no hay ninguna marca.

Ids del modal (`laptopForm()`): `#lp-type` (`brand`/`model`, bloqueado al editar
para no cambiar la naturaleza del registro), `#lp-brand-group` (solo cuando el
tipo es `model`), `#lp-brand` (marcas activas), `#lp-brand-new` (input alterno
para escribir una marca que aún no existe, ≤80), `#lp-name` con su rótulo dinámico
`#lp-name-label` («Marca» o «Modelo», obligatorio, ≤120) y `#lp-active`
(«Disponible para registrar equipos», solo al editar). El `POST`/`PUT` manda
`kind: 'laptop'`, `option_type`, `name`, `brand` y `is_active`.

### 3.8 `/inventario`

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-inventory-refresh` | botón | Recarga todo. |
| `#btn-new-device` | botón | Modal de dispositivo (solo administración). |
| `#scan-input` | input search | Escaneo manual o con lector; Enter dispara la búsqueda. |
| `#btn-scan` | botón | Ejecuta `POST /api/inventory/scan`. |
| `#scan-result` | div | Resultado del escaneo; `hidden` cuando está vacío. |
| `#stat-stock-units`, `#stat-stock-products`, `#stat-low-stock`, `#stat-devices` | strong | Resumen. |
| `#inventory-position` | section | Panel «Posición de teléfonos y cuentas por pagar»; nace con `hidden` y solo lo muestra `loadPosition` (permiso `inventory`). El efectivo de caja **no** está en este panel (la API lo devuelve en `cash`); se ve en `#cap-drawer` del plante. |
| `#pos-phones-cost` + `#pos-phones-hint` | strong/span | Valor total de teléfonos en stock a precio de compra y su conteo. |
| `#pos-phones-paid-cost` + `#pos-phones-paid-hint` | strong/span | Plata propia: teléfonos sin deuda y su costo. |
| `#pos-phones-debt-cost` + `#pos-phones-debt-hint` | strong/span | Teléfonos con deuda (indica cuántos siguen “sin definir”). |
| `#pos-phones-owed` | strong | Saldo real por pagar de esos teléfonos. |
| `#pos-debts-balance` + `#pos-debts-hint` | strong/span | Cuentas por pagar y deudas activas/vencidas. |
| `#tab-btn-stock`, `#tab-btn-devices`, `#tab-btn-movements` | botón | Pestañas; `data-tab`. |
| `#tab-stock`, `#tab-devices`, `#tab-movements` | section | Paneles; `hidden`. |
| `#stock-tbody` | tbody | Filas de stock; acciones `adjust` y `min`. |
| `#devices-tbody` | tbody | Dispositivos; acción `history`. |
| `#movements-tbody` | tbody | Movimientos. |
| `#stock-search`, `#stock-category`, `#stock-low`, `#stock-zero` | filtros | Stock. |
| `#device-search`, `#device-status`, `#device-category` | filtros | Dispositivos. |

Ids del modal de dispositivo: `#dev-category`, `#dev-imei` (rotulado
**IMEI / Código**), `#dev-imei-required`, `#dev-imei-hint`, `#dev-imei-note`,
`#dev-brand`, `#dev-brand-other`, `#dev-model`, `#dev-model-other`,
`#dev-color`, `#dev-color-other`, `#dev-memory`, `#dev-battery`,
`#dev-condition`, `#dev-purchase`, `#dev-has-debt`, `#dev-debt-fields`,
`#dev-debt-amount`, `#dev-debt-creditor`, `#dev-debt-due`, `#dev-sale`,
`#dev-observations`.
Al elegir categoría, `#dev-imei-required` (asterisco) y `#dev-imei-hint`
cambian: teléfono exige 15 dígitos; tablet/reloj avisa que el código se genera
(`TAB-` / `REL-`). Al escribir 15 dígitos o un código, tras 450 ms se consulta
`GET /api/inventory/devices/lookup` y `#dev-imei-note` muestra en verde «se
reactivará al guardar» o en rojo «ya está registrado». El equipo encontrado
rellena categoría, marca, modelo, color, memoria, batería, condición y precio de
venta (no el costo ni la deuda). Los campos `*_other` son los inputs de texto de
las opciones «Otra marca…», «Otro modelo…» y «Otro color…».
Ids del modal de ajuste: `#adj-type`, `#adj-quantity`, `#adj-cost`, `#adj-min`,
`#adj-reason`. Modal de mínimo: `#min-value`.

**Panel de plante** (`#capital-panel`, visible con permiso `inventory`;
`inventory.js` → `loadCapital`):

| Selector | Uso |
|---|---|
| `#capital-title`, `#capital-subtitle` | «Plante de equipos» / «Plante de accesorios» según la pestaña activa. |
| `#capital-tab-equipos`, `#capital-tab-accesorios` | botones con `data-capital-type`; alterna `.is-active` y `aria-selected`; al cambiar recarga posición y movements (cacheados por tipo) y repinta `renderPersonal()`. |
| `#btn-capital-fix`, `#btn-capital-income`, `#btn-capital-expense`, `#btn-capital-personal` | acciones `data-admin-only`; `#btn-capital-personal` abre el modal para registrar un gasto personal que descuenta del plante. Si no hay tienda elegida avisan «El plante se maneja por tienda». |
| `#capital-warning` | `<p class="form-hint" hidden>` con el aviso de «sin plante fijado» o de tiendas sin fijar. |
| `#cap-stock-cost` + `#cap-stock-hint` | Costo de compra en stock (suma automática de equipos en stock o stock × costo en accesorios). |
| `#cap-admin-extra` + `#cap-admin-hint` | Capital adicional del administrador (efectivo real disponible en plante: base fijada + ventas + ingresos − deducciones y gastos). |
| `#cap-total-plante` + `#cap-total-hint` | Total plante (costo en stock + capital adicional admin). |
| `#cap-sales-card`, `#cap-sales-label`, `#cap-sales-val`, `#cap-sales-hint` | Ventas del plante en verde `text-success` (equipos o accesorios vendidos que suman al capital adicional). |
| `#cap-deduction-1-card`, `#cap-deduction-1-label`, `#cap-deduction-1-val`, `#cap-deduction-1-hint` | Deducción 1 (Compras de usados en equipos / Compras ingresadas en accesorios). |
| `#cap-deduction-2-card`, `#cap-deduction-2-label`, `#cap-deduction-2-val`, `#cap-deduction-2-hint` | Deducción 2 (Costos de garantías en equipos / Ganancia de obsequios en accesorios). |
| `#cap-deduction-3-card`, `#cap-deduction-3-label`, `#cap-deduction-3-val`, `#cap-deduction-3-hint` | Deducción 3 (Dispositivos ingresados en equipos / Reembolso obsequios en accesorios). |
| `#cap-personal-card`, `#cap-personal-val`, `#cap-personal-hint` | Deducción por gastos personales registrados que descuentan del capital adicional. |
*(Nota: la métrica «Plante corriente» fue eliminada por completo por requerimiento de negocio para unificar el control de liquidez en Capital Adicional).*
| `#capital-movements-wrap` / `#capital-movements` | tabla `.table-wrap.is-cards` de ajustes con `data-action="del-movement"` (solo admin); `hidden` si no hay filas. |

Modales: fijar base `#cap-fix-amount` (número ≥ 0, obligatorio) y
`#cap-fix-notes` (≤ 500); ajuste manual `#cap-mv-amount` (> 0) y
`#cap-mv-concept` (≤ 200, obligatorio). El ajuste aclara en su hint que
**no mueve la caja**, solo el capital.

**Gastos personales** (`#personal-panel`, accesible para administradores o
usuarios con `can_personal_expenses`): `#btn-personal-add` y `#btn-capital-personal`
abren el modal con `#per-description` (≤200), `#per-observation` (≤1000), `#per-amount` (>0),
`#per-date` (`<input type="date">`) y el checkbox `#per-affects` rotulado
«Descuenta del plante de `<tipo activo>`» (marcado por defecto). `#btn-personal-reports-link`
enlaza directamente a `/reportes?tab=personal`. La tabla es
`.table-wrap.is-cards` con `#personal-tbody` (columnas Fecha · Descripción ·
Observación · Plante · Valor · Acciones, con `data-label` en cada celda y el
valor en rojo cuando afecta el plante) y botones
`data-action="del-personal"`. Las filas se filtran por el `capital_type` de la
pestaña activa.

**Ficha técnica de portátiles en el modal de dispositivo:** el grupo
`#dev-specs` (`<div class="span-2" id="dev-specs" hidden>`, con su
`.form-grid` interna) solo se muestra cuando la categoría elegida es
`kind = laptop` (`deviceFormKind()` + `syncSpecsMode()`). Campos e ids:
`#dev-serial-number` (serial del fabricante, ≤120), `#dev-processor` (≤120),
`#dev-ram` (1-4096), `#dev-storage` (1-100000) y `#dev-screen` (0.1-40, paso
0.1), que `readSpecs()` mapea a `serial_number`, `processor`, `ram_gb`,
`storage_gb` y `screen_inches`; `fillSpecs()` los rellena al editar. El grupo
solo se envía si está visible, así que un teléfono nunca manda ficha técnica. En
portátil el campo de identificador se rotula **Código**
(`DeviceCatalog.serialLabel`) y el hint del grupo aclara que el código `LAP-` es
generado mientras el serial real va en su campo. La marca y el modelo del
portátil vienen del catálogo dinámico, bajado una sola vez por
`ensureLaptopCatalog()` (`?kind=laptop`, guardado con
`DeviceCatalog.setDynamicCatalog` y un flag `tried` para no repetir la petición;
si falla, se pueden escribir a mano).

En `/compras-usados`, donde las filas de equipo se generan dinámicamente y no
tienen ids estables, la misma ficha usa el convenio de atributos: el bloque es
`<div class="form-group span-2" data-specs-group hidden>` y cada campo se
identifica con `data-field="serial_number|processor|ram_gb|storage_gb|screen_inches"`
(se oculta/muestra por la categoría de la fila y se lee con `value()`).

### 3.9 `/compras-usados`

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-purchases-refresh` | botón | Recarga historial. |
| `#btn-new-purchase` | botón | Muestra el panel de compra. |
| `#purchase-panel` | section | Panel del formulario; `hidden`. |
| `#stat-used-count`, `#stat-used-devices`, `#stat-used-total` | strong | Resumen. |
| `#person-search` | input search | Busca personas. |
| `#person-results` | div | Resultados; `data-person-id`. |
| `#selected-person` | div | Persona elegida; botón `#btn-change-person`. |
| `#btn-new-person` | botón | Modal de persona. |
| `#btn-add-item` | botón | Añade un equipo. |
| `#purchase-items` | div | Contenedor de `.purchase-item`; `data-remove-item`. |
| `#purchase-payment` | select | `efectivo`, `transferencia`, `tarjeta`, `mixto`. |
| `#purchase-notes` | input text | Notas generales. |
| `#purchase-total` | strong | Total calculado en vivo. |
| `#purchase-debt-hint`, `#purchase-debt-total` | span / strong | Deuda total de la compra; se muestra solo si hay deuda. |
| `#btn-save-purchase` | botón | Guarda la compra. |
| `#btn-cancel-purchase`, `#btn-cancel-purchase-top` | botón | Oculta el panel. |
| `#purchase-search` | input search | Historial por persona, documento o IMEI. |
| `#purchases-tbody` | tbody | Compras; acciones `view` y `labels`. |

Cada `.purchase-item` usa `data-field="category_id|imei|brand|brand_other|model|model_other|color|color_other|memory_gb|battery_percent|condition|purchase_price|sale_price|debt_amount|repair_pending|observations"`.
El campo se rotula **IMEI / Código** y lleva `data-imei-required` (asterisco),
`data-imei-hint` (ayuda según categoría) y `data-imei-note` (resultado del
lookup). `data-imei-hint` y `data-imei-required` cambian al elegir categoría:
teléfono exige 15 dígitos; tablet/reloj avisa «Opcional… se generará un código
TAB/REL». `data-imei-note` muestra en verde «se reactivará al guardar» o en rojo
«ya está registrado». Al escribir 15 dígitos o un código `TAB-`/`REL-`, tras
450 ms se consulta `GET /api/inventory/devices/lookup` y se rellenan marca,
modelo, color, memoria, batería, condición y precio de venta (no el costo ni la
deuda). El campo `imei` se envía como `null` cuando la categoría permite código
interno y el usuario lo deja vacío.
El campo `debt_amount` solo se pinta para `administrador` y `superadministrador`;
en vendedores no existe en el DOM. Representa la parte del costo que queda
pendiente con el vendedor y no puede superar `purchase_price`. Al guardar, el
backend crea una deuda por equipo y reduce el egreso de caja en efectivo a
`total - debt_total`.
Ids del modal de persona: `#person-doc-type`, `#person-document`,
`#person-first-name`, `#person-last-name`, `#person-phone`, `#person-email`,
`#person-address`, `#person-notes`.

### 3.10 `/etiquetas`

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-labels-refresh` | botón | Recarga configuración y candidatos. |
| `#btn-print-labels` | botón | Registra y abre el diálogo de impresión. |
| `#label-kind` | select | `device`, `product` o `all`. |
| `#label-search` | input search | Búsqueda con debounce. |
| `#label-size` | select | Tamaños desde `json/label_sizes.json`. |
| `#label-copies` | input number | Copias por etiqueta (1–100). |
| `#label-candidates` | div | Lista `.candidate-item` con checkbox `data-key`. |
| `#label-selected-count`, `#label-candidates-hint` | span/p | Contadores y ayuda. |
| `#btn-select-all`, `#btn-clear-selection` | botón | Selección masiva. |
| `#label-preview` | div | Vista previa de las etiquetas. |
| `#label-preview-hint`, `#label-print-note` | p | Texto de ayuda. |
| `#print-area` | div | Contenedor exclusivo de impresión; se llena antes de `window.print()`. |

Parámetros de URL soportados: `?device=<id>`, `?devices=<id,id>`,
`?product=<id>`, `?products=<id,id>`. Se preseleccionan si están entre los
candidatos de la tienda activa.

### 3.11 `/ventas` (punto de venta)

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda de trabajo; sin opción “Todas las tiendas”. |
| `#btn-sales-refresh` | botón | Recarga catálogo y equipos de la tienda. |
| `#pos-scan` | input | Lector de IMEI/código; Enter agrega el ítem. |
| `#btn-pos-scan` | botón | Agrega el código escrito. |
| `#pos-search` | input search | Filtra por marca, modelo, nombre, SKU o código. |
| `[data-pos-tab]` | botón | Pestañas `all`, `device`, `product`. |
| `#pos-results` | div | Lista de resultados; cada uno es `.pos-item` con `data-kind` y `data-id`. |
| `#pos-available`, `#pos-store-label` | span/p | Totales disponibles y tienda. |
| `#cart-items` | div | Carrito; filas `.cart-item` con `data-key`. |
| `[data-cart-action]` | botón/input | `plus`, `minus`, `remove`, `price` (solo equipo), `discount` (por artículo) y `gift` (checkbox «Obsequio», solo accesorio) sobre `data-key`. |
| `.cart-gift-field` | label | Casilla de obsequio; solo se pinta en filas `kind === 'product'`. |
| `[data-line-total]` | span | Total de la línea; `updateTotals` lo reescribe con `data-key="<key>"`. |
| `#cart-count`, `#cart-subtotal`, `#cart-discount-total`, `#cart-gift-row`, `#cart-gift-total`, `#cart-total` | span/strong/div | Contadores, subtotal, suma de descuentos, fila «Obsequios descontados» (oculta si no hay obsequios), su valor y el total a cobrar. |
| `#cart-payment`, `#cart-notes` | select/input | Método de pago y notas. |
| `#cart-talonario` | input text | Número de la libreta de comprobantes; `required` solo si el carrito tiene equipos, `maxlength="30"`. |
| `#talonario-hint` | p | Texto que explica si el talonario es obligatorio u opcional según el carrito. |
| `#mixed-panel` | div | Panel de pago mixto/transferencias; se muestra con `mixto` o `transferencia`. |
| `#mixed-help` | p | Texto del panel: «Reparte el total entre dos o más métodos…» o «Registra una o varias transferencias…». |
| `#mixed-cash-group`, `#mixed-card-group` | div | Envoltorios de efectivo/tarjeta; se ocultan cuando el método es `transferencia` puro. |
| `#mixed-cash`, `#mixed-card` | input number | Reparto del pago mixto (`data-mixed`). |
| `#btn-add-transfer` | botón | Añade una fila `.transfer-row` nueva dentro de `#transfer-rows`. |
| `#transfer-rows` | div | Contenedor de las transferencias (`form-grid`). |
| `.transfer-row [data-transfer]` | input number | Cada transferencia; también lleva `data-mixed`. Su `<label>` muestra `Transferencia` (una) o `Transferencia N` (varias). |
| `.transfer-row [data-transfer-remove]` | botón | Quita esa transferencia; está oculto mientras quede una sola fila. |
| `#mixed-sum`, `#mixed-hint` | strong/span | Suma del desglose y validación (`text-success`/`text-danger`). |
| `#cash-warning` | p | Aviso rojo de caja cerrada; con texto visible se deshabilita `#btn-checkout`. |
| `#buyer-selected` | div | Cliente elegido o texto de ayuda. |
| `#buyer-search`, `#buyer-results` | input/div | Búsqueda y resultados; cada resultado lleva `data-buyer-id`. |
| `#btn-new-buyer` | botón | Modal para registrar cliente. |
| `#pos-total` | strong | Total a cobrar. |
| `#btn-clear-cart`, `#btn-checkout` | botón | Limpiar la venta o cobrar. |

Flujo: al cargar se resuelve la tienda (`initStorePicker` con
`{ allowAll: false }`), se llama `loadCashStatus()` (GET `/api/cash/status`), se
consulta `/api/sales/options` y se enfoca el lector. Cada fila del carrito permite
editar su precio (solo equipos) y su descuento; el descuento se ajusta al valor
del artículo al salir del campo y el cobro se bloquea si alguna línea queda
inválida. Al cobrar: valida tienda, carrito, descuentos por línea, cliente para
equipos, **número de talonario para equipos**, obsequios y pago mixto →
`POST /api/sales` → modal con el comprobante → opción de abrir
`receipt_path?auto=1` o descargar `invoice_path`. `renderCart` llama
`syncTalonarioField`, que pone `required` y el texto de ayuda según si hay
equipos; `clearCart` limpia el campo; el envío normaliza el valor a mayúsculas sin
espacios y manda `null` si queda vacío.

**Obsequios (punto 6).** Marcar `gift` en un accesorio lo saca de
`chargeableCents()` y lo suma a `giftCents()`: el total es
`chargeableCents() − giftCents()` y `#cart-gift-row` muestra el valor descontado.
El ítem viaja con `is_gift: true`; en base de datos queda con su `unit_price` y
`quantity` reales, `line_total = 0`, `discount = line_gross` y `gift_value` con el
valor del obsequio, y ese `gift_value` se prorratea entre las líneas de equipo
(aumenta su `discount`, baja su `line_total` y su `unit_price` guardado). `sale.gift_total`
acumula el total obsequiado. `checkout` lo frena antes de enviar si hay obsequios
sin ningún equipo en el carrito («Falta el equipo») o si el valor de los obsequios
supera la suma de las líneas de equipo («Obsequio muy costoso»); el backend
responde `422` en los mismos casos y si se marca `is_gift` en un equipo.

**Transferencias múltiples (punto 8).** Con `mixto` o `transferencia` se usa el
mismo panel; `transferencia` oculta efectivo/tarjeta y deja solo las filas de
`#transfer-rows` (`resetMixed` siempre pinta una). `#btn-add-transfer` agrega
filas y `renumberTransfers` renombra los labels y muestra el botón «Quitar» a
partir de la segunda. `mixedParts()` arma las claves del desglose: **una sola**
transferencia se envía como `transferencia`; **varias** como `transferencia_1`,
`transferencia_2`, … en el orden del DOM. `mixto` exige al menos dos métodos entre
efectivo/tarjeta/transferencias y el desglose debe sumar el total exacto
(`#mixed-hint` en rojo lo dice; `buildPayment` revalida antes de enviar).

**Caja cerrada (punto 10).** `loadCashStatus()` oculta `#cash-warning` y habilita
`#btn-checkout` solo si `/api/cash/status` responde `is_open: true` para la tienda
activa; si está cerrada escribe «La caja de <tienda> está cerrada. Abre la caja
del día antes de cobrar.» y deshabilita el botón. Se recarga en el arranque y en
cada cambio de tienda. Si aun así el servidor rechaza la venta, `POST /api/sales`
devuelve `409` y `App.showError` muestra el motivo; un fallo de red no bloquea el
botón.

### 3.12 `/ventas/historial`

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda o “Todas las tiendas” (solo superadministrador). |
| `#btn-history-refresh` | botón | Recarga el historial. |
| `#stat-sales-count`, `#stat-sales-total`, `#stat-sales-average`, `#stat-sales-cancelled` | strong | Estadísticas de la lista filtrada. |
| `#sales-count` | span | Contador del encabezado. |
| `#history-search` | input search | Comprobante, talonario, cliente, cédula o IMEI. |
| `#history-status`, `#history-payment` | select | Estado y método de pago. |
| `#history-from`, `#history-to` | input date | Rango; por defecto últimos 30 días. |
| `#btn-history-clear` | botón | Limpia todos los filtros, incluidas las fechas. |
| `#sales-tbody` | tbody | Filas de ventas. |
| `[data-action="view"]`, `[data-action="cancel"]` | botón | Detalle o anulación (`data-id`). |
| `#sales-tbody a[href]` | enlace | Abre el comprobante en otra pestaña. |

La tabla se desplaza dentro de `.table-wrap` en móvil. La columna de comprobante
muestra el número, el `#id` y, si existe, `Tal. <talonario_number>`. El detalle
usa SweetAlert2 con la tabla de ítems y una fila **Talonario** (`—` cuando está
vacío); la anulación pide un motivo de 5 a 500 caracteres.

### 3.13 `/ventas/<id>/comprobante`

| Selector | Tipo | Uso |
|---|---|---|
| `.ticket` | article | Comprobante imprimible; ancho 58 u 80 mm. |
| `#btn-print-receipt` | botón | `window.print()`. |
| `#btn-close-receipt` | botón | `window.close()`. |
| `.width-switch` | div | Grupo de ancho con `role="group"`. |
| `[data-ticket-width="58"]`, `[data-ticket-width="80"]` | botón | Recarga el comprobante con `?width=58` u `?width=80`; el activo lleva `.is-active` y `aria-pressed="true"`. |

`?auto=1` lanza la impresión 350 ms después de cargar. `?width=58|80` fuerza el
ancho para esa impresión sin cambiar la configuración guardada. La pantalla no
incluye el shell de la app: solo el ticket y los botones (ocultos al imprimir).
La cabecera imprime Fecha, Pedido y, cuando existe, **Talonario** antes de
Cajero/Tienda/Pago. La garantía configurada se imprime al final del ticket.

### 3.14 `/mantenimientos`

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda de trabajo; obligatoria, sin “Todas las tiendas”. |
| `#btn-maintenance-refresh` | botón | Recarga las órdenes. |
| `#btn-new-maintenance` | botón | Modal “Nuevo mantenimiento”. |
| `#stat-maintenance-active`, `#stat-maintenance-overdue`, `#stat-maintenance-returned`, `#stat-maintenance-cost` | strong | Resumen. |
| `#maintenance-count` | span | Contador de órdenes. |
| `#maintenance-search` | input search | Equipo, IMEI, técnico, reparación o notas. |
| `#maintenance-status` | select | `en_servicio`, `devuelto`, `cancelado` o todos. |
| `#maintenance-origin` | select | `externo` («De afuera»), `interno` («Del inventario») o vacío (todos). |
| `#maintenance-overdue` | select | `true` para solo vencidas. |
| `#btn-maintenance-clear` | botón | Limpia los cuatro filtros (incluye `#maintenance-origin`). |
| `#maintenance-tbody` | tbody | Filas; `data-action="view|contact|return|cancel|invoice"` con `data-id`. |
| `button[data-order-action]` | botón | Acciones del detalle: `contact`, `postpone`, `return`, `cancel`, `invoice`. |
| `#order-device`, `#order-stock-group` | select/div | Equipo del inventario; el envoltorio se oculta al marcar «de afuera». |
| `#order-external` | checkbox | «El equipo es de afuera (no está en el inventario)». Se marca solo si la tienda no tiene equipos en stock (y queda **deshabilitado**) o si el modal se abre con `?nuevo=1`. |
| `#order-external-fields` | div | Bloque de datos mínimos; visible solo con `#order-external`. |
| `#order-external-brand`, `#order-external-model`, `#order-external-color` | input | Marca y modelo obligatorios (≥2 caracteres); color opcional. |
| `#order-serial-kind` | select | `imei` / `serial` / `codigo`. Se pone en `codigo` si el IMEI precargado no tiene 15 dígitos. |
| `#order-external-serial` | input | IMEI o serial (≥3 caracteres); precarga `?imei=`. |
| `#order-customer-name`, `#order-customer-phone`, `#order-customer-document` | input | Nombre (≥2) y teléfono (≥3) obligatorios; documento opcional. |
| `#order-warranty` | checkbox | «Viene por garantía de una venta previa al sistema»; manda `warranty_intake`. |
| `#order-warranty-fields` | div | Solo con `#order-warranty`: `#order-add-inventory` (checkbox), `#order-category` (select) y `#order-sale-price` (number). |
| `#order-technician`, `#order-repair`, `#order-hours` | select/input | Técnico, tipo de reparación y horas estimadas (> 0). Cambiar `#order-repair` copia su `data-hours` en `#order-hours`. |
| `#order-comment`, `#order-notes` | textarea | Comentario de envío y notas. |
| `#order-postpone-date`, `#order-postpone-note` | input/textarea | Aplazamiento. |
| `#order-return-cost`, `#order-return-notes` | input/textarea | Devolución con costo del técnico. |
| `#order-return-charge`, `#order-return-payment` | input/select | **Solo en equipos de afuera**: cobro al cliente (≥ 0) y forma de pago (`efectivo`, `transferencia`, `tarjeta`). |

El modal de detalle pinta filas distintas según el origen: en externo muestra
«Origen: Equipo de afuera (no está en inventario)», cliente, teléfono, documento,
color, el identificador con la etiqueta del `serial_kind` elegido, cobro al
cliente y forma de pago; en interno, estado del equipo, condición, color, memoria
y batería. Si `warranty_intake` es cierto añade «Garantía previa» (con «ya está
en el inventario» cuando `added_to_inventory`). El historial y el contacto usan un
textarea de SweetAlert2 sin id fijo.

La lista marca las filas externas con el badge **Externo**, muestra nombre y
teléfono del cliente debajo del identificador y, en la columna de importe, el
cobro al cliente en grande con «Técnico <costo>» debajo. `Factura`
(`data-action="invoice"`, y `Imprimir factura` en el detalle) solo aparece en
órdenes externas no canceladas y abre `order.invoice_path` en otra pestaña; el
botón no se oculta por permisos, la ruta `/maintenance-orders/<id>/invoice`
verifica la sesión y la tienda en el servidor.

Validación del alta externa: si faltan datos mínimos el `preConfirm` muestra
«Faltan datos mínimos: la marca, el modelo, el IMEI o serial, el nombre del
cliente, el teléfono del cliente.» con lo que efectivamente falte, y no envía nada.
Si `add_to_inventory` está marcado sin categoría, pide «Selecciona la categoría
del equipo para agregarlo al inventario.».

URLs de entrada: `?order=<id>` abre el detalle de esa orden al cargar;
`?nuevo=1` abre el modal ya en modo externo y `?imei=<texto>` lo precarga en
`#order-external-serial`. `/garantias` usa `/mantenimientos?nuevo=1&imei=<código>`
cuando el código buscado no corresponde a un equipo del inventario, para registrar
la garantía de una venta previa al sistema.

### 3.15 `/tecnicos`

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda de trabajo; obligatoria. |
| `#btn-technicians-refresh` | botón | Recarga técnicos y tipos. |
| `#btn-new-technician` | botón | Modal “Nuevo técnico”. |
| `#stat-tech-active`, `#stat-tech-orders`, `#stat-repair-types` | strong | Resumen. |
| `#technician-tabs` | div | Pestañas; botones `data-tab="technicians|repairs"`. |
| `#panel-technicians`, `#panel-repairs` | section | Paneles; el inactivo lleva `hidden`. |
| `#technicians-count`, `#repair-types-count` | span | Contadores. |
| `#technician-search`, `#technician-active` | input/select | Búsqueda y estado del técnico. |
| `#btn-technician-clear` | botón | Limpia filtros de técnicos. |
| `#technicians-tbody` | tbody | Filas; `data-tech-action="edit|toggle|delete"` con `data-id`. |
| `#repair-search`, `#repair-active` | input/select | Búsqueda y estado del tipo. |
| `#btn-repair-clear` | botón | Limpia filtros de reparaciones. |
| `#btn-new-repair-type` | botón | Modal “Nuevo tipo”. |
| `#repair-types-tbody` | tbody | Filas; `data-repair-action="edit|delete"` con `data-id`. |
| `#tech-name`, `#tech-phone`, `#tech-active` | input | Modal de técnico. |
| `#repair-name`, `#repair-hours`, `#repair-description`, `#repair-type-active` | input/textarea | Modal de tipo de reparación. |

### 3.16 `/prestamos`

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda de trabajo; el superadministrador puede elegir “Todas las tiendas”. |
| `#btn-loans-refresh` | botón | Recarga los préstamos. |
| `#btn-new-loan` | botón | Modal “Nuevo préstamo”. |
| `#stat-loans-open`, `#stat-loans-collect`, `#stat-loans-overdue`, `#stat-loans-paid` | strong | Resumen: abiertos, total por cobrar, vencidos y pagados. |
| `#stat-loans-days` | span | Texto de vencimiento. |
| `#loans-count` | span | Contador de préstamos. |
| `#loan-search` | input search | Persona, cédula, IMEI, SKU o tienda. |
| `#loan-status`, `#loan-type`, `#loan-overdue` | select | Filtros. |
| `#btn-loans-clear` | botón | Limpia los filtros. |
| `#loans-tbody` | tbody | Filas; `data-action="view|confirm|pay|return|cancel"` con `data-id`. |
| `button[data-loan-action]` | botón | Acciones del detalle: `confirm`, `pay`, `return`, `cancel`. |
| `#loan-type-select` | select | `persona` o `entre_tiendas`; deshabilitado para vendedores. |
| `#loan-destination-wrap`, `#loan-destination` | div/select | Tienda destino; oculto para vendedores. |
| `#loan-term-wrap`, `#loan-term-days` | div/input | Plazo de pago en días (1-365) para préstamos a persona. |
| `#loan-person-wrap`, `#loan-selected-person` | div | Búsqueda y persona elegida. |
| `#loan-person-search-wrap`, `#loan-person-search`, `#loan-person-results` | div/input/div | Buscar persona; resultados con `data-person-id`. |
| `#loan-person-fields`, `#loan-person-doc-type`, `#loan-person-document`, `#loan-person-first`, `#loan-person-last`, `#loan-person-phone` | div/input | Alta de persona nueva. |
| `#loan-device-select`, `#btn-add-device` | select/botón | Agregar equipo por IMEI. |
| `#loan-scan`, `#btn-loan-scan` | input/botón | Lector de IMEI/código de barras/SKU; Enter o botón agrega el ítem. |
| `#loan-scan-feedback` | span | Confirma el ítem agregado o muestra el error sin cerrar el modal. |
| `#loan-product-select`, `#loan-product-qty`, `#btn-add-product` | select/input/botón | Agregar producto por cantidad. |
| `#loan-draft-items` | div | Ítems agregados; `data-remove-item`, `data-margin`, `data-price-input`, `data-margin-input`. |
| `#loan-total-preview` | div | Total a cobrar calculado. |
| `#loan-pay-method`, `#loan-pay-cash`, `#loan-pay-transfer`, `#loan-pay-card`, `#loan-pay-sum` | select/input/strong | Modal de cobro y desglose mixto. |
| `[data-change-person]` | botón | Quita la persona elegida. |
| `#loan-notes` | textarea | Notas del préstamo. |

La URL `?loan=<id>` abre el detalle de ese préstamo. El modal de detalle muestra
ítems, precios, plazo, vencimiento, total, comprobante y el historial de eventos.
Al crear un préstamo, el campo `#loan-scan` permite escanear el IMEI, código de
barras o SKU y agrega el ítem al borrador sin usar las listas. El resultado se
confirma en `#loan-scan-feedback`; si el código no existe, el ítem no está
disponible o ya fue agregado, el aviso aparece ahí mismo sin cerrar el modal y el
foco vuelve al lector.
El vendedor no ve la opción "Entre tiendas", el selector de tienda destino, los
costos ni los botones de ganancia. El administrador sí ve el costo, los botones
`$0`, `+$10.000`, `+$20.000`, `+$50.000`, `+$100.000` y el campo de ganancia
personalizada.

### 3.17 Alertas globales (campana)

`frontend/js/alerts.js` se incluye en todas las pantallas autenticadas.

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-alerts` | botón | Abre el modal de alertas. |
| `#alerts-badge` | span | Contador; se oculta con 0 y muestra `99+` por encima de 99. |
| `.alert-summary` | div | Conteo de mantenimientos y préstamos. |
| `.alert-card` | article | Tarjeta; clases `alert-mantenimiento` o `alert-prestamo`. |
| `.alert-card-head`, `.alert-kind`, `.alert-subtitle`, `.alert-detail` | varios | Contenido de la alerta. |
| `.alert-tags`, `.alert-store`, `.alert-meta`, `.alert-note` | varios | Tienda, aplazamiento y nota. |
| `button[data-alert-action]` | botón | `open`, `contact`, `postpone` o `resolve`; lleva `data-alert-type` y `data-alert-key`. |
| `#alert-postpone-date`, `#alert-postpone-note` | input/textarea | Aplazamiento desde la campana. |

El contador se actualiza al cargar, cada 60 segundos, al volver a la pestaña y
cuando cambia la tienda activa (`monster:store-changed`). El modal permite abrir
la pantalla relacionada, registrar contacto, posponer o resolver. El contacto
usa un textarea de SweetAlert2 sin id fijo. `AppAlerts.refresh()` y
`AppAlerts.open()` quedan disponibles para otras pantallas.

### 3.18 `/dashboard`

`frontend/js/dashboard.js`. Visible para los tres roles (`dashboard`).

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda activa; el superadministrador puede elegir “Todas las tiendas”. |
| `#dashboard-days` | select | Tendencia de 7, 14, 21 o 30 días; al cambiar recarga. |
| `#btn-dashboard-refresh` | botón | Recarga los indicadores. |
| `#dashboard-scope` | texto | “Alcance: …”. |
| `#kpi-today-total`, `#kpi-today-count` | texto | Ventas de hoy. |
| `#kpi-month-total`, `#kpi-month-count` | texto | Ventas del mes. |
| `#kpi-ticket`, `#kpi-month-cash`, `#kpi-cancelled` | texto | Ticket promedio, efectivo del mes y anuladas. |
| `#kpi-profit`, `#kpi-cost` | texto | Utilidad y costo; solo administradores (`data-admin-only`). |
| `#trend-chart` | div | Barras `.chart-bar-item` con `.chart-bar-fill`, `.chart-bar-value` y `.chart-bar-label`. |
| `#trend-total` | texto | Suma del periodo de tendencia. |
| `#payment-list` | div | Filas `.bar-list-row` por medio de pago. |
| `#inv-devices`, `#inv-service`, `#inv-loaned`, `#inv-products`, `#inv-low` | texto | Inventario operativo. |
| `#inv-cost`, `#inv-value` | texto | Costo y valor; ocultos para vendedores. |
| `#op-maintenance`, `#op-maintenance-overdue`, `#op-loans`, `#op-loans-overdue`, `#op-alerts` | texto | Operación y alertas. |
| `#cash-status`, `#cash-store-label`, `#cash-opening`, `#cash-expected`, `#cash-difference` | varios | Resumen de caja; la tarjeta se oculta sin permiso `cash`. |
| `#top-products`, `#recent-sales`, `#low-stock-list`, `#low-stock-count` | div/texto | Listas `.data-row`. |

El vendedor ve el dashboard sin utilidad, costo, valor de inventario ni tarjeta
de caja. Los valores monetarios usan `App.formatMoney` y las fechas
`App.formatDateTime`.

### 3.19 `/caja`

`frontend/js/cash.js`. Solo `cash` (superadministrador y administrador). El
vendedor recibe “Acceso restringido” y vuelve a `/home`.

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda de la caja; obligatoria para operar. |
| `#cash-date` | input date | Fecha de negocio consultada (hoy por defecto). |
| `#btn-cash-refresh` | botón | Recarga el estado de la fecha. |
| `#cash-status`, `#cash-title`, `#cash-subtitle` | varios | Estado (`Caja abierta`, `Caja cerrada`, `Sin apertura`), fecha y contexto. |
| `#cash-opening`, `#cash-opened-by` | texto | Apertura y responsable. |
| `#cash-sales-cash`, `#cash-sales-count`, `#cash-sales-total`, `#cash-sales-mixed` | texto | Ventas del día y parte en efectivo. |
| `#cash-income`, `#cash-expenses`, `#cash-expected` | texto | Ingresos, egresos y efectivo esperado. |
| `#cash-counted`, `#cash-counted-hint`, `#cash-difference` | texto | Conteo y diferencia del cierre. |
| `#pay-cash`, `#pay-transfer`, `#pay-card`, `#pay-mixed`, `#pay-total` | texto | Desglose por medio de pago. |
| `#btn-cash-open`, `#btn-cash-income`, `#btn-cash-expense`, `#btn-cash-close`, `#btn-cash-reopen`, `#btn-cash-download` | botón | Acciones habilitadas según `can_open`, `can_close` y `can_reopen` (la descarga del cierre aparece con la caja cerrada). |
| `#movements-tbody`, `#movements-count` | tabla/texto | Movimientos de la fecha, incluidas ventas. Cada fila muestra badge `Ingreso`/`Egreso`, concepto y, si existe, `reference_type #reference_id`. |
| `#closings-tbody`, `#btn-closings-refresh` | tabla/botón | Historial de cierres (30 más recientes). |
| `#closing-status`, `#closing-user`, `#closing-at`, `#closing-notes`, `#closing-reopen` | texto | Detalle del cierre y reapertura. |

Modales de SweetAlert2 (ids estables):

| Selector | Uso |
|---|---|
| `#cash-open-amount`, `#cash-open-notes` | Apertura: monto inicial y observaciones. |
| `#cash-move-concept`, `#cash-move-amount` | Ingreso o egreso manual en efectivo. |
| `#cash-close-counted`, `#cash-close-notes` | Cierre: efectivo contado (propone el esperado) y novedades. |

La reapertura pide un motivo en un textarea sin id fijo. Al cambiar de tienda o
fecha se recargan estado y movimientos; los cierres se recargan tras abrir,
mover, cerrar o reabrir.

El cobro en efectivo de un arreglo de equipo de afuera llega aquí como un
**Ingreso** automático con concepto `Reparación externa #<orden> · <cliente>` y
`reference_type = maintenance`: suma a `#cash-income` y a `#cash-expected` sin
tocar `#cash-sales-*`, que solo cuenta ventas. Por eso el arreglo cuadra el mismo
día en que se entrega el equipo, y cerrar la caja bloquea después el cobro de
ventas en el punto de venta.

### 3.20 `/reportes`

`frontend/js/reports.js`. Solo `reports` (superadministrador y administrador).
El vendedor recibe “Acceso restringido” y vuelve a `/home`.

Arriba, el **cierre del día** por tienda; debajo, un reporte a la vez elegido en
pestañas. Todos comparten el mismo periodo y los mismos botones de descarga.
Admite URL directa con `?tab=` (`cash`, `personal`, `inventory`, `purchases`,
`maintenance`, `loans`; sin parámetro abre ventas).

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda o “Todas las tiendas” para el superadministrador. |
| `#closing-date`, `#closing-hint`, `#closing-rows` | input/texto/div | Fecha y estado del cierre, una fila por tienda. |
| `[data-closing-download]` | botón | Descarga el PDF del cierre; solo existe si la caja está cerrada. |
| `[data-closing-store]` | enlace | Abre `/caja?date=` en la tienda de la fila. |
| `#report-tabs [data-report]` | tabs | `sales`, `cash`, `personal`, `inventory`, `purchases`, `maintenance` o `loans`. |
| `#report-period`, `[data-preset]` | div/botones | Hoy, ayer, 7 días, este mes o mes pasado. Oculto en inventario, que muestra existencias actuales. |
| `#report-from`, `#report-to` | input date | Rango; por defecto el mes actual. Se aplica al cambiar. |
| `#btn-export-csv`, `#btn-export-xlsx` | botón | Descarga el reporte visible con todas sus columnas. |
| `#report-summary` | div | Las cuatro cifras principales del reporte. |
| `#report-breakdown-card`, `#report-breakdown` | div | Barras: medios de pago en ventas, distribución en los demás. |
| `#report-figures-card`, `#report-figures` | div/dl | El resto de las cifras del resumen. |
| `#report-title`, `#report-subtitle`, `#report-rows` | texto | Título, alcance, rango y número de filas. |
| `#report-group-wrap`, `#report-group` | div/select | Agrupación de ventas (`day`, `payment`, `user`, `product`); oculta en otros reportes. |
| `#report-thead`, `#report-tbody` | tabla | Generadas desde `columns` y `rows`; por día se omiten las columnas secundarias que estén todas en cero. |
| `#personal-report-affects` | select | Filtro de efecto en el plante. |
| `#personal-stat-total`, `#personal-stat-affects`, `#personal-stat-non-affects`, `#personal-stat-count` | strong | Resumen de gastos del negocio. |
| `#personal-report-tbody` | tbody | Filas de gastos con opción de eliminación (`data-action="del-personal-report"`). |

Las celdas monetarias y numéricas se alinean a la derecha. La exportación usa
`fetch` con la cookie de sesión y descarga el blob con el nombre que envía
`Content-Disposition`; muestra “Generando archivo…” y un aviso al terminar.

### 3.21 `/mantenimientos` — pendientes de reparación

`frontend/js/maintenance.js`. Solo `maintenance`.

| Selector | Tipo | Uso |
|---|---|---|
| `#pending-repairs-count` | span | Cantidad de equipos pendientes. |
| `#btn-pending-refresh` | botón | Recarga solo la sección de pendientes. |
| `#pending-repairs-tbody` | tbody | Filas con equipo, IMEI, tienda y acciones. |
| `[data-pending-action="service"]` | botón | Abre el formulario de nueva orden con el equipo preseleccionado. |
| `[data-pending-action="resolve"]` | botón | Confirma y limpia `repair_pending` sin crear orden. |

El formulario de nueva orden conserva `#order-device`; cuando se abre desde un
pendiente, la opción correspondiente queda seleccionada. La sección se recarga
al cambiar de tienda, al actualizar la pantalla y después de enviar, devolver o
cancelar una orden.

### 3.22 Etiqueta inmediata al ingresar

- `/compras-usados`: cada ítem incluye la casilla
  `[data-field="repair_pending"]`; al guardar, el aviso de éxito ofrece
  **Imprimir etiquetas** y abre `/etiquetas?devices=<ids>`.
- `/inventario`: el modal de nuevo dispositivo incluye `#dev-repair-pending`; al
  registrar, el aviso ofrece **Imprimir etiqueta** y abre
  `/etiquetas?device=<id>`.
- `/catalogo`: al crear un producto (no al editarlo), el aviso ofrece
  **Imprimir etiqueta** y abre `/etiquetas?product=<id>`.
- Las filas de inventario muestran el badge **Rep. pendiente** cuando aplica.

### 3.23 `/configuracion`

`frontend/html/settings.html` + `frontend/js/settings.js`. Solo `settings`.

| Selector | Tipo | Uso |
|---|---|---|
| `#settings-store` | select | Tienda de trabajo; solo visible para `superadministrador`. La opción vacía es el alcance global. |
| `#settings-scope` | span | Badge con “Global · todas las tiendas” o el nombre de la tienda. |
| `#settings-print-form` | form | Formulario de comprobante; su `submit` guarda ancho y garantía. |
| `input[name="ticket-width"]` | radio | Valores `58` y `80`. |
| `#settings-warranty` | textarea | Texto de garantía, máximo 1000 caracteres. |
| `#settings-warranty-count` | span | Contador `n/1000`. |
| `#settings-label-size` | select | Tamaño predeterminado de etiquetas; opciones desde `label_sizes`. |
| `#settings-label-hint` | span | Descripción del tamaño elegido. |
| `#btn-save-print` | botón submit | `PUT /api/settings/print` con ancho y garantía. |
| `#btn-save-label` | botón | `PUT /api/settings/print` con `label_size`. |
| `#btn-settings-refresh` | botón | Recarga `GET /api/settings/print`. |
| `#btn-open-receipt-example` | botón | Abre `/ventas/<sample_sale_id>/comprobante?width=<ancho>`; deshabilitado si no hay ventas. |
| `#settings-status` | p | Estado del guardado; clases `is-ok` / `is-error`. |
| `#settings-preview-width` | span | “58 mm” u “80 mm”. |
| `#ticket-preview` | div | Vista previa; variable CSS `--preview-w` y clase `.is-narrow` a 58 mm. |
| `#ticket-preview-warranty` | div | Garantía de la vista previa; `.is-empty` si está vacía. |

La vista previa se actualiza al cambiar el ancho o la garantía. El botón de
ejemplo usa una venta real de la tienda o del alcance global. Al guardar se
recarga la configuración efectiva y se muestra un aviso.

### 3.24 PWA, conexión y página offline

- `manifest.webmanifest`: `name`, `short_name`, `start_url=/home`, `display=standalone`,
  iconos `any` y `maskable`, y atajos a `/ventas`, `/prestamos` e `/inventario`.
- `sw.js`: precarga `/offline` e iconos; navegación red-primero con respaldo
  offline; estáticos stale-while-revalidate; `/api/*` siempre red y nunca caché.
- `/offline`: página independiente con `#btn-offline-retry`, aviso en español y
  recarga automática al volver la conexión (`offline.js`).
- `pwa.js`: registra el service worker, inyecta `#btn-install-app` en
  `.sidebar-footer`, muestra `#offline-banner` al perder red y `#pwa-update` con
  `#btn-pwa-update` cuando hay una versión nueva. En iOS muestra los pasos de
  Safari para **Agregar a pantalla de inicio**.
- El service worker requiere `localhost` o HTTPS; no se registra en contextos
  inseguros.

### 3.25 `/dispositivos` y `/dispositivos/prueba`

`frontend/html/devices.html` + `frontend/js/devices.js`. Permiso `devices`
para los tres roles. La selección es personal y se guarda en `user_devices`.

| Selector | Tipo | Uso |
|---|---|---|
| `#btn-devices-refresh` | botón | Vuelve a leer los equipos autorizados y `GET /api/devices`. |
| `#devices-browser-note` | div | Resume WebUSB, Web Serial y WebHID disponibles; añade `.notice-warning` si faltan. |
| `[data-device-card]` | article | Una tarjeta por `thermal_printer`, `label_printer` y `scanner`. |
| `[data-role="status"]` | span | Badge: `Sin seleccionar`, `Conectado`, `No detectado` o `Seleccionado`. |
| `[data-role="status-box"]` | div | Estado detallado con `[data-role="status-dot"]`, `status-title` y `status-detail`. |
| `[data-role="select"]` | select | Equipo elegido. Opciones con prefijo `[USB]`, `[Serial]`, `[Sistema]`, `[Teclado]`, `[HID]` o `[Manual]`. |
| `[data-role="name"]` | input | Nombre visible del equipo (máximo 120). |
| `[data-role="detect-usb"]` | botón | `navigator.usb.requestDevice` con clase 7 o vendor-specific; lista los ya autorizados. |
| `[data-role="detect-serial"]` | botón | `navigator.serial.requestPort`; lista los puertos ya autorizados. |
| `[data-role="detect-hid"]` | botón | `navigator.hid.requestDevice` para teclados/escáneres HID. |
| `[data-role="save"]` | botón | `PUT /api/devices/<tipo>` con la selección actual. |
| `[data-role="verify"]` | botón | Abre y cierra el equipo USB/serial/HID y actualiza `last_connected_at`. |
| `[data-role="test"]` | botón | Impresoras: abre la prueba; escáner: enfoca la casilla de lectura. |
| `[data-role="remove"]` | botón | `DELETE /api/devices/<tipo>` con confirmación. |
| `[data-role="feedback"]` | p | Estado de la operación; clases `is-ok` / `is-error`. |
| `[data-role="last-connected"]` | dd | Fecha de última conexión verificada. |
| `[data-role="last-tested"]` | dd | Fecha de última prueba. |
| `[data-role="connection"]` | dd | Tipo de conexión legible. |
| `#scanner-test-input` | input | Casilla de prueba del escáner tipo teclado. Enter confirma la lectura. |
| `[data-role="test-result"]` | p | Resultado de la lectura: código, longitud y milisegundos. |

Comportamiento:

- Al cargar se ejecutan `usb.getDevices()`, `serial.getPorts()` y
  `hid.getDevices()`; no se abre ningún selector sin clic del usuario.
- Los equipos ya autorizados se pueden elegir aunque no estén conectados; el
  estado se recalcula con `Actualizar estado`.
- Para impresoras siempre existe la opción **Impresora del sistema (diálogo del
  navegador)**; para escáner siempre existe **Escáner USB tipo teclado**.
- Si el navegador no soporta WebUSB/Serial/HID, se muestra un aviso y se usan
  las opciones de sistema/teclado.
- `Guardar selección` no imprime: solo persiste la identidad y el tipo.
- La prueba de impresión abre `/dispositivos/prueba?type=<tipo>&name=<nombre>&width=<mm>&auto=1`.
  Esa página usa `window.print()`; cuando el usuario confirma que la prueba salió
  bien, registra el resultado con `POST /api/devices/<tipo>/tested`.
- La prueba de escáner detecta el patrón teclado + Enter, muestra el código
  leído y registra `method: keyboard_wedge` en `metadata`.

Selectores de `/dispositivos/prueba`
(`frontend/html/device_test.html` + `frontend/js/device_test.js`):

| Selector | Tipo | Uso |
|---|---|---|
| `#test-sheet` | div | Hoja imprimible; contiene `.test-ticket` o `.test-label`. |
| `#test-title` | strong | “Impresora térmica” o “Impresora de etiquetas”. |
| `#test-device-name` | span | Nombre guardado del equipo. |
| `#btn-test-print` | botón | Abre `window.print()`. |
| `#btn-test-confirm` | botón | Aparece tras el diálogo; confirma que la prueba salió bien y registra `POST .../tested`. |
| `#btn-test-close` | botón | Cierra la pestaña o vuelve a `/dispositivos`. |
| `#test-status` | p | Resultado del registro; clases `is-ok` / `is-error`. |
| `#test-page-style` | style | Define `@page` con el ancho térmico o `50mm 30mm` para etiqueta. |

Limitaciones documentadas:

- El navegador **no permite preseleccionar** una impresora de Windows en el
  diálogo del sistema. La selección guardada identifica el equipo y permite
  probarlo; la impresora final se elige en el diálogo.
- WebUSB, Web Serial y WebHID requieren Chrome/Edge de escritorio y contexto
  seguro (`localhost` o HTTPS). Safari/iOS no los soporta.
- Los escáneres USB tipo teclado no se pueden enumerar; se validan con la
  prueba de lectura.
- La impresión directa sin diálogo requeriría un agente local, que este
  proyecto no incluye por decisión de alcance.

### 3.26 `/deudas`

`frontend/html/debts.html` + `frontend/js/debts.js`. Permiso `debts` (solo
`superadministrador` y `administrador`). El vendedor no ve el enlace en el menú
y, si abre la ruta, `App.guard('debts')` muestra **Acceso restringido** y lo
devuelve a `/home`.

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda de trabajo; el superadministrador puede elegir **Todas las tiendas**. |
| `#btn-debts-refresh` | botón | Recarga resumen y lista. |
| `#btn-new-debt` | botón | Muestra el panel de alta. |
| `#debt-total-balance` | strong | Total pendiente de todas las deudas. |
| `#debt-total-hint` | p | Cantidad de deudas y cuántas siguen con saldo. |
| `#debt-active-count`, `#debt-total-paid`, `#debt-overdue-count`, `#debt-paid-count` | strong | Deudas activas, total abonado, vencidas y pagadas. |
| `#debt-panel` | section | Panel de alta; `hidden`. |
| `#debt-target-tabs` | div | Pestañas `data-target="device|product|other"`. |
| `#debt-device` | select | Dispositivo en inventario. |
| `#debt-product` | select | Producto; el valor es `store_id:catalog_product_id`. |
| `#debt-description` | input | Descripción del objeto libre. |
| `#debt-creditor-person` | select | Persona acreedora opcional. |
| `#debt-creditor-name` | input | Acreedor libre; se rellena al elegir persona. |
| `#debt-amount` | input number | Monto total de la deuda. |
| `#debt-due-date` | input date | Fecha límite opcional. |
| `#debt-notes` | input text | Notas. |
| `#debt-preview` | strong | Monto escrito, formateado en vivo. |
| `#btn-save-debt` | botón | Crea la deuda. |
| `#btn-cancel-debt`, `#btn-cancel-debt-top` | botón | Oculta el panel y lo reinicia. |
| `#debt-search` | input search | Filtra por objeto, IMEI, SKU o acreedor. |
| `#debt-status` | select | `""`, `pendiente`, `vencida`, `pagada`. |
| `#debts-count` | span | Cantidad de deudas listadas. |
| `#debts-list` | div | Tarjetas `.debt-card` con `data-id`. |
| `[data-action="detail"]` | botón | Abre el detalle con historial de abonos. |
| `[data-action="pay"]` | botón | Abre el modal de abono. |
| `#pending-count` | span | Cantidad de equipos con «deuda pendiente» por definir. |
| `#pending-list` | div | Tarjetas `.debt-card` con `data-device-id`; cada una con badge **Sin definir**, fecha de ingreso y costo de compra («Por definir» si no tiene). |
| `#pending-list [data-action="define"]` | botón | Abre el modal de definición; lleva `data-id="<device_id>"`. |
| `#pd-purchase`, `#pd-amount`, `#pd-creditor`, `#pd-due`, `#pd-notes` | input | Modal «Definir deuda pendiente»: costo de compra (precargado si > 1), monto, acreedor, vencimiento y notas. |
| `#closing-panel` | article | Cuadre aparte de los equipos con deuda (punto 4); se oculta con `hidden` si el API responde `403`. |
| `#closing-date` | input date | Día del cierre; `setClosingDateToToday()` lo pone en la fecha actual al arrancar y su `change` recarga el resumen. |
| `#btn-closing-refresh`, `#btn-closing-save` | botón | Vuelven a pedir `closings/summary` + `closings`, o guardan el cierre tras `App.confirm`. |
| `#closing-total`, `#closing-paid`, `#closing-pending`, `#closing-state` | strong | Total vendido con deuda, abonado en el día, saldo pendiente y estado guardado («Sin cerrar» si no hay fila). |
| `#closing-devices-hint` | span | «N equipo(s) · <tienda>». |
| `#closing-without-hint` | span | «X sin deuda definida · Y con deuda». |
| `#closing-by-hint` | span | Quién cerró y cuándo, o «Guarda el cuadre de este día». |
| `#closing-status` | select | `cuadrada` («Cuadrado») o `abierta` («Abierto»); se rellena con el cierre guardado. |
| `#closing-notes` | textarea | Notas del cierre (máx. 1000). |
| `#closing-tbody` | tbody | Una fila por equipo vendido con deuda: equipo + identificador, cliente/teléfono, talonario (o `receipt_number`), valor pendiente, acreedor y saldo de la deuda o «Sin definir», y badge de estado. |
| `#closing-tbody [data-closing-action="define"]` | botón | Solo en filas `state === 'sin_deuda'`; abre el mismo modal de definición con `data-id` del equipo. |
| `#closing-history-wrap`, `#closing-history` | div/tbody | Historial de cierres guardados (día, tienda, total, abonado, pendiente, estado, quién y cuándo); el envoltorio se oculta si no hay filas. |

Comportamiento:

- La tarjeta muestra objeto, IMEI/SKU, acreedor, vencimiento, total, abonado,
  saldo, barra de progreso y número de abonos. El saldo va en rojo.
- El modal de abono propone el saldo completo, valida que el monto no lo supere
  y permite `efectivo`, `transferencia`, `tarjeta` o `mixto`. En efectivo crea
  un egreso de caja del día.
- El detalle lista cada abono con fecha, método, monto, usuario y notas. El
  botón **Eliminar deuda** solo aparece sin abonos y sin `purchase_id`.
- Las deudas de dispositivo toman la tienda del equipo; las de producto y las
  libres exigen una tienda concreta (no **Todas las tiendas**).
- Los montos se muestran como pesos enteros con separador de miles.

**Deuda pendiente por definir (punto 4).** `GET /api/debts/pending-devices`
alimenta `#pending-list`. El modal de **Definir deuda** valida en el `preConfirm`,
en este orden y sin enviar nada si falla: costo de compra > 0 («Escribe el costo
de compra del equipo.»), monto > 0 («Escribe el monto de la deuda.»),
`monto ≤ costo` («La deuda no puede superar el costo del equipo.») y acreedor no
vacío («Escribe a quién se le debe.»). Envía
`POST /api/debts/pending-devices/<id>/define` con `purchase_price`, `debt_amount`,
`creditor_name`, `due_date` y `notes`, y recarga toda la pantalla.

**Cierre aparte (punto 4).** Se cargan en paralelo
`GET /api/debts/closings/summary?store_id&business_date` y
`GET /api/debts/closings?store_id&business_date`; sin tienda seleccionada el panel
muestra los textos «Selecciona una tienda» y no llama al API. El badge de cada
fila usa `state` → `pagada` = `badge-active`, `pendiente` = `badge-warning`,
`sin_deuda` = `badge-inactive`, con el `state_label` que manda el servidor.
**Guardar cierre** manda `POST /api/debts/closings` con `store_id`,
`business_date` (o `null` si se borró la fecha), `status` y `notes`; el servidor
recalcula los totales (el cliente no manda importes) y `422`/`400` se muestran con
`App.showError`. Estos equipos **no** suman al cierre de caja del día ni al
reporte de ventas: ahí figuran como `Pendiente (deuda)`.

### 3.27 `/garantias`

`frontend/html/warranties.html` + `frontend/js/warranties.js`. Permiso
`warranties` (`superadministrador`, `administrador` y `vendedor`). Reutiliza las
clases de `/deudas` (`debt-hero`, `debt-card`, `debt-list`) y añade solo las
clases `.gar-*` de `theme.css`.

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda de trabajo (`data-store-picker`); el superadministrador puede elegir **Todas las tiendas**. |
| `#btn-gar-refresh` | botón | Recarga resumen y lista. |
| `#btn-new-claim` | botón | Muestra el panel de radicación. |
| `#gar-open-count` | strong | Reclamos abiertos (`recibida`, `en_reparacion`, `lista`). |
| `#gar-summary-hint` | p | Total registrados, anulados y dinero cobrado en cambios. |
| `#gar-received-count`, `#gar-repair-count`, `#gar-ready-count`, `#gar-delivered-count`, `#gar-exchanged-count`, `#gar-charged` | strong | Contadores por estado y total cobrado en cambios. |
| `#gar-panel` | section | Panel de radicación; `hidden`. |
| `#gar-code` | input | IMEI o código interno; acepta escáner con `App.attachScanner(…, {clear:false})`. |
| `#btn-gar-lookup` | botón | Busca el equipo (`/api/warranties/lookup`). |
| `#gar-device-info` | div | Ficha del equipo en `.gar-device` con grilla `.gar-device-grid` y avisos `.gar-flag`. |
| `#gar-expired-group` | div | Grupo con el checkbox `#gar-allow-expired`; solo visible para administrador/super cuando la garantía venció. |
| `#gar-allow-expired` | checkbox | Permite recibir un equipo con cobertura vencida. |
| `#gar-person` | select | Cliente registrado (`/api/people`), opcional. |
| `#gar-customer` | input | Nombre de quien entrega; se prellena con el comprador de la venta. |
| `#gar-fault` | textarea | Falla reportada (obligatoria, máx. 300). |
| `#gar-notes` | input | Notas internas. |
| `#btn-save-claim`, `#btn-cancel-claim`, `#btn-cancel-claim-top` | botón | Guarda (y ofrece imprimir el ticket) o cierra el panel. |
| `#gar-count` | span | Cantidad de reclamos listados. |
| `#gar-search` | input search | Radicado, IMEI, cliente o número de venta. |
| `#gar-status` | select | `""`, `abiertos`, `recibida`, `en_reparacion`, `lista`, `entregado`, `cambiado`, `anulado`. |
| `#gar-list` | div | Tarjetas `.debt-card` con `data-id` y badge `.gar-badge-<status>`. |
| `[data-action="detail"]`, `[data-action="ticket"]`, `[data-action="advance"]` | botón | Detalle, ticket imprimible y siguiente estado. |

Dentro de los modales (los ids los genera `warranties.js`):

| Selector | Uso |
|---|---|
| `#gar-detail-status` | select con los estados alcanzables desde el actual; vacío = sin cambio. |
| `#gar-detail-notes` | textarea de nota del cambio. |
| `#gar-detail-exchange`, `#gar-detail-cancel` | botones **Cambiar por equipo del inventario** y **Anular reclamo**. |
| `#gar-x-device` | select de equipos disponibles; cada option lleva `data-difference`. |
| `#gar-x-difference` | strong del total `.gar-exchange-total`; la clase `is-bad` marca un desglose mal sumado. |
| `#gar-x-payment`, `#gar-x-method`, `#gar-x-mixto` | bloque de pago, método y desglose mixto; solo se muestran si `difference > 0`. |
| `#gar-x-efectivo`, `#gar-x-transferencia`, `#gar-x-tarjeta` | importes del pago mixto. |
| `#gar-x-notes` | notas del cambio. |
| `#gar-cancel-reason` | input del motivo de anulación. |

Comportamiento:

- El botón **Avanzar** solo aparece en los estados `recibida`, `en_reparacion` y
  `lista`; `entregado` pide confirmación y `cambiado`/`anulado` quedan cerrados
  (solo Detalle y Ticket).
- El panel de radicación se bloquea si el equipo no está `vendido`, si no tiene
  venta origen o si ya tiene un reclamo abierto; en esos casos el aviso
  `.gar-flag` explica el motivo y **Guardar** queda deshabilitado.
- Un vendedor no puede marcar `#gar-allow-expired`: el grupo ni se muestra y el
  backend responde `409`.
- Al guardar y al cambiar por otro equipo, el modal ofrece **Imprimir ticket**,
  que abre `ticket_path` con `?auto=1`.
- El vendedor no ve costos: `credit_value`, `exchange_value` y `purchase_price`
  llegan en `null`; la **Diferencia** sí se muestra, porque es lo que cobra en
  mostrador.
- Las fechas sin hora (`warranty_expires_on`, `sold_on`) se pintan con
  `dateText()`, que ancla al mediodía UTC antes de formatear.

### 3.28 `/proveedores`

`frontend/html/suppliers.html` + `frontend/js/suppliers.js`. Permisos `suppliers`, `debts` o `purchases` (`superadministrador` y `administrador`). El vendedor no ve el enlace en el menú y `App.guard(['suppliers', 'debts', 'purchases'])` restringe el acceso no autorizado devolviendo a `/home`.

| Selector | Tipo | Uso |
|---|---|---|
| `#page-store` | select | Tienda activa; selector global para superadministrador. |
| `#btn-suppliers-refresh` | botón | Recarga estadísticas y directorio de proveedores. |
| `#btn-open-supplier-form` | botón | Despliega el formulario `#supplier-form-card` para registrar un proveedor. |
| `#stat-suppliers-total` | strong | Total de proveedores registrados (`is_supplier = true`). |
| `#stat-suppliers-owing` | strong | Cantidad de proveedores a los que se les adeuda dinero (`balance > 0`). |
| `#stat-suppliers-balance` | strong | Saldo total pendiente de pago a proveedores. |
| `#suppliers-count` | span | Contador formateado («X proveedores»). |
| `#supplier-search` | input search | Búsqueda en vivo por nombre, razón social, NIT/documento o teléfono. |
| `#suppliers-list` | div | Grilla `.supplier-grid` con tarjetas `.supplier-card` por cada proveedor. |
| `#supplier-form-card` | section | Formulario de alta/edición; se oculta con `hidden`. |
| `#supplier-form-title` | h2 | Título dinámico («Nuevo Proveedor» o «Editar Proveedor»). |
| `#sup-doc-type` | select | Tipo de documento: `NIT`, `CC`, `CE`, `PAS`. |
| `#sup-doc-num` | input text | Número de documento o NIT del proveedor. |
| `#sup-name` | input text | Nombre comercial o razón social. |
| `#sup-phone` | input tel | Teléfono de contacto. |
| `#sup-email` | input email | Correo electrónico. |
| `#sup-address` | input text | Dirección física del proveedor. |
| `#sup-notes` | textarea | Notas u observaciones comerciales. |
| `#btn-save-supplier` | botón | Envía `POST /api/people` (con `is_supplier: true`) o `PUT /api/people/<id>`. |
| `#btn-cancel-supplier`, `#btn-cancel-supplier-top` | botón | Cierra y reinicia el formulario. |
| `[data-action="create-debt"]` | botón | Redirige a `/deudas?new_debt_supplier=<id>` con el proveedor preseleccionado. |
| `[data-action="view-debts"]` | botón | Redirige a `/deudas?filter_supplier=<id>` para consultar deudas asociadas. |
| `[data-action="edit"]` | botón | Carga la ficha del proveedor en `#supplier-form-card` para edición. |
| `[data-action="delete"]` | botón | Ejecuta `DELETE /api/people/<id>` (bloqueado si el proveedor tiene deudas con saldo > 0). |

---

## 4. Reglas del contrato final

1. No renombrar ids ni `data-*` documentados aquí.
2. Las clases CSS pueden cambiar; los ids y atributos no.
3. Todo endpoint nuevo debe seguir `{ ok, data }` / `{ ok, message, errors }`.
4. Todo endpoint que modifique estado debe validar CSRF, rol y tienda.
5. Las etiquetas visibles van en español; el código y las rutas en inglés
   `snake_case`.
6. Las tablas nuevas deben respetar `BIGINT IDENTITY`, `NUMERIC(12,2)`,
   `TIMESTAMPTZ`, FKs `ON DELETE RESTRICT`, checks e índices del esquema.
7. Los precios y totales de venta se calculan en el servidor; el navegador solo
   envía ítems, cantidades y descuentos.
8. Los endpoints que devuelven datos sensibles de venta (comprobante y respuestas
   de la API) deben responder `Cache-Control: no-store`.
9. La configuración de impresión se lee siempre del backend; el navegador no
   decide el ancho ni la garantía. El override `?width=` solo afecta a esa
   impresión y no persiste.
10. El service worker no debe cachear HTML autenticado, `/api/*` ni respuestas
    con datos de negocio. Solo estáticos y `/offline`.
11. Los cambios de CSS/JS deben subir el parámetro `?v=` y la versión de caché de
    `sw.js` para evitar mezclar versiones en clientes con la PWA instalada.
12. La selección de dispositivos es por usuario y no por tienda. El backend solo
    guarda identidad y estado; la detección y la prueba viven en el navegador.
    Ninguna pantalla debe asumir que el navegador puede preseleccionar una
    impresora de Windows.
13. Las deudas pertenecen al **objeto** (dispositivo, producto u objeto libre),
    no solo a la compra. Cada deuda se abona por separado y su saldo se calcula
    en el servidor. Un abono en efectivo es un egreso de caja; los demás métodos
    no alteran la caja. Una deuda con abonos o nacida de una compra de usados no
    se elimina.
14. Toda tabla que se vea en móvil debe envolverse en `.table-wrap.is-cards` y
    poner `data-label` en **cada** `<td>`; una celda sin etiqueta queda sin título
    en el modo fichas. Es contrato, no estilo.
15. Los importes impressables usan el filtro Jinja `cop` (pesos enteros,
    `$ 120.000`). Ninguna plantilla de impresión debe volver a `'%.2f'|format`;
    `verify_capital.py` lo comprueba.
16. Un botón oculto no es autorización: todo endpoint valida sesión, permiso y
    tienda en el servidor, aunque la pantalla ya filtre la acción.
