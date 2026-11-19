---
tags:
  - monster
  - indice
aliases:
  - Inicio
  - Índice
---

# MONSTER

Sistema de gestión multi-tienda para tiendas de tecnología: punto de venta,
inventario serializado por IMEI, compras de usados, deudas por objeto,
préstamos, mantenimientos, caja y reportes.

**Stack:** Flask (Python 3.11) · PostgreSQL 16 · JavaScript sin build · PWA.

> [!tip] Esta nota es el índice de la bóveda
> Todo documento nuevo debe enlazarse aquí para que no quede huérfano en el
> grafo. Cada nota tiene `up: "[[MONSTER]]"` en sus propiedades, así que los
> backlinks llegan solos.

## Estado actual

| Fase | Alcance | Estado |
| --- | --- | --- |
| 1 | Base, autenticación, roles, tiendas, usuarios | Completada |
| 2 | Catálogo, inventario, compras usados, etiquetas | Completada |
| 3 | Ventas, comprobante, historial, anulaciones | Completada |
| 4 | Mantenimientos, técnicos, préstamos, alertas | Completada |
| 5 | Dashboard, caja, reportes y exportaciones | Completada |
| 6 | PWA, impresión 58/80 mm, configuración, contrato de UI | Completada (pendiente confirmación) |
| 6.1 | Dispositivos por usuario: impresora, etiquetas, escáner | Completada (pendiente confirmación) |
| 6.2 | Deudas por objeto: acreedores, abonos individuales y total general | Completada |
| 7 | Puesta en producción: hardening, Gunicorn + Nginx, BD limpia | Completada (2026-11-01) |
| 7.1 | Identidad de equipos: IMEI opcional, códigos TAB-/REL- y reingreso | Completada (2026-11-01) |
| 7.2 | Garantías: reclamos, ticket de recibo y cambio por equipo del inventario | Completada (2026-11-02) |
| 7.3 | Proveedores (`/proveedores`), integración con Deudas y separación Clientes/Proveedores | Completada (2026-11-05, desplegada en producción) |

Últimos cambios: módulo de **Proveedores** (`/proveedores`) y su vinculación directa
con **Deudas**, diferenciación estricta de `people.is_supplier` vs `people.is_customer`
para no mezclar clientes de ventas con proveedores, rediseño de navegación con
Proveedores y Deudas en el grupo **ADMINISTRACIÓN**, y permisos para `administrador`
y `superadministrador`. El detalle técnico vive en [[context]] §1, §7, §8.14, §8.16, §9 y §18.

## Documentación

| Nota | Para qué sirve |
| --- | --- |
| [[context]] | Traspaso técnico completo: arquitectura, API, reglas, trampas. **Empezar aquí.** |
| [[README]] | Guía humana: instalación, fases, pruebas, seguridad. |
| [[deploy/README]] | Despliegue en VPS Ubuntu 24.04 (OpenCloud), Nginx, Gunicorn, SSL y backups. |
| [[UI_CONTRACT]] | Contrato de UI y API: ids estables, `data-*`, endpoints, roles. |
| [[README_DB]] | PostgreSQL 16 en Windows, Docker, seed y backups. |
| [[PHASE1_TESTS]] | Checklist manual de la Fase 1. |
| [[PHASE2_TESTS]] | Pruebas de catálogo, inventario, usados y etiquetas. |
| [[PHASE3_TESTS]] | Pruebas de ventas, comprobante, historial y anulaciones. |
| [[PHASE4_TESTS]] | Pruebas de mantenimientos, técnicos, préstamos y alertas. |
| [[PHASE5_TESTS]] | Pruebas de dashboard, caja, reportes y exportaciones. |
| [[PHASE6_TESTS]] | Pruebas de PWA, impresión 58/80 mm y configuración. |

### Bitácoras y registro diario

| Nota | Descripción |
| --- | --- |
| [[2026-11-05]] | Despliegue de Módulo de Proveedores, integración Deudas, separación Clientes/Proveedores y rol administrador. |
| [[2026-10-31]] | Creación inicial del módulo de Deudas y migraciones base. |

## Arranque rápido

```powershell
cd C:\Users\jhoan\Desktop\Monster_sistema\proyecto-crud

# 1. Base de datos y datos demo (DESTRUCTIVO: recrea las tablas)
.\.venv\Scripts\python.exe backend\db\init_db.py

# 2. Servidor de desarrollo
.\.venv\Scripts\python.exe backend\python\app.py
```

Aplicación: `http://127.0.0.1:5000`

### Credenciales de prueba

| Rol | Correo | Contraseña |
| --- | --- | --- |
| Superadministrador | `superadmin@monster.test` | `Super123*` |
| Administrador | `admin1@monster.test` | `Admin123*` |
| Vendedor | `vendedor1@monster.test` | `Vende123*` |

Solo existen con el seed de desarrollo. En producción el administrador se crea
con `backend/db/create_admin.py` (ver `deploy/README.md`).

## Rutas

| Área | Ruta | HTML |
| --- | --- | --- |
| Acceso | `/login` | `login.html` |
| Inicio | `/home` | `home.html` |
| Ventas | `/ventas` | `sales.html` |
| Ventas | `/ventas/historial` | `sales_history.html` |
| Catálogo | `/catalogo` | `catalog.html` |
| Inventario | `/inventario` | `inventory.html` |
| Compras de usados | `/compras-usados` | `purchases.html` |
| Proveedores | `/proveedores` | `suppliers.html` |
| Deudas | `/deudas` | `debts.html` |
| Etiquetas | `/etiquetas` | `labels.html` |
| Mantenimientos | `/mantenimientos` | `maintenance.html` |
| Técnicos | `/tecnicos` | `technicians.html` |
| Préstamos | `/prestamos` | `loans.html` |
| Caja | `/caja` | `cash.html` |
| Reportes | `/reportes` | `reports.html` |
| Dashboard | `/dashboard` | `dashboard.html` |
| Tiendas | `/tiendas` | `stores.html` |
| Usuarios | `/usuarios` | `users.html` |
| Configuración | `/configuracion` | `settings.html` |
| Dispositivos | `/dispositivos` | `devices.html` |
| Dispositivos | `/dispositivos/prueba` | `device_test.html` |
| PWA | `/offline` | `offline.html` |
| Error | `/404` | `404.html` |

## Mapa del proyecto

```text
proyecto-crud\
├─ backend\
│  ├─ python\        app.py, rutas, servicios, modelos
│  └─ db\            schema.sql, init_db.py, seed
├─ frontend\
│  ├─ html\          22 páginas
│  ├─ css\           styles.css (base) + theme.css (rediseño)
│  ├─ js\            app.js, shell.js y un archivo por página
│  ├─ fonts\         Bricolage Grotesque y Poppins 800 autoalojadas
│  ├─ icons\         iconos PWA
│  └─ sw.js          service worker
├─ docs\             contrato de UI y pruebas por fase
├─ json\             settings.json y repair_types.json (referencia)
├─ .venv\            entorno virtual (excluido de la bóveda)
├─ context.md        traspaso técnico
├─ README.md         guía humana
└─ MONSTER.md        este índice
```

## Convenciones

Resumen; el detalle está en [[context]] §10.4.

- Español en la interfaz, `snake_case` en el código.
- Paleta: rojo `#e11d2e` (acción), amarillo `#f5e400` (marca), negro `#0a0a0b`
  (bisel) y papel `#f2f2ee` (superficie).
- No renombrar ids ni atributos `data-*` de [[UI_CONTRACT]].
- Dinero en pesos enteros (COP sin centavos), redondeado con `Math.round`.
- Los totales visibles suman lo escrito; la validación completa corre al guardar.
- Sin flechitas nativas en los campos numéricos.
- Al tocar CSS/JS: subir `?v=` en los HTML y `VERSION` en `sw.js`.

## Bóveda

La bóveda **es** la carpeta del proyecto: lo que se edita en Obsidian es el
archivo real, sin copias ni exportaciones.

- `.venv/`, `__pycache__/`, `node_modules/`, `*.pyc` y `*.log` quedan excluidos
  de la búsqueda y del grafo.
- Los adjuntos nuevos caen en `docs/adjuntos/`.
- Los `.md` van en **UTF-8 sin BOM** y con saltos de línea LF.
- Los enlaces entre notas solo funcionan dentro de Obsidian: no meterlos en
  bloques de código ni en el HTML.
