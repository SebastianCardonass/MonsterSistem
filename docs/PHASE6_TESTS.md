---
up: "[[MONSTER]]"
tags:
  - monster
  - pruebas
  - fase-6
aliases:
  - Pruebas Fase 6
---

# Pruebas — Fase 6

Objetivo: comprobar la PWA, la impresión configurable de 58/80 mm, la pantalla
`/configuracion` y el pulido final de UI antes de cerrar el proyecto.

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

5. La PWA y el service worker solo se registran en `localhost` o HTTPS. En la
   prueba se usó `http://127.0.0.1:5056`, que el navegador considera contexto
   seguro.

---

## 1. Prueba automática de API

La regresión `regression_phase6.py` se ejecutó contra PostgreSQL 16, base
`monster_test`, servidor Flask en `127.0.0.1:5056` y el seed del proyecto. Valida
**101 comprobaciones** de configuración, permisos, comprobante, PWA y contrato de
UI.

```powershell
# En otra terminal, con el servidor de prueba ya levantado:
.\.venv\Scripts\python.exe C:\ruta\regression_phase6.py
```

Resultado de la última ejecución: **101 checks, 0 fallos**.

Cobertura principal:

| Bloque | Qué valida |
|---|---|
| Sesiones | Login de superadministrador, administrador 1, administrador 2 y vendedor 1. |
| Permisos | Sin sesión `GET /api/settings/print` responde `401`; sin CSRF el `PUT` responde `403`; el vendedor recibe `403` en lectura y escritura. |
| Permisos por rol | `settings` está presente en superadministrador y administrador, y ausente en vendedor. |
| Alcance | Administrador 1 queda atado a su tienda, no puede leer ni escribir la tienda 2 (`403`) y no edita el alcance global. |
| Alcance global | Superadministrador sin `store_id` lee y edita lo global; con `store_id=2` resuelve Monster Norte. |
| Validaciones | Ancho `60` y texto devuelven `422`; etiqueta inexistente `422`; `PUT` vacío `422`; garantía de más de 1000 caracteres `422`. |
| Guardado | Ancho y garantía se guardan, se releen y persisten; el tamaño de etiqueta se guarda y `/api/labels/config` lo devuelve como `default_size`. |
| Restauración | Se restaura la configuración de la tienda y la global al terminar. |
| Comprobante | Responde HTML con el ancho configurado, imprime la garantía y acepta `?width=58` y `?width=80` con `@page` correcto. |
| Comprobante inválido | `?width=60` responde `422`. |
| Manifest | `200`, tipo `application/manifest+json`, nombre `MONSTER POS`, `display=standalone`, `start_url=/home`, al menos 3 iconos y 2 atajos. |
| Service worker | `200`, `Service-Worker-Allowed: /`, versión `monster-20261027j`, excluye `/api/` y precarga `/offline`. |
| Página offline | `200`, texto “Sin conexión” y carga `/js/offline.js`. |
| Páginas | `/configuracion`, `/home` y `/login` responden `200` sin sesión. |
| Iconos | PNG 192×192, 512×512, maskable 512×512 y apple-touch 180×180 con dimensiones reales. |
| Contrato HTML | Las 16 pantallas autenticadas incluyen manifest, apple-touch-icon, `pwa.js`, enlace `/configuracion`, versión `?v=20261027j` y pie “v0.6 · Fase 6 de 6”. |
| Configuración HTML | `settings.html` contiene el formulario, selector de tienda, garantía, etiqueta, vista previa y botones esperados. |
| CSS | Existen `.install-app-btn`, `.offline-banner`, `.pwa-update`, `.install-steps`, `.width-option`, `.ticket-preview`, `.settings-note`, `:focus-visible` y `prefers-reduced-motion`. |

> La regresión crea filas de `settings` con `store_id` al probar una tienda. Al
> terminar hay que eliminarlas o volver a ejecutar el seed para dejar la base de
> prueba limpia.

---

## 2. Verificación visual (Chrome real)

La interfaz se controló con Playwright usando el Chrome instalado
(`channel="chrome"`, headless), sin descargar navegadores adicionales.

- Viewports: **390×844** (iPhone) y **1366×900** (escritorio).
- **53 comprobaciones, 0 fallos.**
- Cero desbordes horizontales de página en `/configuracion` en escritorio y
  móvil, con el menú abierto y cerrado.
- Superadministrador: ve **Configuración** en el menú, selector de tienda,
  alcance “Global · todas las tiendas”, ancho 80 mm por defecto, etiquetas
  cargadas, garantía global y botón de comprobante activo.
- Cambio de tienda en el selector: el alcance deja de ser global y muestra el
  nombre de la tienda.
- Administrador: ve Configuración, no ve selector de tienda y queda en su propio
  alcance. La vista previa cambia de 80 a 58 mm, activa `.is-narrow`, actualiza la
  garantía y el contador.
- Guardado de impresión: confirma, persiste tras recargar y abre un comprobante
  real con `?width=58`; el ticket muestra la garantía, el selector 58/80 y el
  ancho activo. Al pasar a 80 mm recarga con `?width=80` y ajusta el CSS.
- Etiqueta predeterminada: se guarda, persiste tras recargar y se restaura al
  final.
- PWA: manifest enlazado, service worker `registered`, botón **Instalar app**
  visible, banner offline que aparece y desaparece con los eventos `offline` /
  `online`, y caché `monster-20261027j-static` presente.
- Móvil: opciones de ancho apiladas, vista previa dentro del viewport, menú que
  abre y cierra, Configuración e **Instalar app** visibles en el menú.
- Vendedor: no ve Configuración, recibe “Acceso restringido” y vuelve a `/home`.
- Página `/offline`: carga “Sin conexión” y muestra el botón de reintentar.
- Sin errores de consola en las pantallas y roles probados.

Capturas de la ejecución en
`C:\Users\jhoan\AppData\Local\Temp\opencode\shots` (carpeta temporal de la
validación, no forma parte del entregable):

- `phase6_settings_superadmin.png`
- `phase6_settings_admin_58.png`
- `phase6_settings_mobile.png`
- `phase6_mobile_menu.png`
- `phase6_receipt_58.png`
- `phase6_receipt_80.png`
- `phase6_offline.png`

---

## 3. Estado esperado del seed

Después de ejecutar `seed.sql`, la tabla `settings` tiene estos valores globales
(`store_id = NULL`):

| Clave | Valor |
|---|---|
| `ticket_width_mm` | `80` |
| `warranty_text` | Garantía de 30 días por defectos de fábrica… |
| `label_size` | `50x30` |
| `loan_alert_days` | `5` |
| `currency` | `COP` |
| `timezone` | `America/Bogota` |

No hay filas de `settings` por tienda en el seed. Una tienda sin configuración
propia hereda los valores globales.

Tamaños de etiqueta disponibles en `json/label_sizes.json`: `50x30`, `40x30`,
`58x40` y `80x50`.

---

## 4. Configuración de impresión (manual)

1. Entra como `superadmin@monster.test` y abre **Configuración**.
2. Verifica que el alcance diga **Global · todas las tiendas** y que el ancho sea
   **80 mm**.
3. Elige una tienda en el selector: el alcance debe cambiar y mostrar su nombre.
   Vuelve a “Todas las tiendas” para editar lo global.
4. Escribe una garantía de prueba y comprueba que la vista previa y el contador
   `n/1000` se actualizan.
5. Cambia entre **58 mm** y **80 mm**: la vista previa debe estrecharse o
   ensancharse y el texto debe indicar el ancho.
6. Pulsa **Guardar impresión**: aparece el aviso y el estado “guardada”.
7. Recarga la página: el ancho y la garantía deben conservarse.
8. Pulsa **Abrir comprobante de ejemplo**: se abre una venta real con el ancho
   elegido y la garantía guardada.
9. Cambia el **tamaño predeterminado de etiqueta**, guarda y abre **Etiquetas**:
   debe iniciar con ese tamaño.
10. Entra como `admin1@monster.test`: solo debe ver su tienda, sin selector, y
    los cambios no deben afectar a Monster Norte.
11. Entra como `vendedor1@monster.test`: **Configuración** no aparece en el menú
    y `/configuracion` muestra “Acceso restringido” y vuelve a `/home`.

---

## 5. PWA e instalación (manual)

1. Abre la app en Chrome de escritorio (`http://127.0.0.1:5000` o HTTPS).
2. En el pie del menú debe aparecer **Instalar app**.
3. Pulsa el botón y acepta la instalación: la app debe abrir en ventana propia
   (`display=standalone`).
4. Si ya está instalada, el botón se oculta.
5. En iPhone/iPad, abre la app en **Safari**, toca **Compartir** y elige
   **Agregar a pantalla de inicio**. El botón de instalación muestra esos pasos.
6. Abre **DevTools → Application → Service Workers**: el worker debe estar
   activo y la caché `monster-20261027j-static` debe existir.
7. En **Network**, activa **Offline** y recarga una pantalla no cacheada: debe
   aparecer `/offline` con “Sin conexión” y el botón **Reintentar**.
8. Vuelve a conectar: la página offline se recarga sola.
9. Con la app abierta, pierde la conexión: debe aparecer el banner “Sin conexión”.
   Al reconectar, el banner desaparece.
10. Confirma que `/api/*` nunca se sirve desde caché: las operaciones deben fallar
    con un aviso claro cuando no hay red, no mostrar datos viejos.

---

## 6. Comprobante 58/80 mm (manual)

1. Abre una venta desde **Historial** o pulsa el enlace del comprobante.
2. El ticket debe respetar el ancho configurado para la tienda.
3. Pulsa **58 mm** y **80 mm**: la vista se recarga con `?width=58` u
   `?width=80`, el botón activo cambia y el ticket ajusta su ancho y `@page`.
4. La garantía configurada debe aparecer al final del ticket.
5. Pulsa **Imprimir**: la vista previa de impresión no debe incluir el shell de la
   app ni los botones.
6. Comprueba que el cambio de ancho desde el comprobante **no** modifica la
   configuración guardada; al volver a abrirlo debe usar el ancho de la tienda.

---

## 7. Permisos y seguridad

| Acción | superadministrador | administrador | vendedor |
|---|---|---|---|
| Ver y editar configuración global | Sí | No | No |
| Ver y editar configuración de una tienda | Sí (cualquiera) | Sí (su tienda) | No |
| Abrir `/configuracion` | Sí | Sí | No |
| Leer `GET /api/settings/print` | Sí | Sí (su tienda) | No (`403`) |
| Guardar `PUT /api/settings/print` | Sí | Sí (su tienda) | No (`403`) |
| Forzar ancho con `?width=` en el comprobante | Sí | Sí | Sí, en ventas de su tienda |
| Instalar la PWA | Sí | Sí | Sí |

- Todas las escrituras de configuración exigen CSRF.
- El backend valida rol y tienda; no se confía en el menú ni en el `store_id`
  enviado por el navegador.
- Una tienda ajena devuelve `403`; un valor inválido devuelve `422`; una petición
  sin sesión devuelve `401` (lectura) o `403` (escritura sin CSRF).
- La configuración de impresión y el comprobante responden `Cache-Control:
  no-store`.
- El service worker no cachea HTML autenticado, `/api/*` ni datos de negocio.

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
| Fase 6 API | 101 | 0 |
| Visual Fase 6 | 53 | 0 |

Después de la regresión, dejar la base de prueba limpia:

```powershell
$env:DATABASE_URL='postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_test'
.\.venv\Scripts\python.exe backend\db\init_db.py --seed-only --skip-create
```

---

## 9. Criterio de aceptación de la fase

- [ ] PWA instalable con manifest, iconos, service worker y página offline.
- [ ] El service worker solo cachea estáticos y `/offline`; nunca HTML
      autenticado ni `/api/*`.
- [ ] Botón **Instalar app** en el pie del menú, con pasos de Safari en iOS.
- [ ] Impresión configurable por tienda con herencia del alcance global.
- [ ] Ancho de ticket limitado a 58 u 80 mm y garantía de hasta 1000 caracteres.
- [ ] Comprobante con selector 58/80 y override `?width=` sin persistencia.
- [ ] Tamaño predeterminado de etiqueta aplicado en `/etiquetas`.
- [ ] `/configuracion` solo para `superadministrador` y `administrador`.
- [ ] Vendedor sin acceso a configuración ni a datos de otra tienda.
- [ ] Sin scroll horizontal de página en móvil ni escritorio.
- [ ] Sin errores de consola ni archivos temporales en la entrega.
