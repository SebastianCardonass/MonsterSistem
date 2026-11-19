---
up: "[[MONSTER]]"
tags:
  - monster
  - pruebas
  - fase-5
aliases:
  - Pruebas Fase 5
---

# Pruebas — Fase 5

Objetivo: comprobar dashboard, caja, reportes y exportaciones antes de avanzar a
la Fase 6.

## 0. Preparación

1. PostgreSQL 16 encendido y base creada:

   ```powershell
   python backend/db/init_db.py
   ```

2. Flask levantado:

   ```powershell
   python backend/python/app.py
   ```

3. Abre <http://127.0.0.1:5000/login> y usa las credenciales del `README.md`.

4. Para la validación automatizada se usó una base separada `monster_test` y el
   servidor de prueba en el puerto `5056`, sin tocar la base de desarrollo:

   ```powershell
   $env:DATABASE_URL='postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_test'
   .\.venv\Scripts\python.exe backend\db\init_db.py --seed-only --skip-create
   $env:PORT='5056'
   .\.venv\Scripts\python.exe backend\python\app.py
   ```

---

## 1. Prueba automática de API

La regresión `regression_phase5.py` se ejecutó contra PostgreSQL 16.15, base
`monster_test`, servidor Flask en `127.0.0.1:5056` y el seed de la fase. Valida
**197 comprobaciones** de permisos, dashboard, caja, reportes y exportaciones.

```powershell
# En otra terminal, con el servidor de prueba ya levantado:
.\.venv\Scripts\python.exe C:\ruta\regression_phase5.py
```

Resultado de la última ejecución: **197 checks, 0 fallos**.

Cobertura principal:

| Bloque | Qué valida |
|---|---|
| Autenticación | Sin sesión, `dashboard`, `cash/current` y `reports/sales` responden `401`. |
| Permisos de vendedor | `dashboard` responde `200`; caja, reportes y exportaciones responden `403`; tampoco puede abrir, mover, cerrar ni reabrir caja. |
| Aislamiento por tienda | Administrador 1 recibe `403` en dashboard, caja, reportes y exportaciones de la tienda 2. Cada administrador resuelve su propia tienda al omitir `store_id`. |
| Dashboard | Alcance “Todas las tiendas” y por tienda, coherencia entre superadministrador y administrador, tendencia de 7/30/31 días, medios de pago, alertas, bajo mínimo, top productos, ventas recientes, ticket promedio y caja abierta. |
| Dashboard y roles | Administrador recibe costo y utilidad; vendedor los recibe en `null`, igual que costo y valor de inventario. |
| Dashboard y validaciones | `days=99` se limita a 31, `days=0` usa 7 y `days=abc` devuelve `400`. |
| Caja: consulta | Estado abierto, `can_open`/`can_close`/`can_reopen`, efectivo esperado = apertura + ingresos − egresos, ventas por medio y movimientos. |
| Caja: apertura | Fecha inválida `400`, fecha futura `422`, apertura duplicada de hoy y de ayer `409`, apertura de fecha anterior `201`. |
| Caja: movimientos | Concepto corto `422`, monto cero `422`, tipo inválido `422`, método distinto de efectivo `422`, tienda ajena `403`, sin apertura `409`. Ingreso y egreso `201` con efecto correcto en totales. |
| Caja: cierre | Conteo negativo `422`, cierre exacto sin diferencia, bloqueo de movimientos tras cerrar `409`, cierre duplicado `409`, foto de ventas por medio. |
| Caja: reapertura | Motivo corto `422`, reapertura `200`, motivo guardado, estado `reabierta`, segundo cierre con faltante de −1.000 y un solo registro por fecha. |
| Caja: seed | Caja de ayer cerrada, esperado 202.000, contado 197.000, diferencia −5.000, egreso y venta en efectivo entre los movimientos. |
| Caja: historial | Movimientos por rango, rango invertido `422`, cierres ordenados y límite respetado. |
| Reportes de ventas | Título, rango del mes, columnas, total = suma de filas, conteo, desglose, efectivo + transferencia + tarjeta = total y mixto como dato adicional. |
| Agrupaciones | Por día, medio de pago, vendedor y producto; etiquetas en español; agrupación inválida `422`. |
| Validaciones de reportes | Rango invertido `422`, más de 366 días `422`, fecha inválida `400`. |
| Inventario | Filas de productos, bajo mínimo coherente, costo y valor por fila, y resumen que incluye equipos. |
| Compras | Total = suma de filas, conteo = filas y rango sin datos vacío. |
| Mantenimientos y préstamos | Conteo = filas, columnas de estado y días abiertos, datos por tienda. |
| Reporte de caja | Cierres = filas, diferencia total = suma de filas, incluye ayer y hoy con sus valores del seed. |
| Exportaciones CSV | `200`, `text/csv`, BOM UTF-8, separador `;`, título, `attachment` y extensión `.csv`. |
| Exportaciones XLSX | Los seis reportes responden `200`, firma `PK`, `spreadsheetml` y descarga correcta. |
| Alcance de exportación | Superadministrador exporta “Todas las tiendas”; administrador 2 solo “Monster Norte”. |
| Exportaciones inválidas | Formato `pdf` y reporte desconocido devuelven `422`. |

> La regresión modifica datos (abre y cierra cajas, crea movimientos y deja un
> cierre adicional). Al terminar hay que volver a ejecutar el seed para dejar la
> base de prueba limpia.

---

## 2. Verificación visual (Chrome real)

La interfaz se controló con Playwright usando el Chrome instalado
(`channel="chrome"`, headless), sin descargar navegadores adicionales.

- Viewports: **390×844** (iPhone) y **1440×900** (escritorio).
- **144 comprobaciones, 0 fallos.**
- Cero desbordes horizontales de página en `/dashboard`, `/caja` y `/reportes`,
  también con la fecha anterior y para el superadministrador.
- Dashboard: KPIs con valor, gráfico de tendencia con barras visibles, cambio a
  14 días, medios de pago, inventario y operación numéricos, top productos,
  ventas recientes, estado de caja y utilidad visible para administradores.
- Caja: estado, apertura, efectivo esperado, ventas por medio, movimientos,
  historial de cierres, botones según el estado y reapertura visible en una fecha
  cerrada. Los modales de ingreso y cierre caben en el viewport y el cierre
  propone el efectivo esperado.
- Reportes: resumen, tabla, alcance, desglose, cambio a inventario y caja, y
  descargas reales de CSV y XLSX.
- Roles: administrador ve Dashboard, Caja y Reportes; vendedor solo Dashboard y
  no ve utilidad, costo, valor de inventario ni tarjeta de caja.
- Vendedor: al entrar a `/caja` o `/reportes` aparece “Acceso restringido” y
  vuelve a `/home`.
- Superadministrador: alcance “Todas las tiendas”, selector de tienda visible y
  datos en las tres pantallas.
- Pie de página “Fase 5 de 6” en las pantallas autenticadas.
- Sin errores de consola en ninguna pantalla ni rol probado.

Capturas de la ejecución en
`C:\Users\jhoan\AppData\Local\Temp\opencode\shots` (carpeta temporal de la
validación, no forma parte del entregable).

---

## 3. Estado esperado del seed

Después de ejecutar `seed.sql`:

- 2 tiendas: Monster Centro (`CEN`) y Monster Norte (`NOR`).
- 47 ventas completadas y 1 cierre de caja.
- Aperturas de hoy:
  - Monster Centro: **200.000**, administrador 1;
  - Monster Norte: **150.000**, administrador 2.
- Apertura de ayer en Monster Centro: **200.000**, con un egreso de **20.000**
  por bolsas y empaques.
- Cierre de ayer en Monster Centro:
  - efectivo esperado **202.000**;
  - efectivo contado **197.000**;
  - diferencia **−5.000**;
  - estado `cerrada`.
- Las ventas en efectivo y la parte en efectivo de los pagos mixtos generan
  movimientos de caja `ingreso` con `reference_type="sale"`, de modo que el
  efectivo esperado coincide con los movimientos.
- Hoy no hay cierre: la caja de Monster Centro y Monster Norte está abierta y
  permite ingresos, egresos y cierre.

---

## 4. Dashboard (manual)

1. Entra como `admin1@monster.test` y abre **Dashboard**.
2. Verifica los KPIs: ventas de hoy, ventas del mes, ticket promedio, efectivo
   del mes y ventas anuladas.
3. Comprueba que **Utilidad** y **Costo estimado** tienen valor.
4. Cambia la tendencia a 14 y 30 días: deben aparecer más barras y actualizarse
   el total del periodo.
5. Revisa medios de pago, inventario (equipos en stock, en servicio, prestados,
   unidades y bajo mínimo), operación (mantenimientos, préstamos y alertas) y la
   tarjeta de caja del día.
6. Revisa top productos, ventas recientes y la lista de bajo mínimo.
7. Entra como `vendedor1@monster.test`: debe ver el dashboard sin utilidad, sin
   costo, sin valor de inventario y sin tarjeta de caja.
8. Entra como `superadministrador`: debe ver “Todas las tiendas” y poder cambiar
   de tienda con el selector.

---

## 5. Caja (manual)

1. Como `admin1@monster.test`, abre **Caja**. La fecha debe ser hoy y el estado
   **Caja abierta**.
2. Verifica apertura, ventas en efectivo, ingresos, egresos y efectivo esperado.
3. Pulsa **Ingreso**, registra un concepto de al menos 3 caracteres y un monto:
   el ingreso debe sumar al efectivo esperado y aparecer en movimientos.
4. Pulsa **Egreso** con un monto válido: debe restar del efectivo esperado.
5. Intenta registrar un movimiento con método distinto de efectivo: debe
   rechazarse (`422`).
6. Pulsa **Cerrar caja**: el conteo propuesto debe ser el efectivo esperado.
   Cierra con un valor distinto para ver la diferencia (negativa en rojo,
   positiva en verde).
7. Con la caja cerrada, intenta registrar un movimiento: debe responder `409`.
8. Pulsa **Reabrir caja**, escribe un motivo de 5 a 500 caracteres y confirma:
   el estado debe ser **Reabierta**, el motivo debe verse en el detalle y los
   movimientos deben volver a estar habilitados.
9. Vuelve a cerrar: debe conservarse un solo cierre para la fecha.
10. Cambia a la fecha de ayer: debe mostrar **Caja cerrada**, esperado 202.000,
    contado 197.000 y diferencia −5.000.
11. Entra como `vendedor1@monster.test`: **Caja** no debe aparecer en el menú y
    `/caja` debe mostrar “Acceso restringido” y volver a `/home`.
12. Como `admin2@monster.test`, verifica que la apertura de hoy es 150.000 y que
    no puedes operar la caja de Monster Centro (`403`).

---

## 6. Reportes y exportaciones (manual)

1. Como administrador, abre **Reportes**. Debe cargar **Ventas** del mes actual.
2. Revisa el resumen, la tabla y el desglose por medio de pago.
3. Cambia la agrupación a **Medio de pago**, **Vendedor** y **Producto**: la tabla
   debe cambiar y mantener el mismo total.
4. Cambia el rango de fechas y pulsa **Aplicar**. Prueba un rango invertido: debe
   mostrar un error claro.
5. Revisa **Inventario**, **Compras**, **Mantenimientos**, **Préstamos** y
   **Caja**. En inventario, el resumen de costo y valor incluye equipos.
6. Pulsa **Exportar CSV**: debe descargarse un archivo con BOM UTF-8 y separador
   `;`, legible en Excel en español.
7. Pulsa **Exportar Excel**: debe descargarse un `.xlsx` con el mismo contenido.
8. Como superadministrador, deja “Todas las tiendas” y exporta: el archivo debe
   indicar ese alcance. Elige una tienda y comprueba que el archivo cambia.
9. Como `admin2@monster.test`, exporta ventas: solo debe contener **Monster
   Norte**.
10. Entra como vendedor: **Reportes** no debe aparecer y `/reportes` debe mostrar
    “Acceso restringido” y volver a `/home`.

---

## 7. Permisos y seguridad

| Acción | superadministrador | administrador | vendedor |
|---|---|---|---|
| Ver dashboard (`dashboard`) | Sí | Sí (su tienda) | Sí (su tienda) |
| Ver costo y utilidad | Sí | Sí (su tienda) | No |
| Operar caja (`cash`) | Sí (cualquier tienda) | Sí (su tienda) | No |
| Abrir, mover, cerrar y reabrir caja | Sí | Sí (su tienda) | No |
| Ver reportes (`reports`) | Sí (todas o una tienda) | Sí (su tienda) | No |
| Exportar CSV/XLSX | Sí | Sí (su tienda) | No |

- Todas las operaciones de escritura de caja exigen CSRF.
- El backend valida rol y tienda en cada endpoint; no se confía en el menú ni en
  el `store_id` enviado por el navegador.
- Una tienda ajena devuelve `403`; una fecha inválida devuelve `400`; un estado
  o transición inválida devuelve `409` o `422` según el caso.
- Las exportaciones responden `Cache-Control: no-store` y no exponen datos de
  otra tienda.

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
| Fase 5 API | 197 | 0 |
| Visual Fase 5 | 144 | 0 |

Después de la regresión, volver a dejar la base de prueba limpia:

```powershell
$env:DATABASE_URL='postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_test'
.\.venv\Scripts\python.exe backend\db\init_db.py --seed-only --skip-create
```

---

## 9. Criterio de aceptación de la fase

- [ ] Dashboard con ventas de hoy y del mes, ticket promedio, tendencia, medios de
      pago, inventario, operación, alertas, caja, top productos, ventas recientes
      y bajo mínimo.
- [ ] Costo y utilidad visibles solo para superadministrador y administrador.
- [ ] Caja por tienda y fecha con apertura, ingresos, egresos, cierre y
      reapertura con motivo.
- [ ] Efectivo esperado = apertura + ingresos en efectivo − egresos en efectivo.
- [ ] Caja cerrada rechaza movimientos; un solo cierre por fecha.
- [ ] Reportes de ventas, inventario, compras, mantenimientos, préstamos y caja.
- [ ] Exportaciones CSV (UTF-8 con BOM, `;`) y XLSX con los mismos filtros.
- [ ] Superadministrador agrega todas las tiendas o filtra una; administrador solo
      la suya; vendedor sin acceso a caja ni reportes.
- [ ] Sin scroll horizontal de página en móvil ni escritorio.
- [ ] Sin errores de consola ni archivos temporales en la entrega.
