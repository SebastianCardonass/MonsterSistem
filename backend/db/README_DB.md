---
up: "[[MONSTER]]"
tags:
  - monster
  - base-de-datos
aliases:
  - Base de datos
---

# Base de datos de MONSTER (PostgreSQL 16)

Este proyecto usa **PostgreSQL 16 real**. No hay SQLite, no hay archivos `.db`.
La cadena de conexión vive únicamente en `.env`:

```
DATABASE_URL=postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5432/monster_db
```

> Cambia `monster_pass_2026` por una clave propia antes de usar el sistema en producción.
> Si cambias la clave, actualízala en PostgreSQL y en `.env`.

---

## 1. Requisitos

- PostgreSQL **16** (o 16.x).
- Python **3.11+**.
- Windows 10/11, macOS o Linux.
- Opcional: Docker Desktop.

---

## 2. Instalar PostgreSQL en Windows (paso a paso)

1. Descarga el instalador oficial desde <https://www.postgresql.org/download/windows/>
   (EDB installer) y elige PostgreSQL 16.
2. En el instalador:
   - Puerto: `5432` (si está ocupado, usa `5433` y ajusta `.env`).
   - Contraseña del usuario `postgres`: guárdala en un lugar seguro.
   - Locale: `Spanish, Colombia` o el que prefieras (UTF-8).
3. Verifica que el servicio esté corriendo:
   - `Win + R` → `services.msc` → busca `postgresql-x64-16`.
   - O en PowerShell: `Get-Service postgresql*`.
4. Agrega `psql` al PATH si el instalador no lo hizo:
   `C:\Program Files\PostgreSQL\16\bin`.
5. Abre una terminal nueva y verifica:

```powershell
psql --version
```

### Crear el usuario y la base

Entra como superusuario:

```powershell
psql -U postgres -h localhost
```

Dentro de `psql` ejecuta (cambia la clave si quieres):

```sql
CREATE ROLE monster_user WITH LOGIN PASSWORD 'monster_pass_2026' CREATEDB;
CREATE DATABASE monster_db OWNER monster_user ENCODING 'UTF8';
\q
```

`CREATEDB` permite que `init_db.py` cree la base si aún no existe. Si no quieres darlo,
crea `monster_db` manualmente con el `CREATE DATABASE` de arriba y usa `--skip-create`.

Verifica la conexión:

```powershell
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT current_database(), current_user, version();"
```

Si responde con `monster_db`, `monster_user` y la versión 16.x, la conexión funciona.

---

## 3. Alternativa con Docker

```powershell
docker run --name monster-postgres `
  -e POSTGRES_DB=monster_db `
  -e POSTGRES_USER=monster_user `
  -e POSTGRES_PASSWORD=monster_pass_2026 `
  -p 5432:5432 `
  -d postgres:16
```

Verifica:

```powershell
docker ps
docker exec -it monster-postgres psql -U monster_user -d monster_db -c "SELECT version();"
```

Si el puerto 5432 está ocupado, publica `-p 5433:5432` y actualiza `.env`:

```
DATABASE_URL=postgresql+psycopg2://monster_user:monster_pass_2026@localhost:5433/monster_db
```

Detener / iniciar el contenedor:

```powershell
docker stop monster-postgres
docker start monster-postgres
```

Para borrar la base y empezar de cero en Docker:

```powershell
docker rm -f monster-postgres
# y vuelve a ejecutar docker run ...
```

---

## 4. Preparar Python y el proyecto

Desde la raíz `proyecto-crud/`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Genera una `SECRET_KEY` real:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Copia el resultado en `SECRET_KEY=` dentro de `.env`.

> Si PowerShell bloquea la activación del entorno virtual:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

---

## 5. Crear / reiniciar la base con datos de prueba

```powershell
python backend/db/init_db.py
```

Ese comando:

1. Crea `monster_db` si no existe (si el rol tiene `CREATEDB`).
2. Ejecuta `backend/db/schema.sql` (**elimina y recrea todas las tablas**).
3. Ejecuta `backend/db/seed.sql` (datos de prueba relativos a la fecha actual).
4. Muestra un resumen de filas y las credenciales.

### Variantes

```powershell
# Solo esquema, sin datos
python backend/db/init_db.py --no-seed

# Solo volver a cargar datos de prueba (las tablas ya existen)
python backend/db/init_db.py --seed-only

# No intentar crear la base (ya existe o fue creada por un DBA)
python backend/db/init_db.py --skip-create
```

**Reiniciar la base** = volver a ejecutar `python backend/db/init_db.py`.
Esto borra los datos y deja el seed limpio. El seed es repetible porque empieza con
`TRUNCATE ... RESTART IDENTITY CASCADE`.

> `schema.sql` y `seed.sql` son idempotentes en el sentido de "ejecutar de nuevo deja
> el mismo estado", pero **destructivos**: no los ejecutes sobre datos reales sin backup.

### Migraciones sobre una base existente

Las bases creadas antes de la mejora de reparación pendiente deben aplicar una
vez el script incremental (no borra datos):

```powershell
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" `
  -f backend/db/migrations/20261027_add_repair_pending.sql
```

El script agrega `devices.repair_pending BOOLEAN NOT NULL DEFAULT FALSE` y su
índice parcial. Si la base se recrea con `init_db.py`, `schema.sql` ya incluye
ambos.

### Verificación manual con psql

```powershell
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT COUNT(*) FROM stores;"
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT imei, brand, model, status FROM devices ORDER BY id LIMIT 5;"
psql "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -c "SELECT receipt_number, total, payment_method, created_at FROM sales ORDER BY id DESC LIMIT 5;"
```

---

## 6. Levantar la aplicación

```powershell
python backend/python/app.py
```

Abre <http://127.0.0.1:5000/login>.

Para probar desde un iPhone en la misma red WiFi:

1. Averigua la IP del PC: `ipconfig` (ej. `192.168.1.20`).
2. Abre `http://192.168.1.20:5000/login` en Safari.
3. Permite Python/Flask en el Firewall de Windows (red privada).
4. La instalación como PWA requiere HTTPS; se documentará en la Fase 6
   (en `localhost` sí funciona sin HTTPS).

Verifica la conexión a la base:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

Respuesta esperada:

```json
{
  "ok": true,
  "data": {
    "status": "ok",
    "database": "connected",
    "database_version": "PostgreSQL 16.x ...",
    "engine": "postgresql"
  }
}
```

---

## 7. Credenciales de prueba

| Rol | Correo | Contraseña | Tienda |
|---|---|---|---|
| superadministrador | `superadmin@monster.test` | `Super123*` | Todas |
| administrador | `admin1@monster.test` | `Admin123*` | Monster Centro |
| administrador | `admin2@monster.test` | `Admin123*` | Monster Norte |
| vendedor | `vendedor1@monster.test` | `Vende123*` | Monster Centro |
| vendedor | `vendedor2@monster.test` | `Vende123*` | Monster Norte |

Los hashes están guardados con bcrypt (costo 12); nunca se guardan en texto plano.

---

## 8. Estructura de la base

```mermaid
erDiagram
    PEOPLE ||--o{ DEBTS : "es acreedor de"
    PEOPLE ||--o{ PURCHASES : "vendedor de usado"
    PEOPLE ||--o{ SALES : "comprador POS"
    DEBTS ||--o{ DEBT_PAYMENTS : "tiene abonos"
    DEVICES ||--o{ DEBTS : "asociado a deuda"
    PURCHASES ||--o{ PURCHASE_ITEMS : "contiene"
    PURCHASES ||--o{ DEBTS : "genera deuda opcional"
    STORES ||--o{ DEBTS : "sucursal"
    STORES ||--o{ USERS : "empleados"
    USERS ||--o{ DEBTS : "creado por"
    USERS ||--o{ DEBT_PAYMENTS : "abono recibido por"

    PEOPLE {
        bigint id PK
        string full_name
        string id_number UK
        string phone
        string email
        string address
        boolean is_supplier
        boolean is_customer
        text notes
        timestamp deleted_at
    }

    DEBTS {
        bigint id PK
        bigint store_id FK
        bigint creditor_person_id FK
        string creditor_name
        string debtor_name
        string object_type
        bigint device_id FK
        numeric total_amount
        numeric paid_amount
        numeric balance
        string status
        date due_date
    }

    DEBT_PAYMENTS {
        bigint id PK
        bigint debt_id FK
        numeric amount
        string payment_method
        string notes
        timestamp paid_at
    }
```

| Archivo | Contenido |
|---|---|
| `backend/db/schema.sql` | DDL completo: tablas, checks, FKs, índices y triggers `updated_at`. |
| `backend/db/seed.sql` | 2 tiendas, 5 usuarios, 7 categorías, 17 productos, 24 dispositivos, 10 personas, 6 compras de usados, 47 ventas, 3 mantenimientos, 3 préstamos (uno a persona vencido y otro devuelto), cierre de caja, técnicos y reparaciones. |
| `backend/db/migrations/20261027_add_loan_terms.sql` | Agrega plazo, vencimiento, total, cobro y precios por ítem a los préstamos. |
| `backend/db/migrations/20261031_add_debts.sql` | Crea tabla `debts`, abonos y vinculación a inventario/personas. |
| `backend/db/migrations/20261105_add_people_supplier_customer_flags.sql` | Agrega `is_supplier` y `is_customer` a `people` para separar clientes de proveedores. |
| `backend/db/init_db.py` | Crea la base si falta y ejecuta schema + seed. |
| `backend/python/database.py` | Engine, fábrica de sesiones y ciclo de vida de la conexión. |

> [!important] Separación estricta entre Clientes y Proveedores (2026-11-05)
> La tabla `people` alberga tanto a clientes finales como a proveedores mayoristas.
> - `is_supplier = true`: Visible en `/proveedores`, selector de deudas y reportes de cuentas por pagar.
> - `is_customer = true`: Generado en ventas POS, garantías y mantenimientos.
> - Por defecto, una venta crea personas con `is_supplier = false, is_customer = true`. El módulo `/proveedores` crea personas con `is_supplier = true, is_customer = false`.

Notas de diseño:

- IDs `BIGINT GENERATED ALWAYS AS IDENTITY`.
- Dinero `NUMERIC(12,2)`; fechas `TIMESTAMPTZ`.
- Estados y roles con `CHECK` (más flexible que `ENUM` para agregar valores).
- IMEI único con índice parcial `WHERE deleted_at IS NULL`; validación Luhn en backend.
- Cédula única en `people` (el historial no se borra).
- Stock `>= 0`; ventas/préstamos con transacciones y `SELECT ... FOR UPDATE` (fases siguientes).
- Préstamos a persona como ventas a crédito: `days` (1-365), `due_date`, `total`,
  `paid_at`, `payment_method` y `sale_id`; el precio por ítem (`unit_price`) no
  puede ser menor a `unit_cost`. Al cobrar se crea una venta y un movimiento de
  caja; el stock de productos ya se descontó al crear el préstamo.
- Consecutivo por tienda en `invoice_sequences` (se actualiza en la misma transacción de venta).
- Borrado lógico con `deleted_at`; `device_events` y `audit_log` son append-only.
- Trigger `set_updated_at()` en todas las tablas con `updated_at`.

---

## 9. Problemas frecuentes

| Síntoma | Causa / solución |
|---|---|
| `password authentication failed for user "monster_user"` | Clave distinta entre PostgreSQL y `.env`. Cambia la clave con `ALTER ROLE monster_user PASSWORD '...';`. |
| `database "monster_db" does not exist` | Ejecuta `init_db.py` sin `--skip-create` o crea la base con psql. |
| `permission denied to create database` | Un DBA debe ejecutar `ALTER ROLE monster_user CREATEDB;` o crear `monster_db` manualmente. |
| `could not connect to server` | El servicio PostgreSQL está apagado o el puerto no es 5432. Revisa `Get-Service postgresql*` / `docker ps`. |
| `psql no se reconoce` | Agrega `C:\Program Files\PostgreSQL\16\bin` al PATH y abre una terminal nueva. |
| El dashboard no muestra ventas de hoy | Vuelve a ejecutar `python backend/db/init_db.py --seed-only`; el seed usa fechas relativas a `NOW()`. |
| Alertas de préstamo no aparecen | El seed crea un préstamo a persona con `due_date` vencida y otro devuelto. Verifica que el seed se haya cargado y que la migración `20261027_add_loan_terms.sql` esté aplicada. |
| Acentos raros en consola Windows | La base es UTF-8; ejecuta `chcp 65001` o usa Windows Terminal. |
| `ModuleNotFoundError: No module named 'flask'` | Activa el entorno: `.\.venv\Scripts\Activate.ps1` y vuelve a instalar `requirements.txt`. |
| `SECRET_KEY` inválida | No uses el valor de `.env.example`; genera una clave real. |

---

## 10. Backup rápido

```powershell
pg_dump "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" -Fc -f monster_backup.dump
```

Restaurar:

```powershell
pg_restore -d "postgresql://monster_user:monster_pass_2026@localhost:5432/monster_db" --clean --if-exists monster_backup.dump
```
