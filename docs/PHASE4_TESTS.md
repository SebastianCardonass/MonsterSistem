---
up: "[[MONSTER]]"
tags:
  - monster
  - pruebas
  - fase-4
aliases:
  - Pruebas Fase 4
---

# Pruebas — Fase 4

Objetivo: comprobar mantenimientos, técnicos, tipos de reparación, préstamos y
alertas antes de avanzar a la Fase 5.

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

La regresión `regression_phase4.py` se ejecutó contra PostgreSQL 16.15, base
`monster_test`, servidor Flask en `127.0.0.1:5056` y el seed de la fase. Valida
**95 comprobaciones** de permisos, aislamiento por tienda, CRUD, flujos de estado
y alertas.

```powershell
# En otra terminal, con el servidor de prueba ya levantado:
.\.venv\Scripts\python.exe C:\ruta\regression_phase4.py
```

Resultado de la última ejecución: **95 checks, 0 fallos**.

Cobertura principal:

| Bloque | Qué valida |
|---|---|
| Permisos | Vendedor recibe `403` en mantenimientos, técnicos y tipos; sí consulta alertas y personas. Administrador no accede a órdenes ni préstamos de otra tienda. |
| Opciones | Tienda 1 y tienda 2 devuelven equipos `en_stock`, técnicos activos y tipos activos. |
| Técnicos | Alta, nombre duplicado `409`, edición, activación/desactivación, borrado lógico, borrado inexistente `404`, tienda ajena `403`. |
| Tipos de reparación | Alta, duplicado `409`, edición de horas, vendedor `403`, borrado lógico, borrado inexistente `404`. |
| Mantenimiento | Alta, equipo pasa a `en_servicio`, cancelación con motivo corto `422`, cancelación válida, equipo vuelve a `en_stock`, devolver una orden cancelada `409`. |
| Mantenimiento (continuación) | Posponer al pasado `422`, contacto con nota corta `422`, contacto válido, aplazamiento válido, costo negativo `422`, devolución con costo, segunda devolución `409`, orden ajena `403`. |
| Préstamos a persona | Vendedor crea el préstamo, el equipo pasa a `prestado`, vendedor no puede devolverlo (`403`), administrador lo devuelve y el equipo vuelve a `en_stock`. |
| Préstamos entre tiendas | Vendedor no puede crearlo (`403`); administrador lo crea y queda `pendiente_recepcion`; origen no confirma (`403`); destino confirma; el equipo cambia de tienda; cancelar abierto `409`; devolución regresa el equipo al origen. |
| Cancelación de traslado | Segundo traslado pendiente, cancelación con motivo válido, equipo vuelve a stock en origen. |
| Validaciones de préstamo | Stock insuficiente `409`, persona nueva creada desde el préstamo, préstamo con ítems válidos. |
| Alertas | Superadministrador ve 2 alertas semilla; tienda 1 y vendedor 1 no tienen; administrador 2 ve 2; claves `maintenance:2` y `loan:2`. |
| Estado de alerta | Contacto, posposición con fecha futura, ocultamiento, resolución, estado por usuario, estado inválido `422`, posposición sin fecha `422`, alerta ajena `403`, clave malformada `404`. |

> La regresión modifica datos (crea técnicos, órdenes, préstamos y estados de
> alerta). Al terminar hay que volver a ejecutar el seed para dejar la base de
> prueba limpia.

---

## 2. Verificación visual (Chrome real)

La interfaz se controló con Playwright usando el Chrome instalado
(`channel="chrome"`, headless), sin descargar navegadores adicionales.

- Viewports: **390×844** (iPhone) y **1440×900** (escritorio).
- **102 comprobaciones, 0 fallos.**
- Cero desbordes horizontales de página en `/mantenimientos`, `/tecnicos` y
  `/prestamos`.
- Todos los modales de alta, detalle, contacto, aplazamiento, devolución y
  alertas caben dentro del viewport y su contenido no desborda.
- Mantenimientos: estadísticas numéricas, tabla, detalle con estado, condición,
  color, memoria y batería, formulario con equipo, técnico, reparación y horas.
- Técnicos: pestañas, tabla de técnicos, tabla de tipos de reparación y modal de
  alta.
- Préstamos: estadísticas, detalle con ítems e historial, formulario con búsqueda
  de persona, selector de equipos, productos y borrador de ítems.
- Alertas: badge en 2 para Monster Norte, dos tarjetas con acciones, estado vacío
  “Todo al día” para Monster Centro.
- Navegación: administrador ve las tres pantallas; vendedor solo ve préstamos y
  alertas; superadministrador ve el selector de tienda y la opción “Todas las
  tiendas” en préstamos.
- Sin errores de consola en ninguna de las pantallas ni roles probados.

Capturas de la ejecución en
`C:\Users\jhoan\AppData\Local\Temp\opencode\shots` (carpeta temporal de la
validación, no forma parte del entregable).

---

## 3. Estado esperado del seed

Después de ejecutar `seed.sql`:

- 2 tiendas: Monster Centro (`CEN`) y Monster Norte (`NOR`).
- 5 usuarios de prueba y 10 personas.
- 3 órdenes de mantenimiento:
  - tienda 1: una `en_servicio` que vence al día siguiente;
  - tienda 2: una `en_servicio` vencida (IMEI `353918130000041`);
  - tienda 2: una `devuelto` con costo.
- 3 préstamos:
  - traslado `entre_tiendas` abierto de Monster Norte a Monster Centro;
  - préstamo a persona abierto hace 8 días en Monster Norte;
  - préstamo a persona devuelto en Monster Centro.
- Alertas iniciales:
  - Monster Centro: **0**;
  - Monster Norte: **2** (mantenimiento vencido + préstamo antiguo);
  - superadministrador sin filtro: **2**;
  - `alerts_state` vacío.
- El equipo `353918130000041` está `en_servicio`; los equipos prestados están
  `prestado` y no aparecen como disponibles para un nuevo préstamo.

---

## 4. Mantenimientos (manual)

1. Entra como `admin1@monster.test` y abre **Mantenimientos**.
2. Crea una orden con un equipo en stock, un técnico de la tienda, un tipo de
   reparación y horas estimadas.
3. Verifica que el equipo desaparece de equipos disponibles y queda
   `en_servicio`; la fecha de vencimiento debe ser ahora + horas estimadas.
4. Abre el detalle: debe mostrar estado del equipo, condición, color, memoria,
   batería, técnico, reparación, fechas e historial.
5. Pulsa **Contactar**, escribe una nota de al menos 3 caracteres y confirma:
   debe guardarse la fecha y la nota de contacto.
6. Pulsa **Posponer** con una fecha pasada: debe rechazarse. Usa una fecha futura:
   la orden deja de aparecer como vencida hasta esa fecha.
7. Pulsa **Devolver equipo**, registra un costo mayor o igual a cero y notas:
   la orden queda `devuelto`, el equipo vuelve a `en_stock` y el costo aparece en
   la tabla y en las estadísticas.
8. Repite con otra orden y pulsa **Cancelar orden** con un motivo de 5 a 500
   caracteres: la orden queda `cancelado`, el equipo vuelve a stock y el motivo
   queda en las notas.
9. Intenta devolver o cancelar dos veces la misma orden: debe responder `409`.
10. Entra como `admin2@monster.test`: debe ver la orden vencida de Monster Norte
    con la etiqueta **Vencido**.
11. Entra como vendedor: el menú **Mantenimientos** no debe aparecer y
    `GET /api/maintenance` debe responder `403`.

---

## 5. Técnicos y tipos de reparación (manual)

1. Como administrador, abre **Técnicos y reparaciones**.
2. Crea un técnico con nombre y teléfono. Intenta crearlo de nuevo con el mismo
   nombre: debe fallar con `409`.
3. Edita el teléfono, desactívalo y vuelve a activarlo.
4. Intenta eliminar un técnico con una orden `en_servicio`: debe impedirlo.
5. Elimina un técnico sin órdenes activas: debe quedar inactivo y desaparecer de
   la lista de activos.
6. Cambia a la pestaña **Tipos de reparación**, crea uno con horas por defecto y
   descripción.
7. Edita las horas; intenta un nombre duplicado (`409`).
8. Intenta eliminar un tipo con una orden `en_servicio`: debe impedirlo.
9. Como administrador de otra tienda, intenta editar o eliminar un técnico ajeno:
   debe responder `403`.
10. Como vendedor, `GET /api/technicians` y `GET /api/repair-types` deben
    responder `403`.

---

## 6. Préstamos (manual)

1. Como `vendedor1@monster.test`, abre **Préstamos**.
2. Pulsa **Nuevo préstamo**: el tipo debe quedar en **A persona** y no debe
   existir la opción **Entre tiendas** ni el selector de tienda destino.
3. Busca una persona por nombre o cédula, o completa los datos para crearla.
4. Agrega un equipo y/o un producto con cantidad; el borrador debe mostrar los
   ítems y permitir quitarlos.
5. Guarda: el préstamo queda `abierto`, el equipo pasa a `prestado` y el producto
   descuenta stock.
6. Intenta devolverlo como vendedor: el botón no debe aparecer y la API debe
   responder `403`.
7. Como administrador de la tienda, devuélvelo: el equipo vuelve a `en_stock` y
   el stock de productos se repone.
8. Como administrador, crea un préstamo **Entre tiendas** hacia la otra tienda:
   queda `pendiente_recepcion`.
9. La tienda de origen no puede confirmar (`403`). Entra como administrador de la
   tienda destino y confirma: el préstamo queda `abierto` y el equipo cambia a la
   tienda destino.
10. Intenta cancelar un préstamo abierto: debe responder `409`. Cancela uno
    pendiente de recepción con motivo válido: vuelve al origen y queda
    `cancelado`.
11. Intenta prestar más productos de los disponibles: debe responder `409` con
    las unidades disponibles.
12. Abre un préstamo desde la campana de alertas: debe navegar a
    `/prestamos?loan=<id>` y abrir el detalle.

---

## 7. Alertas (manual)

1. Entra como `admin2@monster.test`: la campana debe mostrar **2**.
2. Abre la campana: debe listar un mantenimiento vencido y un préstamo antiguo,
   con tienda, detalle, estado y acciones.
3. Pulsa **Contactar**, escribe una nota y confirma: la alerta queda
   `contactado` y sigue visible; la orden de mantenimiento actualiza su contacto.
4. Pulsa **Posponer** con una fecha futura: la alerta desaparece del listado y
   del contador. Si la fecha ya pasó, debe volver a mostrarse como `pendiente`.
5. Pulsa **Resolver**: la alerta desaparece del panel de ese usuario.
6. Entra como superadministrador: debe conservar sus 2 alertas; el estado es por
   usuario y no se comparte.
7. Entra como `admin1@monster.test` o `vendedor1@monster.test`: debe mostrar
   **Todo al día** y el badge debe ocultarse.
8. Cambia la tienda activa como superadministrador: el contador debe actualizarse
   al alcance seleccionado.
9. Intenta marcar una alerta de otra tienda como vendedor: debe responder `403`.
10. Envía una clave malformada (`loan-2`): debe responder `404`.

---

## 8. Permisos y seguridad

| Acción | superadministrador | administrador | vendedor |
|---|---|---|---|
| Ver mantenimientos (`maintenance`) | Sí | Sí (su tienda) | No |
| Gestionar técnicos (`technicians`) | Sí | Sí (su tienda) | No |
| Gestionar tipos (`repair_types`) | Sí | Sí | No |
| Crear/consultar préstamos (`loans` o `loans_request`) | Sí | Sí (su tienda) | Solo a personas |
| Confirmar, devolver o cancelar préstamos (`loans`) | Sí | Sí (origen/destino) | No |
| Ver alertas (`alerts`) | Sí | Sí (su tienda) | Sí (su tienda) |

- Todas las operaciones de escritura exigen CSRF.
- El backend valida rol y tienda en cada endpoint; no se confía en el menú ni en
  el `store_id` enviado por el navegador.
- Una tienda ajena devuelve `403`; un recurso inexistente devuelve `404`; un
  estado o transición inválida devuelve `409` o `422` según el caso.

---

## 9. Verificación técnica rápida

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
| Fase 4 API | 95 | 0 |
| Visual Fase 4 | 102 | 0 |

Después de la regresión, volver a dejar la base de prueba limpia:

```powershell
$env:DATABASE_URL='postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_test'
.\.venv\Scripts\python.exe backend\db\init_db.py --seed-only --skip-create
```

---

## 10. Criterio de aceptación de la fase

- [ ] Mantenimientos con envío, vencimiento, contacto, aplazamiento, devolución
      con costo y cancelación con motivo.
- [ ] El equipo sale del stock al enviarse y vuelve a `en_stock` al devolverse o
      cancelarse, con evento y auditoría.
- [ ] Técnicos por tienda con CRUD, activación y borrado lógico.
- [ ] Tipos de reparación globales con horas por defecto.
- [ ] Préstamos a persona y entre tiendas con confirmación en destino.
- [ ] Devolución y cancelación restauran equipos y stock de productos.
- [ ] Vendedor solo solicita préstamos a personas y no accede a costos,
      mantenimientos ni técnicos.
- [ ] Alertas de mantenimiento vencido y préstamo antiguo con estado por usuario.
- [ ] Campana global con contador, contacto, aplazamiento y resolución.
- [ ] Sin scroll horizontal de página en móvil ni escritorio.
- [ ] Sin errores de consola ni archivos temporales en la entrega.
