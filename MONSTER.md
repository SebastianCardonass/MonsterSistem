---
tags:
  - monster
  - indice
aliases:
  - Inicio
  - Índice
updated: 2026-11-19
---

# MONSTER

Sistema de gestión multi-tienda para tiendas de tecnología. Incluye punto de
venta, inventario por IMEI o código interno, compras de usados, proveedores,
garantías, deudas, préstamos, mantenimientos, caja y reportes.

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

### Código revisado el 19 de noviembre de 2026

| Si necesitas entender… | Ve a… |
| --- | --- |
| Un equipo usado recibido como parte de pago y su efecto en caja | [[docs/OPERACION_ACTUAL#Retoma en el POS\|Retoma en el POS]] |
| Qué proveedor quedó registrado al ingresar un equipo | [[docs/OPERACION_ACTUAL#Proveedor y reparación pendiente por equipo\|Proveedor y reparación por equipo]] |
| Cómo recibir una garantía de una venta previa al sistema | [[docs/OPERACION_ACTUAL#Garantías de ventas anteriores al sistema\|Garantías de ventas anteriores al sistema]] |
| Cómo entran los gastos y abonos de deudas al Plante | [[docs/OPERACION_ACTUAL#Plante y deudas del negocio\|Plante y deudas del negocio]] |
| Qué se debe comprobar antes de actualizar PostgreSQL | [[docs/OPERACION_ACTUAL#Migraciones de noviembre\|Migraciones de noviembre]] |

La rama `main` se verificó en [GitLab](https://gitlab.com/jhoansebastianc680/monsterpos).
Para trabajar con el repositorio desde otro equipo, ver
[[context#2.6 Repositorio GitLab y bóveda|Repositorio GitLab y bóveda]]. La
verificación del VPS y de su base de datos queda pendiente.

## Documentación

| Nota | Para qué sirve |
| --- | --- |
| [[context]] | Traspaso técnico completo: arquitectura, API, reglas, trampas. **Empezar aquí.** |
| [[docs/OPERACION_ACTUAL\|Cambios recientes y verificación]] | Implementación, migraciones y pruebas manuales de los flujos incorporados en noviembre. |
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

Desde la raíz del repositorio, con `.venv` y `.env` de desarrollo configurados
según [[README#3. Instalación rápida|Instalación rápida]]. Si ya tienes una
base local preparada, basta con iniciar Flask. Para una base local nueva o un
reinicio deliberado con datos de prueba, sigue [[README_DB|la guía de PostgreSQL]].

```powershell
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
| Garantías | `/garantias` | `warranties.html` |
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
│  ├─ python\        app.py, servicios, modelos y utilidades
│  ├─ routes\        Blueprints de la API
│  ├─ templates\     comprobantes, tickets y facturas HTML
│  └─ db\            schema.sql, init_db.py, seed
├─ frontend\
│  ├─ html\          24 páginas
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

Abre la carpeta del proyecto como bóveda en Obsidian. Las notas son archivos
Markdown del repositorio y la configuración de `.obsidian/` es local.

- `.venv/`, `__pycache__/`, `node_modules/`, `*.pyc` y `*.log` quedan excluidos
  de la búsqueda y del grafo.
- Los adjuntos nuevos caen en `docs/adjuntos/`.
- Los `.md` van en **UTF-8 sin BOM** y con saltos de línea LF.
- Los enlaces entre notas solo funcionan dentro de Obsidian: no meterlos en
  bloques de código ni en el HTML.
