---
up: "[[MONSTER]]"
tags:
  - monster
  - pruebas
  - fase-1
aliases:
  - Pruebas Fase 1
---

# Pruebas manuales — Fase 1

Objetivo: comprobar que la base, la autenticación, los roles, las tiendas y los
usuarios funcionan antes de avanzar a la Fase 2.

## 0. Preparación

1. PostgreSQL encendido y base creada:

   ```powershell
   python backend/db/init_db.py
   ```

2. Flask levantado:

   ```powershell
   python backend/python/app.py
   ```

3. Abre <http://127.0.0.1:5000/login>.
4. Ten a mano las cinco credenciales de prueba del `README.md`.
5. Para volver al estado inicial en cualquier momento:

   ```powershell
   python backend/db/init_db.py
   ```

   Esto **borra** los datos y vuelve a cargar el seed.

---

## 1. Verificación de base de datos

Con `psql` o con el cliente que prefieras:

```powershell
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT COUNT(*) FROM stores;"
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT COUNT(*) FROM users;"
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT COUNT(*) FROM devices;"
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT COUNT(*) FROM sales;"
```

Esperado:

| Tabla | Mínimo / esperado |
|---|---|
| `stores` | 2 |
| `users` | 5 |
| `people` | 10 |
| `categories` | 7 |
| `catalog_products` | 17 |
| `devices` | 24 |
| `purchases` | 6 |
| `sales` | 47 |
| `maintenance_orders` | 3 |
| `loans` | 3 |
| `cash_closings` | 1 |
| `invoice_sequences` | 2 |

Comprueba también:

```powershell
# Todos los IMEI deben tener 15 dígitos y pasar Luhn (la app lo valida; el seed los genera válidos)
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT imei FROM devices ORDER BY id LIMIT 5;"

# No debe haber stock negativo
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT COUNT(*) FROM stock_levels WHERE quantity < 0;"

# Debe existir un mantenimiento vencido
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT id, status, due_at FROM maintenance_orders WHERE status = 'en_servicio' AND due_at < NOW();"

# Debe existir un préstamo externo abierto de más de 5 días
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT id, loan_type, status, loan_date FROM loans WHERE status = 'abierto' AND loan_date < NOW() - INTERVAL '5 days';"

# Los consecutivos deben estar por delante del número de ventas
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT store_id, prefix, next_number FROM invoice_sequences ORDER BY store_id;"
```

Resultado esperado: los conteos coinciden, no hay stock negativo, hay al menos
un mantenimiento vencido, al menos un préstamo vencido y los consecutivos son
mayores que 1.

---

## 2. Login y sesión

### 2.1 Login correcto

1. Entra como `superadmin@monster.test` / `Super123*`.
2. Debe aparecer el mensaje “Bienvenido” y redirigir a `/home`.
3. En las herramientas del navegador, revisa las cookies:
   - `monster_token` debe existir y ser **httpOnly**.
   - `monster_csrf` debe existir y ser legible por JavaScript.
4. En `Application → Session Storage` debe estar `monster_csrf`.

### 2.2 Login incorrecto

1. Cierra sesión o abre una ventana privada.
2. Prueba `superadmin@monster.test` con una clave incorrecta.
3. Debe mostrarse “Correo o contraseña incorrectos.” sin revelar cuál campo
   falló.
4. Prueba un correo que no exista: mismo mensaje genérico.
5. Intenta enviar el formulario sin correo o sin contraseña: validación en
   español, sin recargar la página.

### 2.3 Sesión existente

1. Estando autenticado, abre `/login` directamente.
2. Debe redirigir a `/home`.

### 2.4 Logout

1. Pulsa “Salir”.
2. Confirma.
3. Debe volver a `/login`.
4. Abre `/home`: debe redirigir a `/login`.
5. Llama `GET /api/auth/me` desde la consola: debe responder `401`.

### 2.5 CSRF

1. Inicia sesión.
2. Abre la consola del navegador y ejecuta:

   ```js
   fetch('/api/stores', {
     method: 'POST',
     headers: { 'Content-Type': 'application/json' },
     body: JSON.stringify({ name: 'Sin CSRF', code: 'SC1' })
   }).then(r => r.status);
   ```

3. Debe devolver `403` y un mensaje de token de seguridad.
4. Repite enviando `X-CSRF-Token` leído de `sessionStorage`; debe crear la tienda
   si el usuario es superadministrador.

---

## 3. Rol superadministrador

Entra como `superadmin@monster.test`.

### 3.1 Menú y alcance

- [ ] Ve Inicio, Tiendas y Usuarios.
- [ ] En la barra lateral aparece “Todas las tiendas”.
- [ ] En `/home` ve las tarjetas de Tiendas y Usuarios.
- [ ] `/api/stores` devuelve 2 tiendas.
- [ ] `/api/users` devuelve 5 usuarios.
- [ ] El filtro de tienda en Usuarios permite “Todas las tiendas” y muestra
      usuarios de ambas sedes.

### 3.2 Tiendas

- [ ] Abre `/tiendas`.
- [ ] Crea “Monster Prueba” con código `PRB`, teléfono, correo y dirección.
- [ ] La tabla se actualiza y aparece la nueva tienda.
- [ ] Edita el nombre y desactívala.
- [ ] Vuelve a activarla.
- [ ] Intenta crear otra tienda con código `PRB`: debe rechazar por duplicado.
- [ ] Intenta crear una tienda con código inválido (`A`, `PRB-1`, etc.): debe
      rechazar en el backend.
- [ ] Intenta eliminar una tienda con usuarios activos: debe explicar que no se
      puede.
- [ ] Intenta eliminar una tienda con dispositivos: debe explicar que no se
      puede.
- [ ] Elimina “Monster Prueba” si no tiene usuarios ni dispositivos: debe quedar
      inactiva y desaparecer del listado normal.

### 3.3 Usuarios

- [ ] Abre `/usuarios`; debe ver 5 usuarios.
- [ ] Crea un vendedor nuevo en Monster Centro.
- [ ] Intenta crear otro con el mismo correo: debe rechazar.
- [ ] Edita el nombre y el teléfono del vendedor.
- [ ] Restablece su contraseña.
- [ ] Cierra sesión e inicia con el vendedor nuevo y la clave restablecida.
- [ ] Vuelve como superadministrador, desactiva al vendedor.
- [ ] Intenta iniciar sesión con el vendedor desactivado: debe rechazar.
- [ ] Reactívalo.
- [ ] Elimina al vendedor de prueba: debe quedar inactivo, no borrado físico.
- [ ] Intenta desactivar tu propio usuario: debe rechazar.
- [ ] Intenta eliminar tu propio usuario: debe rechazar.
- [ ] Intenta cambiar tu propio rol: el selector debe estar deshabilitado y el
      backend debe rechazarlo si se fuerza.
- [ ] Crea un superadministrador: debe quedar sin tienda.
- [ ] Intenta eliminar al último superadministrador activo: debe rechazar.

---

## 4. Rol administrador

Entra como `admin1@monster.test` / `Admin123*` (Monster Centro).

- [ ] Ve Inicio y Usuarios; **no** ve Tiendas.
- [ ] En la barra lateral aparece “Monster Centro”.
- [ ] `/api/stores` devuelve solo Monster Centro.
- [ ] `GET /api/stores/<id de Monster Norte>` responde `403`.
- [ ] `/api/users` devuelve solo vendedores de Monster Centro.
- [ ] No ve el filtro de tienda ni el de rol.
- [ ] Crea un usuario enviando `role=superadministrador` y
      `store_id=<Monster Norte>` desde la API: el backend debe crear un
      **vendedor de Monster Centro**, no un superadministrador.
- [ ] Intenta editar a otro administrador o al superadministrador: debe
      responder `403`.
- [ ] Intenta restablecer la clave de un vendedor de Monster Norte: `403`.
- [ ] Intenta crear una tienda: `403`.
- [ ] Intenta eliminar una tienda: `403`.
- [ ] Puede restablecer la clave de un vendedor de su tienda.
- [ ] Puede cambiar su propia contraseña.

Si la tienda se desactiva:

- [ ] El administrador y sus vendedores no pueden iniciar sesión.
- [ ] El mensaje indica que la tienda está inactiva.
- [ ] Al reactivarla, vuelven a poder entrar.

---

## 5. Rol vendedor

Entra como `vendedor1@monster.test` / `Vende123*`.

- [ ] Ve Inicio, pero no Tiendas ni Usuarios.
- [ ] `/api/users` responde `403`.
- [ ] `/api/stores` devuelve solo Monster Centro.
- [ ] `/api/stores/<Monster Norte>` responde `403`.
- [ ] `POST /api/users` responde `403`.
- [ ] `POST /api/stores` responde `403`.
- [ ] Puede cambiar su propia contraseña.
- [ ] `/home` muestra su tienda y su rol correctamente.

Con `vendedor2@monster.test`:

- [ ] Solo ve Monster Norte.
- [ ] No puede acceder a datos de Monster Centro.

---

## 6. Mobile / iPhone (primera revisión)

En Safari del iPhone, misma red WiFi, con `http://<IP-del-PC>:5000/login`:

- [ ] La pantalla de login se adapta al ancho y no hay scroll horizontal.
- [ ] El teclado no tapa el botón de entrar.
- [ ] El botón VER/OCULTAR funciona.
- [ ] El menú hamburguesa abre y cierra; el fondo oscuro cierra el menú.
- [ ] Las tablas se desplazan horizontalmente sin romper la página.
- [ ] Los modales de SweetAlert2 se pueden usar en vertical.
- [ ] Los botones tienen tamaño táctil suficiente.

Nota: la instalación como PWA y la impresión térmica se revisan en la Fase 6.

---

## 7. Verificación de errores y seguridad

- [ ] Acceder a `/api/stores` sin sesión devuelve `401`.
- [ ] Modificar con `POST`/`PUT`/`DELETE` sin CSRF devuelve `403`.
- [ ] Un JSON inválido devuelve `400`.
- [ ] Un campo obligatorio vacío devuelve `422` con detalle por campo.
- [ ] Un correo duplicado devuelve `409`.
- [ ] Una ruta inexistente de API devuelve `404` JSON.
- [ ] Una ruta HTML inexistente muestra `404.html`.
- [ ] La respuesta no incluye `password_hash` ni el JWT en el cuerpo.
- [ ] La cookie `monster_token` no es accesible con `document.cookie`.
- [ ] En producción, con HTTPS, la cookie debe incluir `Secure`.

---

## 8. Auditoría

Después de iniciar sesión, crear/editar usuarios y tiendas, y cerrar sesión:

```powershell
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT id, action, entity_type, entity_id, created_at FROM audit_log ORDER BY id DESC LIMIT 15;"
```

Deben aparecer acciones como `login`, `create_user`, `update_user`,
`reset_password`, `delete_user`, `create_store`, `update_store`, `logout`.

---

## 9. Criterio de aceptación de la Fase 1

La Fase 1 se considera lista cuando:

1. El seed carga sin errores en PostgreSQL 16.
2. Los cinco usuarios pueden iniciar sesión con sus roles.
3. Superadministrador ve todas las tiendas y usuarios.
4. Administrador solo ve y gestiona su tienda y sus vendedores.
5. Vendedor no accede a tiendas ni usuarios.
6. Las mutaciones exigen CSRF.
7. Las validaciones y mensajes están en español.
8. El logout invalida la sesión en el navegador.
9. La UI funciona en escritorio y en un iPhone.
10. No hay archivos `.db`, SQLite ni duplicados de SweetAlert o `venv`.
