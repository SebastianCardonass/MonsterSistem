---
up: "[[MONSTER]]"
tags:
  - monster
  - pruebas
  - fase-2
aliases:
  - Pruebas Fase 2
---

# Pruebas — Fase 2

Objetivo: comprobar catálogo, inventario, compras de equipos usados, etiquetas
Code128 y escaneo antes de avanzar a la Fase 3.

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

---

## 1. Prueba automática (PostgreSQL temporal)

El arnés `monster_phase2_test.py` crea una instancia PostgreSQL 16 temporal,
ejecuta `schema.sql`, `seed.sql`, levanta la app Flask de prueba y valida 92
comprobaciones de endpoints, permisos, aislamiento por tienda, CSRF y datos.

```powershell
# Requiere pgserver instalado en el .venv de desarrollo
.\.venv\Scripts\python.exe C:\ruta\monster_phase2_test.py
```

Resultado de la última ejecución: **92 checks, 0 fallos**.

Cobertura principal:

| Bloque | Qué valida |
|---|---|
| Páginas | `/catalogo`, `/inventario`, `/compras-usados`, `/etiquetas` responden 200. |
| Permisos | Vendedor no gestiona catálogo ni ajusta stock; sí consulta inventario y categorías. |
| Tienda | Administrador/vendedor no acceden a datos de otra tienda. |
| Catálogo | CRUD de categorías y productos, duplicados `409`, stock inicial y filtros. |
| Inventario | Entrada, salida, ajuste, salida mayor al stock `409`, stock mínimo. |
| Dispositivos | IMEI Luhn, duplicado `409`, escaneo por IMEI y por código de barras. |
| Personas | Alta, documento duplicado `409`, búsqueda. |
| Usados | Compra con 2 equipos, total, eventos `compra`, egreso de caja solo en efectivo. |
| Etiquetas | Configuración, candidatos con estado/color/memoria/batería, impresión con copias, tamaño inválido `422`. |
| Auditoría | Acciones `create_category`, `create_product`, `adjust_stock`, `create_device`, `create_person`, `create_used_purchase`, `print_labels`. |

> La instancia embebida no incluye la base de datos de zonas horarias; el arnés
> sustituye `America/Bogota` por `UTC` solo en su copia del `seed.sql`. El
> archivo entregado conserva `America/Bogota`.

---

## 2. Catálogo

1. Entra como `admin1@monster.test`.
2. Abre **Catálogo**. Debe listar las 7 categorías del seed y sus productos.
3. Crea una categoría **por cantidad** llamada “Bocinas”.
4. Intenta crear “bocinas” de nuevo: debe fallar con mensaje en español.
5. Crea un producto:
   - Categoría: Bocinas.
   - SKU y código de barras nuevos.
   - Stock inicial 5, mínimo 2, en Monster Centro.
6. Verifica que el producto aparece con stock 5 y sin alerta.
7. Edita el precio y el nombre; debe refrescarse la tabla.
8. Intenta eliminar la categoría con productos: debe impedirlo.
9. Entra como `vendedor1@monster.test`: el menú **Catálogo** no debe mostrarse y
   `GET /api/catalog/products` debe responder `403`.

---

## 3. Inventario

1. Abre **Inventario** como administrador de Centro.
2. La pestaña **Stock** debe mostrar los productos por cantidad del seed.
3. Ajusta una entrada de 5 unidades con motivo “Compra a proveedor”.
4. Ajusta una salida de 2 unidades; el stock debe bajar.
5. Intenta una salida mayor al stock: debe responder con error claro.
6. Cambia el stock mínimo a un valor superior a la cantidad actual y activa
   **Solo stock bajo**: el producto debe aparecer.
7. Pestaña **Movimientos**: deben listarse los ajustes con usuario y fecha.
8. Pestaña **Dispositivos**: registra un equipo con IMEI válido de 15 dígitos.
9. IMEI inválido (Luhn) o repetido: debe rechazarse.
10. Escanea el IMEI en el buscador: debe mostrar el equipo y su estado.
11. Escanea el código de barras de un producto: debe mostrar SKU y stock.
12. Abre **Historial** de un equipo: debe incluir el evento de ingreso.
13. Entra como vendedor: puede consultar y escanear, pero **no** ve el botón
    **Nuevo dispositivo** ni puede ajustar stock (`403` en la API).

---

## 4. Compras de usados

1. Abre **Compras usados** como vendedor de Centro.
2. Pulsa **Nueva compra**.
3. Busca una persona por documento o registra una nueva.
4. Agrega un equipo con categoría que permita usados (p. ej. “Teléfonos”),
   IMEI válido, marca, modelo y costo mayor que cero.
5. Cambia el método de pago entre efectivo y transferencia.
6. Guarda la compra: debe aparecer en el historial con total y equipos.
7. Pulsa **Etiquetas** en la compra: debe abrir `/etiquetas?devices=...` con los
   equipos preseleccionados.
8. Verifica en **Inventario → Dispositivos** que el equipo quedó `en_stock`.
9. Repite una compra con el mismo IMEI: debe responder `409`.
10. Usa una categoría sin `allows_used`: debe responder `422`.
11. Compra en efectivo: debe crearse un egreso en `cash_movements`.
    Compra por transferencia: no debe afectar caja.
12. Administrador de otra tienda no debe ver la compra (`403`).

---

## 5. Etiquetas

1. Abre **Etiquetas** como administrador o vendedor.
2. Cambia el tipo entre **Equipos**, **Productos** y **Ambos**.
3. Busca por IMEI, nombre, SKU o código de barras.
4. Selecciona varias etiquetas y ajusta las copias (1–100).
5. Cambia el tamaño (50×30, 40×30, etc.); la vista previa debe respetar mm.
6. Pulsa **Imprimir seleccionadas**: se abre el diálogo del navegador.
7. Comprueba que el código de barras es Code128 y corresponde al IMEI o código.
8. En equipos, la etiqueta debe mostrar el estado (`Nuevo`, `Exhibición` o
   `Recibido`), el color, la memoria (`128 GB`) y la batería (`Bat. 100%`). Un
   equipo nuevo debe decir **Nuevo**.
9. Al imprimir, el sistema registra un evento `etiqueta` por equipo y una entrada
   de auditoría `print_labels`.
10. Un tamaño inválido debe responder `422`.
11. Un usuario de otra tienda no puede imprimir equipos ajenos (`403`).

---

## 6. Interfaz y navegación

1. En escritorio, pulsa el botón ☰ de la barra superior: el menú se pliega con
   animación y el contenido ocupa todo el ancho. Vuelve a pulsarlo para
   desplegarlo.
2. Recarga la página: el estado plegado/desplegado debe conservarse.
3. Comprueba que ninguna pantalla muestra barra de desplazamiento horizontal
   de página; las tablas anchas se desplazan dentro de su propia tarjeta.
4. En móvil, el mismo botón abre un cajón lateral; toca fuera de él para cerrarlo.

---

## 7. Verificación técnica rápida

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

Resultado esperado: sin errores de sintaxis y sin JSON inválido.

---

## 8. Criterio de aceptación de la fase

- [ ] Catálogo: categorías y productos con validaciones y stock inicial.
- [ ] Inventario: stock por tienda, dispositivos, movimientos y escaneo.
- [ ] Compras de usados: persona, equipos, pago, eventos y caja.
- [ ] Etiquetas: configuración, selección, vista previa y Code128.
- [ ] Permisos y aislamiento por tienda verificados en backend.
- [ ] Auditoría registrada para las operaciones de la fase.
- [ ] Menú plegable, sin scroll horizontal de página y con preferencia guardada.
- [ ] Sin errores de sintaxis ni archivos temporales en la entrega.
