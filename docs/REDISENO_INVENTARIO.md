# Rediseño «Mostrador» — inventario de pantallas y controles

Rama: `rediseno-frontend`. Este inventario se sacó de los HTML antes de tocar nada y se
volvió a comparar al terminar: **ningún id, atributo `data-*`, botón, enlace, campo ni
formulario se perdió** (mismo número de controles por página y mismos ids que en `main`).

## Qué cambió

- `css/ui.css` (nuevo): capa final del sistema visual. Se carga después de `theme.css` en
  todas las pantallas. Pantalla clara, rojo solo para la acción principal, amarillo solo en
  el logotipo, etiquetas en minúscula normal, cifras sin monoespaciada, radios 6/8/12,
  controles de 38 px (44 px en táctil).
- Login reescrito (mismos ids: `login-form`, `login-email`, `login-password`,
  `btn-toggle-password`, `login-error`, `btn-login`). Ya no carga `loginplantilla.css`.
- Inicio: el estado del servidor pasa al final; se quitó el bloque «Estado del proyecto ·
  Fases 1-6» (texto interno del desarrollo, sin botones ni funciones).
- Se ocultan los antetítulos «Fase N» de cada página y el pie «v0.6 · Fase 6 de 6».
- `theme-color` y manifiesto en blanco, `sw.js` con versión nueva para refrescar la caché.
- Arreglos de paso: tarjetas lado a lado ya no se descuadran (`.card + .card`), la lista de
  productos del POS ya no aplasta las filas, iconos de las pestañas de Deudas visibles, y el
  formulario de proveedor ya no recarga la página al pulsar Enter (el `onsubmit` en línea lo
  bloqueaba el CSP).

## Acciones creadas por JavaScript

Los botones que los scripts dibujan en tablas y tarjetas (`data-action`) no se tocaron:
siguen con las mismas clases (`btn`, `btn-sm`, `btn-ghost`, `btn-danger`, …), que ahora
toman el estilo nuevo.

```
add-laptop-model adjust advance cancel confirm contact define del-laptop del-movement del-personal del-personal-report delete delete-category delete-product delete-store delete-user detail edit edit-category edit-laptop edit-product edit-store edit-user exchange history invoice labels min pay pay-personal reset-user return scan-cam scan-imei-cam ticket toggle-store toggle-user view view-personal-payments 
```

# Controles por pantalla

## 404.html — Esta página no existe

Scripts: 

- a `#` [/home] Volver al inicio
- a `#` [/login] Ir al login

## cash.html — Caja

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, cash.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
  - input[date] `#cash-date`
- button `#btn-cash-refresh`  Actualizar
- button `#btn-cash-open`  Abrir caja
- button `#btn-cash-income`  Registrar ingreso
- button `#btn-cash-expense`  Registrar egreso
- button `#btn-cash-close`  Cerrar caja
- button `#btn-cash-reopen`  Reabrir caja
- button `#btn-closings-refresh`  Actualizar

## catalog.html — Catálogo

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, catalog.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-catalog-refresh`  Actualizar
- button `#btn-new-category`  Nueva categoría
- button `#btn-new-product`  Nuevo producto
  - input[search] `#catalog-search`
- button `#btn-catalog-search-cam`  Escanear con cámara
  - select `#catalog-category-filter`
  - input[checkbox] `#catalog-low-stock`
  - input[checkbox] `#catalog-include-inactive`
- button `#btn-new-laptop-brand`  Nueva marca
- button `#btn-new-laptop-model`  Nuevo modelo

## dashboard.html — Dashboard

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, dashboard.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
  - select `#dashboard-days`
- button `#btn-dashboard-refresh`  Actualizar
- a `#` [/inventario] Ver
- a `#` [/caja] Ir a caja
- a `#` [/ventas/historial] Historial

## debts.html — Deudas y Proveedores

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, debts.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-debts-refresh`  Actualizar
- button `#btn-new-debt`  Nueva deuda
- button `#tab-btn-debts`  Deudas
- button `#tab-btn-suppliers`  Proveedores
- button `#tab-btn-closings`  Cuadre Pendientes
- button `#btn-cancel-debt-top`  Cancelar
- button `#`  Dispositivo
- button `#`  Producto
- button `#`  Otro objeto
  - select `#debt-device`
  - select `#debt-product`
  - input[text] `#debt-description`
- button `#btn-quick-new-supplier`  + Crear nuevo proveedor
  - select `#debt-creditor-person`
  - input[number] `#debt-amount`
  - input[date] `#debt-due-date`
  - input[text] `#debt-notes`
- button `#btn-cancel-debt`  Cancelar
- button `#btn-save-debt`  Guardar deuda
  - input[search] `#pending-search`
  - select `#pending-filter-supplier`
- button `#btn-clear-supplier-filter`  ✕
  - input[search] `#debt-search`
  - select `#debt-filter-supplier`
  - select `#debt-status`
- button `#btn-open-supplier-form`  + Nuevo proveedor
- button `#btn-cancel-supplier-top`  Cancelar
- **form** `#supplier-form`
  - select `#sup-doc-type`
  - input[text] `#sup-doc-num`
  - input[text] `#sup-name`
  - input[tel] `#sup-phone`
  - input[email] `#sup-email`
  - input[text] `#sup-address`
  - input[text] `#sup-notes`
- button `#btn-cancel-supplier`  Cancelar
- button `#btn-save-supplier`  Guardar proveedor
  - input[search] `#supplier-search`
  - input[date] `#closing-from`
  - input[date] `#closing-date`
- button `#btn-closing-refresh`  Ver el acumulado
- button `#btn-closing-save`  Guardar cierre
  - select `#closing-status`
  - textarea `#closing-notes`

## device_test.html — Prueba de impresión · MONSTER

Scripts: code128.js, device_test.js

- button `#btn-test-print`  Imprimir prueba
- button `#btn-test-confirm`  La prueba salió bien
- button `#btn-test-close`  Cerrar
- a `#` [/dispositivos] Volver a dispositivos

## devices.html — Dispositivos

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, pwa.js, devices.js

- a `#` [/home] MONSTERPOS
- button `#btn-devices-refresh`  Actualizar estado
  - select `#thermal_printer-select`
  - input[text] `#thermal_printer-name`
- button `#`  Detectar USB
- button `#`  Detectar serial
- button `#`  Guardar selección
- button `#`  Verificar conexión
- button `#`  Imprimir prueba
- button `#`  Quitar
  - select `#label_printer-select`
  - input[text] `#label_printer-name`
- button `#`  Detectar USB
- button `#`  Detectar serial
- button `#`  Guardar selección
- button `#`  Verificar conexión
- button `#`  Imprimir prueba
- button `#`  Quitar
  - select `#scanner-select`
  - input[text] `#scanner-name`
- button `#`  Detectar HID
- button `#`  Guardar selección
- button `#`  Verificar conexión
- button `#`  Probar escaneo
- button `#`  Quitar
  - input[text] `#scanner-test-input`
- button `#btn-devices-cam-icon`  Escanear con cámara
- button `#btn-devices-cam-test`  Probar cámara

## home.html — Hola, …

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, home.js, pwa.js

- a `#` [/home] MONSTERPOS
- a `#` [/ventas] Cobrar una venta
- a `#` [/ventas] Ventas Cobrar, imprimir comprobante y anular
- a `#` [/ventas/historial] Historial de ventas Tickets del día y anulaciones
- a `#` [/caja] Caja Apertura, movimientos y cierre
- a `#` [/reportes] Reportes Ventas, inventario y compras en CSV o Excel
- a `#` [/dashboard] Dashboard Cifras del negocio y tendencias
- a `#` [/inventario] Inventario Existencias por tienda y equipos con IMEI
- a `#` [/catalogo] Catálogo Categorías, productos y precios
- a `#` [/compras-usados] Compras de usados Ingreso de equipos de terceros y pago
- a `#` [/etiquetas] Etiquetas Code128 listo para imprimir
- a `#` [/dispositivos] Dispositivos Impresoras térmica y de etiquetas, escáner
- a `#` [/mantenimientos] Mantenimientos Servicio técnico, entregas y costos
- a `#` [/garantias] Garantías Recepción, diagnóstico y resoluciones
- a `#` [/prestamos] Préstamos Salidas temporales y traslados entre tiendas
- a `#` [/tecnicos] Técnicos Especialistas y tipos de reparación
- a `#quick-stores` [/tiendas] Tiendas Sedes activas y su inventario
- a `#` [/configuracion] Configuración Preferencias del sistema y respaldos
- button `#btn-change-password`  Cambiar clave
- a `#quick-users` [/usuarios] Gestionar usuarios
- button `#btn-health-refresh`  Reintentar

## inventory.html — Inventario

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, device-catalog.js, inventory.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-inventory-refresh`  Actualizar
- button `#btn-new-device`  Nuevo dispositivo
- button `#capital-tab-equipos`  Equipos
- button `#capital-tab-accesorios`  Accesorios
- button `#btn-capital-fix`  Capital adicional
- button `#btn-capital-income`  Agregar efectivo
- button `#btn-capital-expense`  Quitar efectivo
- button `#btn-capital-personal`  Agregar gasto
- button `#btn-capital-debt`  Agregar deuda
- a `#btn-personal-reports-link` [/reportes?tab=personal] Ver reportes de gastos
- button `#btn-personal-add`  + Agregar gasto
- button `#btn-debt-add`  + Agregar deuda
  - input[search] `#scan-input`
- button `#btn-scan-cam-icon`  Escanear con cámara
- button `#btn-scan-cam`  Cámara
- button `#btn-scan`  Buscar
- button `#tab-btn-stock`  Stock
- button `#tab-btn-devices`  Dispositivos
- button `#tab-btn-movements`  Movimientos
  - input[search] `#stock-search`
  - select `#stock-category`
  - input[checkbox] `#stock-low`
  - input[checkbox] `#stock-zero`
  - input[search] `#device-search`
  - select `#device-status`
  - select `#device-category`

## labels.html — Etiquetas

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, code128.js, labels.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-labels-refresh`  Actualizar
- button `#btn-print-labels`  Imprimir seleccionadas
  - select `#label-kind`
  - input[search] `#label-search`
- button `#btn-labels-cam`  Escanear con cámara
  - select `#label-size`
  - input[number] `#label-copies`
- button `#btn-select-all`  Seleccionar visibles
- button `#btn-clear-selection`  Limpiar selección

## loans.html — Préstamos

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, loans.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-loans-refresh`  Actualizar
- button `#btn-new-loan`  Nuevo préstamo
  - input[search] `#loan-search`
  - select `#loan-status`
  - select `#loan-type`
  - select `#loan-overdue`
- button `#btn-loans-clear`  Limpiar filtros

## login.html — Ventas, inventario por IMEI, servicio técnico y caja de tus tiendas.

Scripts: SweetAlert.js, app.js, login.js

- **form** `#login-form`
  - input[email] `#login-email`
  - input[password] `#login-password`
- button `#btn-toggle-password`  Ver
- button `#btn-login`  Entrar al sistema

## maintenance.html — Mantenimientos

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, maintenance.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-maintenance-refresh`  Actualizar
- button `#btn-new-maintenance`  Nuevo mantenimiento
- button `#btn-pending-refresh`  Actualizar
  - input[search] `#maintenance-search`
- button `#btn-maint-search-cam`  Escanear con cámara
  - select `#maintenance-status`
  - select `#maintenance-origin`
  - select `#maintenance-overdue`
- button `#btn-maintenance-clear`  Limpiar filtros

## offline.html — No hay red en este momento

Scripts: offline.js

- button `#btn-offline-retry`  Reintentar
- a `#` [/home] Ir al inicio

## purchases.html — Compras de usados

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, device-catalog.js, purchases.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-purchases-refresh`  Actualizar
- button `#btn-new-purchase`  Nueva compra
- button `#btn-cancel-purchase-top`  Cancelar
  - input[search] `#person-search`
- button `#btn-new-person`  Registrar persona nueva
- button `#btn-add-item`  Agregar equipo
  - select `#purchase-payment`
  - input[text] `#purchase-notes`
- button `#btn-cancel-purchase`  Cancelar
- button `#btn-save-purchase`  Guardar compra
  - input[search] `#purchase-search`

## reports.html — Reportes

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, reports.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#tab-business-reports`  Reportes del negocio
- button `#tab-personal-reports`  Gastos del negocio
  - select `#report-type`
  - input[date] `#report-from`
  - input[date] `#report-to`
  - select `#report-group`
- button `#btn-report-apply`  Aplicar
- button `#btn-report-reset`  Mes actual
- button `#btn-export-csv`  Exportar CSV
- button `#btn-export-xlsx`  Exportar Excel
  - input[date] `#personal-report-from`
  - input[date] `#personal-report-to`
  - select `#personal-report-affects`
- button `#btn-personal-report-apply`  Aplicar
- button `#btn-personal-report-reset`  Mes actual
- button `#btn-personal-export-csv`  Exportar CSV
- button `#btn-personal-export-xlsx`  Exportar Excel

## sales.html — Punto de venta

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, device-catalog.js, sales.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- a `#` [/ventas/historial] Historial
- button `#btn-sales-refresh`  Actualizar
- button `#pos-mobile-cart-btn`  🛒 0 artículos en el carrito $ 0 →
  - input[text] `#pos-scan`
- button `#btn-pos-cam-icon`  Escanear con cámara
- button `#btn-pos-cam`  Cámara
- button `#btn-pos-scan`  Agregar
  - input[search] `#pos-search`
- button `#`  Todo
- button `#`  Equipos
- button `#`  Productos
- button `#pos-prev`  Anterior
- button `#pos-next`  Siguiente
- button `#btn-add-trade-in`  + Recibir equipo usado (Retoma)
- button `#btn-edit-trade-in`  Editar
- button `#btn-remove-trade-in`  Quitar
  - input[text] `#cart-talonario`
  - select `#cart-payment`
  - input[text] `#cart-notes`
  - input[text] `#mixed-cash`
  - input[text] `#mixed-card`
- button `#btn-add-transfer`  Agregar transferencia
  - input[search] `#buyer-search`
- button `#btn-new-buyer`  Registrar cliente
- button `#btn-clear-cart`  Limpiar
- button `#btn-checkout`  Cobrar

## sales_history.html — Historial de ventas

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, sales_history.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-history-refresh`  Actualizar
- a `#` [/ventas] Nueva venta
  - input[search] `#history-search`
- button `#btn-history-search-cam`  Escanear con cámara
  - select `#history-status`
  - select `#history-payment`
  - input[date] `#history-from`
  - input[date] `#history-to`
- button `#btn-history-clear`  Limpiar filtros

## settings.html — Configuración

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, pwa.js, settings.js

- a `#` [/home] MONSTERPOS
  - select `#settings-store`
- button `#btn-settings-refresh`  Actualizar
- **form** `#settings-print-form`
  - input[radio] `#ticket-width`
  - input[radio] `#ticket-width`
  - input[number] `#settings-warranty-days`
  - textarea `#settings-warranty`
- button `#btn-save-print`  Guardar impresión
- button `#btn-open-receipt-example`  Probar con una venta
  - select `#settings-label-size`
- button `#btn-save-label`  Guardar etiqueta

## stores.html — Tiendas

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, stores.js, pwa.js

- a `#` [/home] MONSTERPOS
- button `#btn-new-store`  Nueva tienda
- button `#btn-refresh-stores`  Actualizar

## suppliers.html — Proveedores

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, suppliers.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-suppliers-refresh`  Actualizar
- button `#btn-open-supplier-form`  + Nuevo proveedor
- button `#btn-cancel-supplier-top`  Cancelar
- **form** `#supplier-form`
  - select `#sup-doc-type`
  - input[text] `#sup-doc-num`
  - input[text] `#sup-name`
  - input[tel] `#sup-phone`
  - input[email] `#sup-email`
  - input[text] `#sup-address`
  - input[text] `#sup-notes`
- button `#btn-cancel-supplier`  Cancelar
- button `#btn-save-supplier`  Guardar proveedor
  - input[search] `#supplier-search`

## technicians.html — Técnicos y reparaciones

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, technicians.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-technicians-refresh`  Actualizar
- button `#btn-new-technician`  Nuevo técnico
- button `#`  Técnicos
- button `#`  Tipos de reparación
  - input[search] `#technician-search`
  - select `#technician-active`
- button `#btn-technician-clear`  Limpiar
- button `#btn-new-repair-type`  Nuevo tipo
  - input[search] `#repair-search`
  - select `#repair-active`
- button `#btn-repair-clear`  Limpiar

## users.html — Usuarios y roles

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, users.js, pwa.js

- a `#` [/home] MONSTERPOS
- button `#btn-refresh-users`  Actualizar
- button `#btn-new-user`  Nuevo usuario
  - select `#filter-store`
  - select `#filter-role`
  - input[search] `#filter-search`
  - select `#filter-active`

## warranties.html — Garantías

Scripts: SweetAlert.js, camera-scanner.js, app.js, shell.js, alerts.js, warranties.js, pwa.js

- a `#` [/home] MONSTERPOS
  - select `#page-store`
- button `#btn-gar-refresh`  Actualizar
- button `#btn-new-claim`  Recibir equipo
- button `#btn-cancel-claim-top`  Cancelar
  - input[checkbox] `#gar-pre-system`
  - input[text] `#gar-code`
- button `#btn-gar-cam-icon`  Escanear con cámara
- button `#btn-gar-cam`  Cámara
- button `#btn-gar-lookup`  Buscar
  - input[text] `#gar-brand`
  - input[text] `#gar-model`
  - input[text] `#gar-color`
  - input[number] `#gar-memory`
  - select `#gar-category`
  - input[number] `#gar-purchase-price`
  - input[checkbox] `#gar-allow-expired`
  - select `#gar-person`
  - input[text] `#gar-customer`
  - select `#gar-repair-type`
  - textarea `#gar-fault`
  - input[text] `#gar-notes`
- button `#btn-cancel-claim`  Cancelar
- button `#btn-save-claim`  Guardar y ticket
  - input[search] `#gar-search`
  - select `#gar-status`

# Temas de color

- Botón de paleta en la barra superior (`#btn-theme`, lo crea `js/theme.js`): Monster (rojo,
  el de siempre), Verde, Rosado, Amarillo, Gris formal y Oscuro.
- El tema se guarda en el navegador de cada equipo (`localStorage`, clave `monster-theme`),
  no en el servidor. `js/theme.js` se carga en el `<head>` sin `defer` para aplicar el tema
  antes de pintar.
- Los temas viven en `css/ui.css` como bloques `html[data-theme="..."]` que redefinen los
  tokens. Los errores y alertas siguen en rojo en todos los temas (`--danger`).
- El bloque «Tema oscuro: colores claros fijos…» de `ui.css` se generó con un script que
  pasa a tokens los colores claros escritos a mano en `styles.css` y `theme.css`. Etiquetas,
  tickets e impresión quedan en blanco a propósito (son papel).
