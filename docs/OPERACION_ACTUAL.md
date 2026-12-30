---
up: "[[MONSTER]]"
tags:
  - monster
  - tecnico
  - operacion
aliases:
  - Cambios recientes y verificación
updated: 2026-11-19
---

# Cambios recientes y verificación

Esta nota describe el código revisado el 19 de noviembre de 2026 en `main`
(`87c9ae4`). [[context|Contexto técnico]] reúne la arquitectura y las reglas de
los módulos. Las pruebas de esta nota quedan pendientes en una base de desarrollo.

## Retoma en el POS

En `/ventas` se puede recibir un equipo usado como parte de pago. El formulario
envía `trade_in` a `POST /api/sales`. `sales_service.py` valida que haya un
comprador, que el equipo tenga los datos requeridos por su categoría y que el
valor de retoma sea positivo y no supere el total de la venta. El saldo a
cobrar se calcula como `total - debt_pending_total - trade_in_total`.

Al guardar, la venta vincula una compra de usados con método `retoma` mediante
`sales.trade_in_purchase_id`. La operación incorpora el equipo al inventario o
reingresa un equipo vendido que cumpla las reglas de identidad. El componente de
efectivo cobrado mueve la caja. El comprobante térmico y la factura PDF muestran
el valor recibido en retoma y el saldo pagadero.

Al anular la venta, se revierte el efectivo correspondiente y se marca la
compra vinculada como eliminada. Si el equipo recibido sigue `en_stock`, el
servicio lo retira del inventario mediante borrado lógico y registra el evento
`anulacion`. Verificar este caso y el de un equipo que ya cambió de estado.

**Puntos de entrada:** `frontend/js/sales.js`, `backend/routes/sales.py`,
`backend/python/services/sales_service.py`, `backend/templates/receipt.html` y
`backend/python/services/invoice_service.py`.

**Medios de pago:** en Reportes, Caja, Dashboard y el PDF del cierre, `_sale_received`
excluye la retoma de efectivo, transferencia, tarjeta y mixto, y la muestra
aparte como `trade_in_total`. El total vendido y la utilidad la incluyen.

**Plante:** no restar la retoma en `capital_service`. La venta suma completa y la
compra vinculada (método `retoma`) ya la descuenta; restarla otra vez la
duplicaría. `sales_cash` del Plante sí la incluye, pero es solo informativo.

## Proveedor y reparación pendiente por equipo

El alta en `/inventario` envía los datos a `POST /api/inventory/devices`.
El equipo puede guardar `supplier_id` como vínculo a `people` y `supplier_name`
como texto. El servicio admite campos de acreedor existentes como alternativa
y completa el nombre desde la persona cuando recibe solo su ID.

El proveedor del equipo, la deuda vinculada y la marca `debt_pending` representan
datos distintos. El alta puede crear una deuda con monto y acreedor en la misma
transacción. Con `debt_pending`, el equipo queda pendiente de definir su deuda.
Al registrar una reparación pendiente, `repair_type_id` puede referenciar un
tipo activo. El inventario admite este campo en el alta y en la edición.

**Puntos de entrada:** `frontend/js/inventory.js`, `backend/routes/inventory.py`,
`backend/python/services/inventory_service.py` y
`backend/python/utils/serializers.py`.

## Garantías de ventas anteriores al sistema

La vista `/garantias` puede radicar un reclamo de una venta histórica con
`is_pre_system`. En este flujo `warranty_claims.sale_id` puede quedar vacío.
El servicio admite vincular un equipo existente o registrar el equipo recibido
con sus datos. Se puede asociar un `repair_type_id`. El reclamo queda disponible
para el flujo de taller y el ticket se consulta en `/garantias/<claim_id>/ticket`.

**Puntos de entrada:** `frontend/js/warranties.js`, `backend/routes/warranties.py`,
`backend/python/services/warranty_service.py` y
`backend/templates/warranty_ticket.html`.

## Plante y deudas del negocio

La API de Plante conserva `/api/capital/personal-expenses`. El campo
`expense_type` distingue un gasto directo (`gasto`) de una deuda (`deuda`). Los
abonos quedan en `personal_expense_payments` y se gestionan en
`/api/capital/personal-expenses/<expense_id>/payments`.

Cuando `affects_plante` está activo, el cálculo incluye el gasto directo o los
abonos registrados de la deuda. El saldo pendiente sigue el historial de pagos.
Antes de modificar la fórmula, revisar `capital_service.py` junto a las rutas
de caja e inventario y el historial de §18 en [[context]].

## Escáner por cámara y PWA

`frontend/js/camera-scanner.js` expone `App.openCameraScanner`. Usa
`BarcodeDetector` cuando está disponible y carga `frontend/js/zxing.min.js`
como alternativa. Para probar la cámara desde el celular, abrir la app en HTTPS
y conceder permiso. `localhost` sirve en el propio equipo de desarrollo. El
service worker `monster-20261116a` incluye ambos scripts en la precarga.

## Migraciones de noviembre

Los nombres corresponden a archivos de `backend/db/migrations/`. La fecha del
archivo identifica el cambio. El estado aplicado debe comprobarse en cada base.

| Archivo | Qué cambia |
| --- | --- |
| `20261106_reclassify_pending_debt_sales.sql` | Reclasifica líneas de ventas históricas, vuelve a calcular la deuda pendiente y ajusta movimientos de caja elegibles. |
| `20261107_add_repair_types.sql` | Añade tipos de reparación al catálogo existente. |
| `20261107_business_expenses_and_debts.sql` | Extiende `personal_expenses` y crea `personal_expense_payments`. Incluye una actualización de datos y un bloque `DO $$`. |
| `20261108_add_device_repair_type.sql` | Vincula `devices.repair_type_id` con `repair_types`. |
| `20261109_add_sale_item_gift_deduction.sql` | Añade `sale_items.gift_deduction` y su restricción de valor no negativo. |
| `20261110_warranty_pre_system_and_repair_type.sql` | Permite `sale_id` nulo en garantías y añade `repair_type_id` e `is_pre_system`. Tiene transacción explícita. |
| `20261111_add_sale_trade_in.sql` | Vincula la venta con la compra de retoma y habilita `retoma` como método de pago en compras. |
| `20261112_add_device_supplier.sql` | Añade `supplier_id`, `supplier_name` e índice para equipos activos. |

Para una base existente, revisar primero qué cambios faltan, respaldar y probar
en una copia. Usar `psql -v ON_ERROR_STOP=1 -f <archivo.sql>` para ejecutar el
archivo completo si contiene bloques `DO $$` o maneja su propia transacción.
`apply_migration.py` divide el texto en cada punto y coma. `init_db.py` carga
un esquema que recrea las tablas y está destinado a bases nuevas o a reinicios
deliberados. Ver [[README_DB|Guía de PostgreSQL]] y
[[deploy/README|Guía de despliegue]].

## Pruebas manuales pendientes

1. En una base de desarrollo, comprobar `/api/health` y entrar con los roles
   involucrados. Verificar el alcance por tienda en las operaciones de escritura.
2. Con caja abierta, vender un equipo y recibir otro en retoma. Comparar lo
   cobrado en caja, el saldo impreso, el reporte por método de pago, el Plante,
   la compra vinculada y el estado del equipo. Anular una venta de prueba y
   revisar la reversión.
3. Ingresar equipos con proveedor y con deuda pendiente de definir. Verificar
   la asociación guardada y que la deuda aparezca en el flujo correspondiente.
4. Radicar una garantía de venta histórica, asociar un tipo de reparación y
   abrir su ticket. Intentar duplicar el reclamo abierto del mismo equipo.
5. Crear una deuda del negocio, registrar un abono parcial y comparar saldo y
   Plante. Revisar también un registro con `affects_plante` desactivado.
6. Probar cámara en el POS y en inventario desde el móvil. Comprobar lectura,
   carga de ZXing cuando corresponda y liberación de la cámara al cerrar.

La rama `main` de GitLab se verificó durante la revisión. El VPS, las migraciones
aplicadas y los resultados de estas pruebas siguen pendientes de confirmación.
