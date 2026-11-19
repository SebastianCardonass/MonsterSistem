---
up: "[[MONSTER]]"
tags:
  - monster
  - pruebas
  - fase-3
aliases:
  - Pruebas Fase 3
---

# Pruebas — Fase 3

Objetivo: comprobar punto de venta, comprobante, historial, anulaciones y
permisos antes de avanzar a la Fase 4.

## 0. Preparación

1. PostgreSQL encendido y base creada:

   ```powershell
   python backend/db/init_db.py
   ```

2. Flask levantado:

   ```powershell
   python backend/python/app.py
   ```

3. Abre <http://127.0.0.1:5000/login> y usa las credenciales del `README.md`.

4. Para el comprobante de 58 mm, ajusta `TICKET_WIDTH_MM=58` en `.env` y reinicia
   Flask. El valor por defecto es `80`.

---

## 1. Prueba automática (PostgreSQL temporal)

El arnés `monster_phase3_test.py` crea una instancia PostgreSQL 16 temporal,
ejecuta `schema.sql` y `seed.sql`, levanta la app Flask de prueba y valida
**158 comprobaciones** de endpoints, permisos, aislamiento por tienda, ventas,
comprobantes, historial, anulaciones y auditoría.

```powershell
# Requiere pgserver instalado en el .venv de desarrollo
.\.venv\Scripts\python.exe C:\ruta\monster_phase3_test.py
```

Resultado de la última ejecución: **158 checks, 0 fallos**.

Cobertura principal:

| Bloque | Qué valida |
|---|---|
| Páginas | `/ventas`, `/ventas/historial`, JS y CSS de la fase responden 200. |
| Permisos | Vendedor vende y consulta; no anula (`403`). Administrador anula solo en su tienda. Superadministrador requiere tienda para vender. |
| Tienda | Cada rol solo opera sobre su tienda; el POS no acepta `store_id` ajeno (`403`). |
| Catálogo POS | Solo productos `por_cantidad` con stock, equipos `en_stock`, precio del servidor. |
| Escaneo | IMEI, código de barras, código desconocido `404`, vendido `409`, sin stock `409`, producto serializado `422`. |
| Venta de productos | Subtotal y total, descuento, stock descontado, movimiento `salida`, ingreso de caja solo en efectivo. |
| Venta de equipos | Cliente anidado creado, equipo `vendido`, evento `venta`, pago mixto y egreso/caja por la parte en efectivo. |
| Validaciones | Equipo sin cliente `422`, descuento excesivo `422`, cantidad inválida `422`, stock insuficiente `409`, más de 100 ítems `422`. |
| Comprobante | HTML, número correlativo, cliente, IMEI, pago traducido, garantía, `?auto=1`, `no-store`, acceso por rol y tienda. |
| Historial | Filtros por tienda, estado, pago, fechas, texto (comprobante, IMEI, documento), límite y detalle. |
| Anulación | Motivo 5–500, cambio a `anulada`, equipo a `en_stock`, stock repuesto, movimientos `devolucion`, evento `anulacion`, egreso de caja, segunda anulación `409`. |
| Secuencia | `invoice_sequences` continúa después de cada venta. |
| Auditoría | `create_sale` y `cancel_sale` registrados. |

> La instancia embebida no incluye la base de datos de zonas horarias; el arnés
> sustituye `America/Bogota` por `UTC` solo en su copia del `seed.sql`. Por eso
> las horas que muestra el comprobante en la prueba automática están en UTC. El
> archivo entregado conserva `America/Bogota`.

---

## 2. Verificación visual (Chrome headless)

Con el mismo PostgreSQL temporal se levantó la app en el puerto 5055 y se
controló Chrome por DevTools Protocol, sin dependencias adicionales.

- Viewports: **390×844** (iPhone) y **1440×900** (escritorio).
- **67 comprobaciones, 0 fallos.**
- Cero desbordes horizontales de página en `/ventas`, `/ventas/historial` y el
  comprobante.
- Menú lateral: visible en escritorio, se pliega con animación, guarda la
  preferencia y muestra la tienda activa del POS/historial.
- Carrito: dos clics en un producto suman una fila, botón `+` actualiza la
  cantidad, el descuento por artículo resta del total y el total del cobro se
  sincroniza.
- Pago mixto: aviso rojo con un solo método, verde al sumar exactamente el total.
- Cobro completo desde la interfaz: modal de venta registrada con comprobante
  `CEN-…`, carrito limpio y comprobante abierto después.
- Historial: rango de últimos 30 días, fechas y tienda en una línea, botones de
  anulación visibles para superadministrador, tabla con scroll interno en móvil.
- Modales: detalle de venta (tabla de ítems sin scroll horizontal en escritorio,
  con scroll interno en móvil) y anulación con motivo.
- Comprobante: ancho de 80 mm (302 px), sin desborde y con encabezado de la
  tienda.

---

## 3. Punto de venta (manual)

1. Entra como `vendedor1@monster.test` y abre **Ventas**.
2. El selector de tienda debe quedar fijado en Monster Centro; no debe existir
   la opción **Todas las tiendas**.
3. Escanea el IMEI de un equipo en stock: debe aparecer en el carrito.
4. Escanea el mismo IMEI otra vez: aviso de que ya está en la venta.
5. Escanea un código de barras de producto y ajusta la cantidad con `+`/`−`.
6. Intenta superar el stock: aviso con las unidades disponibles.
7. Aplica un descuento a un artículo; el total debe bajar y el resumen de
   descuentos debe sumar lo aplicado. Intenta un descuento mayor al valor del
   artículo: debe ajustarse al valor de la línea. En un equipo, cambia el precio
   de venta y verifica que el total use el precio editado.
8. Con un equipo en el carrito y sin cliente, pulsa **Cobrar**: debe exigir
   cliente.
9. Busca un cliente por cédula o regístralo con **Registrar cliente**.
10. Selecciona **Mixto** y reparte el total en dos métodos: la suma debe coincidir
    exactamente; con un solo método o suma distinta debe impedir el cobro.
11. Cobra y confirma: aparece el número de comprobante y la opción de imprimir.
12. Repite una venta solo con productos: no debe exigir cliente.
13. Cambia de tienda (superadministrador): el carrito debe limpiarse y el catálogo
    recargarse.

---

## 4. Comprobante

1. Desde el modal de venta o desde **Historial → Ticket**, abre el comprobante.
2. Debe mostrar tienda, NIT/código, fecha, vendedor, cliente, ítems con IMEI o
   SKU, subtotal, descuento, total, pago y desglose si es mixto.
3. La garantía y el pie **Gracias por su compra** deben estar presentes.
4. Pulsa **Imprimir**: se abre el diálogo del navegador con el ancho configurado.
5. Con `?auto=1` el diálogo debe abrirse automáticamente.
6. Abre el comprobante como administrador de otra tienda: debe responder `403`.
7. Sin sesión debe redirigir a `/login`.

---

## 5. Historial y filtros

1. Abre **Historial** como superadministrador: debe incluir ventas de ambas
   tiendas cuando el selector está en **Todas las tiendas**.
2. Como administrador o vendedor, solo debe mostrar su tienda.
3. Verifica el rango por defecto: últimos 30 días.
4. Filtra por estado (`Completada`, `Anulada`) y por método de pago.
5. Busca por número de comprobante, cédula, nombre, IMEI y descripción.
6. Cambia las fechas y pulsa **Limpiar filtros**: deben borrarse los filtros y las
   fechas.
7. Abre **Ver**: el detalle debe incluir cliente, vendedor, ítems, descuentos,
   total y datos de anulación si aplica.
8. En móvil, la tabla se desplaza dentro de su tarjeta sin mover la página.

---

## 6. Anulación

1. Como **vendedor**, el botón **Anular** no debe aparecer; la API debe responder
   `403`.
2. Como administrador de la tienda, pulsa **Anular** en una venta completada.
3. Escribe un motivo de menos de 5 caracteres: debe rechazarse.
4. Confirma con un motivo válido:
   - la venta pasa a **Anulada** y muestra motivo, usuario y fecha;
   - los equipos vuelven a `en_stock` y pueden venderse de nuevo;
   - el stock de productos se repone;
   - se registra un egreso de caja por la parte en efectivo;
   - se crean movimientos `devolucion` y eventos `anulacion`.
5. Intenta anular la misma venta otra vez: `409`.
6. Una venta por transferencia no debe generar movimientos de caja al anularse.
7. Abre el comprobante anulado: debe indicar **Venta anulada** y el motivo.

---

## 7. Permisos y seguridad

| Acción | superadministrador | administrador | vendedor |
|---|---|---|---|
| Ver POS e historial (`sales`) | Sí | Sí | Sí |
| Vender en cualquier tienda | Sí (elige tienda) | No | No |
| Anular venta (`sales_cancel`) | Sí | Sí (su tienda) | No |
| Ver comprobante | Sí | Su tienda | Su tienda |

- El precio siempre lo define el servidor (`sale_price` del equipo,
  `suggested_price` del producto); el navegador no puede alterarlo.
- Los endpoints de venta y el comprobante responden `Cache-Control: no-store`.
- Los errores de API devuelven JSON en español; las páginas HTML muestran una
  pantalla de error en lugar de JSON.

---

## 8. Verificación técnica rápida

```powershell
# Sintaxis Python
.\.venv\Scripts\python.exe -m compileall -q backend

# Sintaxis JavaScript
Get-ChildItem frontend\js\*.js | ForEach-Object { node --check $_.FullName }

# JSON
Get-ChildItem json\*.json | ForEach-Object {
  .\.venv\Scripts\python.exe -c "import json,sys; json.load(open(sys.argv[1], encoding='utf-8'))" $_.FullName
}
```

Regresiones de la misma ejecución:

| Fase | Checks | Fallos |
|---|---|---|
| Fase 1 | 75 | 0 |
| Fase 2 | 92 | 0 |
| Fase 3 | 158 | 0 |
| Visual Fase 3 | 67 | 0 |

---

## 9. Criterio de aceptación de la fase

- [ ] POS con búsqueda, pestañas, escaneo y carrito con cantidades.
- [ ] Cliente obligatorio solo para equipos serializados.
- [ ] Descuento por artículo, precio editable del equipo y pago simple/mixto
      validados en servidor.
- [ ] Comprobante correlativo por tienda, imprimible en 58/80 mm.
- [ ] Historial con filtros, estadísticas, detalle y ticket.
- [ ] Anulación con motivo, devolución de stock, caja y trazabilidad.
- [ ] Permisos `sales` y `sales_cancel` y aislamiento por tienda.
- [ ] Sin scroll horizontal de página en móvil ni escritorio.
- [ ] Sin errores de sintaxis ni archivos temporales en la entrega.
