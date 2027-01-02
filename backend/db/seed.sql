-- ============================================================================
-- MONSTER - Datos de prueba (PostgreSQL 16)
-- Repetible: TRUNCATE ... RESTART IDENTITY CASCADE al inicio.
-- Fechas relativas a NOW() para que dashboard/alertas siempre funcionen.
-- Credenciales:
--   superadmin@monster.test / Super123*
--   admin1@monster.test     / Admin123*   (Monster Centro)
--   admin2@monster.test     / Admin123*   (Monster Norte)
--   vendedor1@monster.test  / Vende123*   (Monster Centro)
--   vendedor2@monster.test  / Vende123*   (Monster Norte)
-- ============================================================================

BEGIN;

TRUNCATE TABLE
    audit_log, alerts_state, cash_movements, cash_closings, cash_openings,
    device_events, loan_items, loans, maintenance_orders, repair_types,
    technicians, sale_items, sales, purchase_items, purchases,
    stock_movements, stock_levels, invoice_sequences, settings, devices,
    catalog_products, categories, people, users, stores
RESTART IDENTITY CASCADE;

-- ---------------------------------------------------------------------------
-- Tiendas
-- ---------------------------------------------------------------------------
INSERT INTO stores (name, code, address, phone, email, timezone, is_active)
VALUES
    ('Monster Centro', 'CEN', 'Calle 10 # 5-20, Local 101', '3101110001', 'centro@monster.test', 'America/Bogota', TRUE),
    ('Monster Norte',  'NOR', 'Carrera 45 # 80-12, Local 204', '3101110002', 'norte@monster.test', 'America/Bogota', TRUE);

INSERT INTO invoice_sequences (store_id, prefix, next_number)
SELECT id, code, 1 FROM stores;

-- ---------------------------------------------------------------------------
-- Usuarios (hashes bcrypt reales, costo 12)
-- ---------------------------------------------------------------------------
INSERT INTO users (store_id, full_name, email, password_hash, role, phone, is_active)
VALUES
    (NULL, 'Superadministrador Monster', 'superadmin@monster.test',
     '$2b$12$088JaTVLg3rl3AWr8S4Nm.2ed8Bi1ok8sVpvk4KNPz/4R6dokRujm', 'superadministrador', '3000000001', TRUE),
    ((SELECT id FROM stores WHERE code = 'CEN'), 'Andrea Administradora Centro', 'admin1@monster.test',
     '$2b$12$MmlenW/fVhOeJVpH3fN5Nu0/hkUbzDT6PFMNRK4cMg5xFu8ne1tu2', 'administrador', '3000000002', TRUE),
    ((SELECT id FROM stores WHERE code = 'NOR'), 'Jorge Administrador Norte', 'admin2@monster.test',
     '$2b$12$MmlenW/fVhOeJVpH3fN5Nu0/hkUbzDT6PFMNRK4cMg5xFu8ne1tu2', 'administrador', '3000000003', TRUE),
    ((SELECT id FROM stores WHERE code = 'CEN'), 'Viviana Vendedora Centro', 'vendedor1@monster.test',
     '$2b$12$AL2e0GAxOWaEbkNLRK.yV.39XHsRoESNH/UoihSy00tUzslXY0fA2', 'vendedor', '3000000004', TRUE),
    ((SELECT id FROM stores WHERE code = 'NOR'), 'Felipe Vendedor Norte', 'vendedor2@monster.test',
     '$2b$12$AL2e0GAxOWaEbkNLRK.yV.39XHsRoESNH/UoihSy00tUzslXY0fA2', 'vendedor', '3000000005', TRUE);

-- ---------------------------------------------------------------------------
-- Personas (cédulas ficticias)
-- ---------------------------------------------------------------------------
INSERT INTO people (document_type, document_number, first_name, last_name, email, phone, address, notes)
VALUES
    ('CC', '1010101010', 'Juan',      'Pérez',    'juan.perez@example.test',    '3101000001', 'Cra 12 # 34-56', 'Vende equipos usados'),
    ('CC', '1020202020', 'María',     'López',    'maria.lopez@example.test',   '3101000002', 'Calle 23 # 45-67', 'Vende equipos usados'),
    ('CC', '1030303030', 'Carlos',    'Ramírez',  'carlos.ramirez@example.test','3101000003', 'Av 68 # 22-10', 'Vende equipos usados'),
    ('CC', '1040404040', 'Ana',       'Torres',   'ana.torres@example.test',    '3101000004', 'Cra 7 # 12-34', 'Vende equipos usados'),
    ('CC', '1050505050', 'Luis',      'Martínez', 'luis.martinez@example.test', '3101000005', 'Calle 80 # 10-20', 'Cliente frecuente'),
    ('CC', '1060606060', 'Sofía',     'Herrera',  'sofia.herrera@example.test', '3101000006', 'Cra 15 # 90-12', 'Cliente'),
    ('CC', '1070707070', 'Diego',     'Castro',   'diego.castro@example.test',  '3101000007', 'Calle 53 # 20-30', 'Cliente'),
    ('CC', '1080808080', 'Valentina', 'Rojas',    'valentina.rojas@example.test','3101000008','Cra 30 # 40-50', 'Cliente'),
    ('CC', '1090909090', 'Pedro',     'Sánchez',  'pedro.sanchez@example.test', '3101000009', 'Calle 5 # 6-7', 'Cliente'),
    ('CC', '1101010101', 'Camila',    'Vargas',   'camila.vargas@example.test', '3101000010', 'Cra 50 # 60-70', 'Cliente');

-- ---------------------------------------------------------------------------
-- Categorías (extensibles)
-- ---------------------------------------------------------------------------
INSERT INTO categories (name, description, control_type, allows_used, has_battery, has_memory)
VALUES
    ('Teléfonos',         'Teléfonos nuevos y usados controlados por IMEI', 'serializado', TRUE, TRUE, TRUE),
    ('Tablets',           'Tablets nuevas y usadas controladas por IMEI/serial', 'serializado', TRUE, TRUE, TRUE),
    ('Relojes',           'Relojes inteligentes serializados', 'serializado', TRUE, TRUE, FALSE),
    ('Portátiles',        'Portátiles nuevos y usados controlados por código interno o serial', 'serializado', TRUE, TRUE, TRUE),
    ('Fundas',            'Fundas por cantidad', 'por_cantidad', FALSE, FALSE, FALSE),
    ('Carcasas',          'Carcasas por cantidad', 'por_cantidad', FALSE, FALSE, FALSE),
    ('Vidrios templados', 'Protectores de pantalla por cantidad', 'por_cantidad', FALSE, FALSE, FALSE),
    ('Audífonos',         'Audífonos y accesorios de audio por cantidad', 'por_cantidad', FALSE, FALSE, FALSE);

-- ---------------------------------------------------------------------------
-- Catálogo (17 productos con código de barras EAN-13 válido)
-- ---------------------------------------------------------------------------
INSERT INTO catalog_products (category_id, name, brand, sku, barcode, suggested_price, cost, attributes)
VALUES
    ((SELECT id FROM categories WHERE name = 'Audífonos'), 'AirPods 1', 'Apple', 'AUD-AP1', '7701000000016', 250000, 150000, '{"conexion":"Bluetooth"}'),
    ((SELECT id FROM categories WHERE name = 'Audífonos'), 'AirPods 2', 'Apple', 'AUD-AP2', '7701000000023', 420000, 260000, '{"conexion":"Bluetooth"}'),
    ((SELECT id FROM categories WHERE name = 'Audífonos'), 'AirPods 3', 'Apple', 'AUD-AP3', '7701000000030', 590000, 380000, '{"conexion":"Bluetooth"}'),
    ((SELECT id FROM categories WHERE name = 'Audífonos'), 'AirPods Pro', 'Apple', 'AUD-APPRO', '7701000000047', 850000, 560000, '{"conexion":"Bluetooth","cancelacion_ruido":true}'),
    ((SELECT id FROM categories WHERE name = 'Audífonos'), 'Audífonos JBL T110', 'JBL', 'AUD-JBL110', '7701000000054', 120000, 65000, '{"conexion":"3.5 mm"}'),
    ((SELECT id FROM categories WHERE name = 'Fundas'), 'Funda iPhone 13', 'Monster', 'FUN-IP13', '7701000000061', 45000, 18000, '{"modelo":"iPhone 13"}'),
    ((SELECT id FROM categories WHERE name = 'Fundas'), 'Funda iPhone 14', 'Monster', 'FUN-IP14', '7701000000078', 50000, 20000, '{"modelo":"iPhone 14"}'),
    ((SELECT id FROM categories WHERE name = 'Fundas'), 'Funda iPhone 15', 'Monster', 'FUN-IP15', '7701000000085', 55000, 22000, '{"modelo":"iPhone 15"}'),
    ((SELECT id FROM categories WHERE name = 'Fundas'), 'Funda Samsung Galaxy S23', 'Monster', 'FUN-S23', '7701000000092', 45000, 18000, '{"modelo":"Galaxy S23"}'),
    ((SELECT id FROM categories WHERE name = 'Fundas'), 'Funda Samsung Galaxy S24', 'Monster', 'FUN-S24', '7701000000108', 50000, 20000, '{"modelo":"Galaxy S24"}'),
    ((SELECT id FROM categories WHERE name = 'Vidrios templados'), 'Vidrio templado iPhone 13', 'Monster', 'VID-IP13', '7701000000115', 25000, 8000, '{"modelo":"iPhone 13"}'),
    ((SELECT id FROM categories WHERE name = 'Vidrios templados'), 'Vidrio templado iPhone 14', 'Monster', 'VID-IP14', '7701000000122', 25000, 8000, '{"modelo":"iPhone 14"}'),
    ((SELECT id FROM categories WHERE name = 'Vidrios templados'), 'Vidrio templado iPhone 15', 'Monster', 'VID-IP15', '7701000000139', 30000, 10000, '{"modelo":"iPhone 15"}'),
    ((SELECT id FROM categories WHERE name = 'Vidrios templados'), 'Vidrio templado Samsung Galaxy S23', 'Monster', 'VID-S23', '7701000000146', 25000, 8000, '{"modelo":"Galaxy S23"}'),
    ((SELECT id FROM categories WHERE name = 'Carcasas'), 'Carcasa iPhone 15 transparente', 'Monster', 'CAR-IP15T', '7701000000153', 60000, 25000, '{"modelo":"iPhone 15"}'),
    ((SELECT id FROM categories WHERE name = 'Carcasas'), 'Carcasa Samsung Galaxy S24 negra', 'Monster', 'CAR-S24N', '7701000000160', 55000, 22000, '{"modelo":"Galaxy S24"}'),
    ((SELECT id FROM categories WHERE name = 'Carcasas'), 'Carcasa iPhone 14 silicona', 'Monster', 'CAR-IP14S', '7701000000177', 65000, 28000, '{"modelo":"iPhone 14"}');

-- ---------------------------------------------------------------------------
-- Stock inicial por tienda (productos por cantidad)
-- ---------------------------------------------------------------------------
INSERT INTO stock_levels (store_id, catalog_product_id, quantity, min_quantity)
SELECT s.id, p.id, CASE WHEN s.code = 'CEN' THEN 40 ELSE 30 END, 5
FROM stores s CROSS JOIN catalog_products p;

INSERT INTO stock_movements (store_id, catalog_product_id, movement_type, quantity, unit_cost, reason, reference_type, user_id, created_at)
SELECT sl.store_id, sl.catalog_product_id, 'entrada', sl.quantity, p.cost, 'Carga inicial de inventario', 'seed',
       CASE WHEN s.code = 'CEN' THEN (SELECT id FROM users WHERE email = 'admin1@monster.test')
            ELSE (SELECT id FROM users WHERE email = 'admin2@monster.test') END,
       NOW() - INTERVAL '60 days'
FROM stock_levels sl
JOIN stores s ON s.id = sl.store_id
JOIN catalog_products p ON p.id = sl.catalog_product_id;

-- ---------------------------------------------------------------------------
-- Dispositivos serializados (24: 16 teléfonos, 5 tablets, 3 relojes)
-- Todos los IMEI son de 15 dígitos y válidos por Luhn.
-- ---------------------------------------------------------------------------
INSERT INTO devices (
    imei, category_id, brand, model, color, memory_gb, battery_percent, condition,
    observations, purchase_price, sale_price, store_id, status, created_by, created_at, updated_at
)
SELECT
    d.imei, c.id, d.brand, d.model, d.color, d.memory_gb, d.battery_percent, d.condition,
    d.observations, d.purchase_price, d.sale_price, s.id, 'en_stock', u.id,
    NOW() - (d.age_days || ' days')::interval,
    NOW() - (d.age_days || ' days')::interval
FROM (VALUES
    ('353918100000013', 'Teléfonos', 'Apple',    'iPhone 13',                'Azul',              128, 100, 'nuevo',     'Equipo nuevo sellado',                2100000, 2499000, 'CEN', 45),
    ('353918100000021', 'Teléfonos', 'Apple',    'iPhone 14',                'Negro',             128, 100, 'nuevo',     'Equipo nuevo sellado',                2450000, 2899000, 'CEN', 45),
    ('353918100000039', 'Teléfonos', 'Apple',    'iPhone 15',                'Titanio natural',   256, 100, 'nuevo',     'Equipo nuevo sellado',                3200000, 3799000, 'NOR', 45),
    ('353918100000047', 'Teléfonos', 'Samsung',  'Galaxy S23',               'Verde',             256, 100, 'nuevo',     'Equipo nuevo sellado',                2100000, 2599000, 'CEN', 45),
    ('353918110000011', 'Teléfonos', 'Samsung',  'Galaxy S24',               'Gris',              128, 100, 'exhibicion','Equipo de exhibición en vitrina',     2400000, 2899000, 'NOR', 45),
    ('353918110000029', 'Teléfonos', 'Xiaomi',   'Redmi Note 13',            'Azul',              256, 100, 'nuevo',     'Equipo nuevo sellado',                 850000, 1099000, 'CEN', 45),
    ('353918110000037', 'Teléfonos', 'Motorola', 'Moto G84',                 'Azul',              256, 100, 'nuevo',     'Equipo nuevo sellado',                 780000,  999000, 'NOR', 45),
    ('353918110000045', 'Teléfonos', 'Apple',    'iPhone 12',                'Blanco',             64,  87, 'recibido',  'Usado recibido, batería al 87%',      1100000, 1499000, 'CEN', 25),
    ('353918120000019', 'Teléfonos', 'Apple',    'iPhone 11',                'Negro',              64,  82, 'recibido',  'Usado recibido, detalles en marco',    850000, 1199000, 'NOR', 25),
    ('353918120000027', 'Teléfonos', 'Samsung',  'Galaxy A54',               'Violeta',           128,  91, 'recibido',  'Usado recibido con caja',              900000, 1249000, 'CEN', 15),
    ('353918120000035', 'Teléfonos', 'Apple',    'iPhone 13 Pro',            'Grafito',           256,  89, 'recibido',  'Usado recibido, pantalla impecable',  1800000, 2299000, 'CEN', 20),
    ('353918120000043', 'Teléfonos', 'Samsung',  'Galaxy S22',               'Negro',             128,  84, 'recibido',  'Usado recibido, batería al 84%',      1000000, 1399000, 'NOR', 18),
    ('353918130000017', 'Teléfonos', 'Xiaomi',   'Redmi 12',                 'Azul',              128, 100, 'nuevo',     'Equipo nuevo sellado',                 650000,  849000, 'NOR', 24),
    ('353918130000025', 'Teléfonos', 'Apple',    'iPhone SE 2022',           'Blanco',             64,  94, 'exhibicion','Equipo de exhibición',                1050000, 1399000, 'CEN', 40),
    ('353918130000033', 'Teléfonos', 'Motorola', 'Edge 40',                  'Negro',             256, 100, 'nuevo',     'Equipo nuevo sellado',                1100000, 1449000, 'CEN', 45),
    ('353918130000041', 'Teléfonos', 'Samsung',  'Galaxy A34',               'Plateado',          128,  93, 'recibido',  'Usado recibido con cargador',          800000, 1099000, 'NOR', 8),
    ('353918140000015', 'Tablets',   'Apple',    'iPad 9',                   'Gris',               64, 100, 'nuevo',     'Equipo nuevo sellado',                1300000, 1699000, 'CEN', 45),
    ('353918140000023', 'Tablets',   'Apple',    'iPad 10',                  'Azul',               64, 100, 'exhibicion','Equipo de exhibición',                1750000, 2199000, 'NOR', 45),
    ('353918140000031', 'Tablets',   'Samsung',  'Galaxy Tab A9',            'Grafito',            64, 100, 'nuevo',     'Equipo nuevo sellado',                 800000, 1099000, 'CEN', 45),
    ('353918140000049', 'Tablets',   'Apple',    'iPad Air 5',               'Fucsia',            256,  90, 'recibido',  'Usado recibido con Magic Keyboard',   2300000, 2899000, 'NOR', 12),
    ('351234560000010', 'Tablets',   'Samsung',  'Galaxy Tab S6 Lite',       'Azul',              128,  86, 'recibido',  'Usado recibido con lápiz',             950000, 1299000, 'CEN', 15),
    ('351234560000028', 'Relojes',   'Apple',    'Watch SE 2 (44 mm)',       'Negro',           NULL, 100, 'nuevo',     'Equipo nuevo sellado',                 950000, 1299000, 'CEN', 45),
    ('351234560000036', 'Relojes',   'Apple',    'Watch Series 9 (45 mm)',   'Blanco',          NULL, 100, 'exhibicion','Equipo de exhibición',                1600000, 1999000, 'NOR', 45),
    ('351234560000044', 'Relojes',   'Samsung',  'Galaxy Watch 6 (44 mm)',   'Negro',           NULL, 100, 'nuevo',     'Equipo nuevo sellado',                 850000, 1099000, 'CEN', 45)
) AS d(imei, category_name, brand, model, color, memory_gb, battery_percent, condition,
       observations, purchase_price, sale_price, store_code, age_days)
JOIN categories c ON c.name = d.category_name
JOIN stores s ON s.code = d.store_code
JOIN users u ON u.email = CASE WHEN d.store_code = 'CEN' THEN 'admin1@monster.test' ELSE 'admin2@monster.test' END;

-- Evento base de ingreso para cada equipo
INSERT INTO device_events (device_id, store_id, user_id, event_type, description, created_at)
SELECT d.id, d.store_id, d.created_by, 'ingreso',
       'Ingreso inicial al inventario: ' || d.brand || ' ' || d.model || ' (' || d.condition || ')',
       d.created_at
FROM devices d;

-- ---------------------------------------------------------------------------
-- Compras de equipos usados (con vendedor obligatorio)
-- ---------------------------------------------------------------------------
WITH p AS (
    INSERT INTO purchases (store_id, purchase_type, person_id, user_id, total, payment_method, notes, created_at)
    VALUES (
        (SELECT id FROM stores WHERE code = 'CEN'), 'usado',
        (SELECT id FROM people WHERE document_number = '1010101010'),
        (SELECT id FROM users WHERE email = 'admin1@monster.test'),
        1950000, 'efectivo', 'Compra de dos equipos usados', NOW() - INTERVAL '25 days'
    ) RETURNING id, store_id, user_id, person_id, created_at
)
INSERT INTO purchase_items (purchase_id, device_id, description, quantity, unit_cost, subtotal)
SELECT p.id, d.id, d.brand || ' ' || d.model || ' IMEI ' || d.imei, 1, d.purchase_price, d.purchase_price
FROM p
JOIN devices d ON d.imei IN ('353918120000019', '353918110000045')
JOIN people pe ON pe.id = p.person_id;

WITH p AS (
    INSERT INTO purchases (store_id, purchase_type, person_id, user_id, total, payment_method, notes, created_at)
    VALUES (
        (SELECT id FROM stores WHERE code = 'CEN'), 'usado',
        (SELECT id FROM people WHERE document_number = '1020202020'),
        (SELECT id FROM users WHERE email = 'admin1@monster.test'),
        1800000, 'transferencia', 'iPhone 13 Pro recibido', NOW() - INTERVAL '20 days'
    ) RETURNING id
)
INSERT INTO purchase_items (purchase_id, device_id, description, quantity, unit_cost, subtotal)
SELECT p.id, d.id, d.brand || ' ' || d.model || ' IMEI ' || d.imei, 1, d.purchase_price, d.purchase_price
FROM p JOIN devices d ON d.imei = '353918120000035';

WITH p AS (
    INSERT INTO purchases (store_id, purchase_type, person_id, user_id, total, payment_method, notes, created_at)
    VALUES (
        (SELECT id FROM stores WHERE code = 'NOR'), 'usado',
        (SELECT id FROM people WHERE document_number = '1030303030'),
        (SELECT id FROM users WHERE email = 'admin2@monster.test'),
        1000000, 'efectivo', 'Galaxy S22 recibido', NOW() - INTERVAL '18 days'
    ) RETURNING id
)
INSERT INTO purchase_items (purchase_id, device_id, description, quantity, unit_cost, subtotal)
SELECT p.id, d.id, d.brand || ' ' || d.model || ' IMEI ' || d.imei, 1, d.purchase_price, d.purchase_price
FROM p JOIN devices d ON d.imei = '353918120000043';

WITH p AS (
    INSERT INTO purchases (store_id, purchase_type, person_id, user_id, total, payment_method, notes, created_at)
    VALUES (
        (SELECT id FROM stores WHERE code = 'CEN'), 'usado',
        (SELECT id FROM people WHERE document_number = '1040404040'),
        (SELECT id FROM users WHERE email = 'admin1@monster.test'),
        1850000, 'transferencia', 'Equipo y tablet usados', NOW() - INTERVAL '15 days'
    ) RETURNING id
)
INSERT INTO purchase_items (purchase_id, device_id, description, quantity, unit_cost, subtotal)
SELECT p.id, d.id, d.brand || ' ' || d.model || ' IMEI ' || d.imei, 1, d.purchase_price, d.purchase_price
FROM p
JOIN devices d ON d.imei IN ('353918120000027', '351234560000010');

WITH p AS (
    INSERT INTO purchases (store_id, purchase_type, person_id, user_id, total, payment_method, notes, created_at)
    VALUES (
        (SELECT id FROM stores WHERE code = 'NOR'), 'usado',
        (SELECT id FROM people WHERE document_number = '1050505050'),
        (SELECT id FROM users WHERE email = 'admin2@monster.test'),
        2300000, 'efectivo', 'iPad Air 5 recibido', NOW() - INTERVAL '12 days'
    ) RETURNING id
)
INSERT INTO purchase_items (purchase_id, device_id, description, quantity, unit_cost, subtotal)
SELECT p.id, d.id, d.brand || ' ' || d.model || ' IMEI ' || d.imei, 1, d.purchase_price, d.purchase_price
FROM p JOIN devices d ON d.imei = '353918140000049';

WITH p AS (
    INSERT INTO purchases (store_id, purchase_type, person_id, user_id, total, payment_method, notes, created_at)
    VALUES (
        (SELECT id FROM stores WHERE code = 'NOR'), 'usado',
        (SELECT id FROM people WHERE document_number = '1060606060'),
        (SELECT id FROM users WHERE email = 'admin2@monster.test'),
        800000, 'efectivo', 'Galaxy A34 recibido', NOW() - INTERVAL '8 days'
    ) RETURNING id
)
INSERT INTO purchase_items (purchase_id, device_id, description, quantity, unit_cost, subtotal)
SELECT p.id, d.id, d.brand || ' ' || d.model || ' IMEI ' || d.imei, 1, d.purchase_price, d.purchase_price
FROM p JOIN devices d ON d.imei = '353918130000041';

-- Eventos de compra y etiqueta para equipos usados
INSERT INTO device_events (device_id, store_id, user_id, person_id, event_type, description, purchase_id, created_at)
SELECT pi.device_id, p.store_id, p.user_id, p.person_id, 'compra',
       'Compra de usado a ' || pe.first_name || ' ' || pe.last_name ||
       ' (CC ' || pe.document_number || ') por $' || p.total::text,
       p.id, p.created_at + INTERVAL '1 minute'
FROM purchase_items pi
JOIN purchases p ON p.id = pi.purchase_id
JOIN people pe ON pe.id = p.person_id
WHERE pi.device_id IS NOT NULL;

INSERT INTO device_events (device_id, store_id, user_id, event_type, description, created_at)
SELECT pi.device_id, p.store_id, p.user_id, 'etiqueta',
       'Etiqueta Code128 generada para el IMEI ' || d.imei,
       p.created_at + INTERVAL '5 minutes'
FROM purchase_items pi
JOIN purchases p ON p.id = pi.purchase_id
JOIN devices d ON d.id = pi.device_id
WHERE pi.device_id IS NOT NULL;

-- Egresos de caja por compras de usados pagadas en efectivo
INSERT INTO cash_movements (store_id, user_id, business_date, movement_type, concept, amount, payment_method, reference_type, reference_id, created_at)
SELECT p.store_id, p.user_id, (p.created_at AT TIME ZONE 'America/Bogota')::date, 'egreso',
       'Compra de usado a ' || pe.first_name || ' ' || pe.last_name,
       p.total, 'efectivo', 'purchase', p.id, p.created_at
FROM purchases p
JOIN people pe ON pe.id = p.person_id
WHERE p.payment_method = 'efectivo';

-- ---------------------------------------------------------------------------
-- Técnicos y tipos de reparación
-- ---------------------------------------------------------------------------
INSERT INTO technicians (store_id, name, phone)
VALUES
    ((SELECT id FROM stores WHERE code = 'CEN'), 'Carlos Pérez',  '3101112233'),
    ((SELECT id FROM stores WHERE code = 'CEN'), 'Laura Gómez',   '3202223344'),
    ((SELECT id FROM stores WHERE code = 'NOR'), 'Andrés Ruiz',   '3153334455'),
    ((SELECT id FROM stores WHERE code = 'NOR'), 'Diana Torres',  '3004445566');

INSERT INTO repair_types (name, default_hours, description)
VALUES
    ('Cambio de pantalla',        24, 'Reemplazo de módulo de pantalla'),
    ('Cambio de batería',          4, 'Reemplazo de batería original o compatible'),
    ('Cambio de pin de carga',     8, 'Reparación o reemplazo del puerto de carga'),
    ('Cambio de cámara',           6, 'Cámara frontal o trasera'),
    ('Cambio de altavoz',          4, 'Altavoz principal o auricular'),
    ('Cambio de botón de encendido', 5, 'Reparación del botón de power'),
    ('Limpieza por humedad',      48, 'Limpieza ultrasónica y revisión de placa'),
    ('Actualización de software',  2, 'Flasheo y actualización de sistema'),
    ('Cambio de tapa trasera',     6, 'Reemplazo de tapa trasera'),
    ('Cambio de coca trasera',     6, 'Reemplazo de coca o tapa trasera'),
    ('Cambio de flex',             6, 'Reemplazo del flex de carga, pantalla o botones');

-- Marcas y modelos editables para portátiles.
INSERT INTO device_catalog_options (kind, option_type, brand, name)
VALUES
    ('laptop', 'brand', NULL, 'Apple MacBook'),
    ('laptop', 'brand', NULL, 'Lenovo'),
    ('laptop', 'brand', NULL, 'HP'),
    ('laptop', 'brand', NULL, 'Dell'),
    ('laptop', 'brand', NULL, 'Asus'),
    ('laptop', 'brand', NULL, 'Acer'),
    ('laptop', 'brand', NULL, 'MSI'),
    ('laptop', 'brand', NULL, 'Samsung'),
    ('laptop', 'brand', NULL, 'Huawei'),
    ('laptop', 'brand', NULL, 'Microsoft Surface'),
    ('laptop', 'brand', NULL, 'Gigabyte'),
    ('laptop', 'brand', NULL, 'LG'),
    ('laptop', 'model', 'Lenovo', 'IdeaPad'),
    ('laptop', 'model', 'Lenovo', 'ThinkPad'),
    ('laptop', 'model', 'Lenovo', 'Legion'),
    ('laptop', 'model', 'Lenovo', 'LOQ'),
    ('laptop', 'model', 'HP', 'Pavilion'),
    ('laptop', 'model', 'HP', 'Victus'),
    ('laptop', 'model', 'HP', 'Omen'),
    ('laptop', 'model', 'HP', 'EliteBook'),
    ('laptop', 'model', 'Dell', 'Inspiron'),
    ('laptop', 'model', 'Dell', 'Latitude'),
    ('laptop', 'model', 'Dell', 'XPS'),
    ('laptop', 'model', 'Dell', 'Alienware'),
    ('laptop', 'model', 'Asus', 'Vivobook'),
    ('laptop', 'model', 'Asus', 'Zenbook'),
    ('laptop', 'model', 'Asus', 'ROG'),
    ('laptop', 'model', 'Asus', 'TUF'),
    ('laptop', 'model', 'Acer', 'Aspire'),
    ('laptop', 'model', 'Acer', 'Nitro'),
    ('laptop', 'model', 'Acer', 'Predator'),
    ('laptop', 'model', 'Acer', 'Swift');

-- ---------------------------------------------------------------------------
-- Mantenimientos: 1 en curso, 1 vencido y 1 devuelto
-- ---------------------------------------------------------------------------
INSERT INTO maintenance_orders (
    device_id, store_id, technician_id, repair_type_id, comment, estimated_hours,
    sent_at, due_at, status, created_by
)
VALUES
    (
        (SELECT id FROM devices WHERE imei = '353918130000033'),
        (SELECT id FROM stores WHERE code = 'CEN'),
        (SELECT id FROM technicians WHERE name = 'Carlos Pérez'),
        (SELECT id FROM repair_types WHERE name = 'Cambio de pantalla'),
        'Pantalla partida, el cliente aprobó la reparación.',
        48, NOW() - INTERVAL '1 day', NOW() + INTERVAL '1 day', 'en_servicio',
        (SELECT id FROM users WHERE email = 'admin1@monster.test')
    ),
    (
        (SELECT id FROM devices WHERE imei = '353918130000041'),
        (SELECT id FROM stores WHERE code = 'NOR'),
        (SELECT id FROM technicians WHERE name = 'Diana Torres'),
        (SELECT id FROM repair_types WHERE name = 'Cambio de pantalla'),
        'Equipo recibido con pantalla rota; reparación vencida.',
        72, NOW() - INTERVAL '5 days', NOW() - INTERVAL '2 days', 'en_servicio',
        (SELECT id FROM users WHERE email = 'admin2@monster.test')
    ),
    (
        (SELECT id FROM devices WHERE imei = '353918130000017'),
        (SELECT id FROM stores WHERE code = 'NOR'),
        (SELECT id FROM technicians WHERE name = 'Andrés Ruiz'),
        (SELECT id FROM repair_types WHERE name = 'Limpieza por humedad'),
        'Equipo con humedad, limpieza realizada.',
        48, NOW() - INTERVAL '12 days', NOW() - INTERVAL '10 days', 'devuelto',
        (SELECT id FROM users WHERE email = 'admin2@monster.test')
    );

UPDATE maintenance_orders
SET returned_at = NOW() - INTERVAL '8 days',
    cost = 120000,
    notes = 'Limpieza exitosa. Equipo entregado al inventario.'
WHERE status = 'devuelto';

UPDATE devices SET status = 'en_servicio'
WHERE imei IN ('353918130000033', '353918130000041');

-- Equipos usados en stock que quedaron con reparación pendiente
UPDATE devices SET repair_pending = TRUE
WHERE imei IN ('353918120000027', '353918140000049');

INSERT INTO device_events (device_id, store_id, user_id, event_type, description, maintenance_order_id, created_at)
SELECT m.device_id, m.store_id, m.created_by, 'servicio',
       'Equipo enviado a servicio con ' || t.name || ' (' || r.name || '). Tiempo estimado: ' ||
       m.estimated_hours || ' horas.',
       m.id, m.sent_at
FROM maintenance_orders m
JOIN technicians t ON t.id = m.technician_id
JOIN repair_types r ON r.id = m.repair_type_id;

INSERT INTO device_events (device_id, store_id, user_id, event_type, description, maintenance_order_id, created_at)
SELECT m.device_id, m.store_id, m.created_by, 'retorno',
       'Equipo devuelto del servicio técnico. Costo: $' || m.cost::text || '.',
       m.id, m.returned_at
FROM maintenance_orders m
WHERE m.status = 'devuelto';

-- ---------------------------------------------------------------------------
-- Préstamos: entre tiendas abierto y préstamos a persona (venta a crédito)
-- ---------------------------------------------------------------------------
INSERT INTO loans (loan_type, origin_store_id, destination_store_id, person_id, status, loan_date,
                   due_date, term_days, total, confirmed_by, confirmed_at, returned_at,
                   requested_by, notes)
VALUES
    (
        'entre_tiendas',
        (SELECT id FROM stores WHERE code = 'NOR'),
        (SELECT id FROM stores WHERE code = 'CEN'),
        NULL, 'abierto', NOW() - INTERVAL '2 days',
        NULL, NULL, 0,
        (SELECT id FROM users WHERE email = 'admin1@monster.test'), NOW() - INTERVAL '2 days', NULL,
        (SELECT id FROM users WHERE email = 'admin2@monster.test'),
        'Equipo solicitado para exhibición en Monster Centro.'
    ),
    (
        'persona',
        (SELECT id FROM stores WHERE code = 'NOR'),
        NULL,
        (SELECT id FROM people WHERE document_number = '1060606060'),
        'abierto', NOW() - INTERVAL '8 days',
        NOW() - INTERVAL '5 days', 3, 0, NULL, NULL, NULL,
        (SELECT id FROM users WHERE email = 'vendedor2@monster.test'),
        'Venta a crédito con plazo de 3 días. Cliente pendiente de pago.'
    ),
    (
        'persona',
        (SELECT id FROM stores WHERE code = 'CEN'),
        NULL,
        (SELECT id FROM people WHERE document_number = '1090909090'),
        'devuelto', NOW() - INTERVAL '12 days',
        NOW() - INTERVAL '4 days', 8, 0, NULL, NULL, NOW() - INTERVAL '6 days',
        (SELECT id FROM users WHERE email = 'vendedor1@monster.test'),
        'Equipo devuelto en buen estado antes de pagar.'
    );

INSERT INTO loan_items (loan_id, device_id, quantity, unit_price, unit_cost, notes)
SELECT l.id, d.id, 1,
       CASE WHEN l.loan_type = 'persona' THEN d.sale_price ELSE 0 END,
       CASE WHEN l.loan_type = 'persona' THEN d.purchase_price ELSE 0 END,
       'Equipo serializado'
FROM loans l
JOIN devices d ON d.imei = CASE l.loan_type
    WHEN 'entre_tiendas' THEN '353918100000039'
    WHEN 'persona' THEN CASE WHEN l.loan_date < NOW() - INTERVAL '10 days' THEN '353918130000025' ELSE '353918120000043' END
END;

UPDATE loans l
SET total = COALESCE((
    SELECT SUM(li.unit_price * li.quantity)
    FROM loan_items li
    WHERE li.loan_id = l.id
), 0)
WHERE l.loan_type = 'persona';

UPDATE devices SET status = 'prestado'
WHERE imei IN ('353918100000039', '353918120000043');

INSERT INTO device_events (device_id, store_id, user_id, person_id, event_type, description, loan_id, created_at)
SELECT li.device_id, l.origin_store_id, l.requested_by, l.person_id, 'prestamo',
       CASE WHEN l.loan_type = 'entre_tiendas'
            THEN 'Préstamo entre tiendas: Monster Norte -> Monster Centro.'
            ELSE 'Préstamo a persona externa (' || pe.first_name || ' ' || pe.last_name || ').'
       END,
       l.id, l.loan_date
FROM loans l
JOIN loan_items li ON li.loan_id = l.id
LEFT JOIN people pe ON pe.id = l.person_id;

INSERT INTO device_events (device_id, store_id, user_id, event_type, description, loan_id, created_at)
SELECT li.device_id, l.destination_store_id, l.confirmed_by, 'recepcion',
       'Recepción confirmada por la tienda destino.', l.id, l.confirmed_at
FROM loans l
JOIN loan_items li ON li.loan_id = l.id
WHERE l.loan_type = 'entre_tiendas' AND l.confirmed_at IS NOT NULL;

INSERT INTO device_events (device_id, store_id, user_id, event_type, description, loan_id, created_at)
SELECT li.device_id, l.origin_store_id, l.requested_by, 'devolucion',
       'Préstamo finalizado y equipo devuelto al inventario.', l.id, l.returned_at
FROM loans l
JOIN loan_items li ON li.loan_id = l.id
WHERE l.status = 'devuelto';

-- ---------------------------------------------------------------------------
-- Ventas: 47 ventas en los últimos 30 días, métodos mixtos,
-- 6 dispositivos vendidos (con comprador obligatorio) y productos.
-- Consecutivos por tienda dentro del mismo bloque.
-- ---------------------------------------------------------------------------
DO $$
DECLARE
    v_cen_id BIGINT;
    v_nor_id BIGINT;
    v_cen_prefix TEXT;
    v_nor_prefix TEXT;
    v_user_cen BIGINT;
    v_user_nor BIGINT;
    v_seq_cen BIGINT := 0;
    v_seq_nor BIGINT := 0;
    v_day INT;
    v_n INT;
    v_sales_day INT;
    v_store_id BIGINT;
    v_user_id BIGINT;
    v_prefix TEXT;
    v_seq BIGINT;
    v_sale_id BIGINT;
    v_sale_time TIMESTAMPTZ;
    v_person_id BIGINT;
    v_person_ids BIGINT[];
    v_method TEXT;
    v_methods TEXT[] := ARRAY['efectivo', 'transferencia', 'tarjeta', 'mixto'];
    v_item_count INT;
    v_item INT;
    v_attempt INT;
    v_product RECORD;
    v_qty_available INT;
    v_subtotal NUMERIC(12,2);
    v_discount NUMERIC(12,2);
    v_total NUMERIC(12,2);
    v_price NUMERIC(12,2);
    v_item_ids BIGINT[];
    v_item_qtys INT[];
    v_item_prices NUMERIC[];
    v_item_names TEXT[];
    v_updated INT;
    v_device RECORD;
    v_device_pos INT;
    v_device_days INT[] := ARRAY[27, 23, 19, 14, 9, 5];
    v_device_imeis TEXT[] := ARRAY[
        '353918100000021', -- iPhone 14
        '353918120000019', -- iPhone 11
        '353918100000047', -- Galaxy S23
        '351234560000028', -- Watch SE 2
        '353918140000023', -- iPad 10
        '351234560000010'  -- Tab S6 Lite
    ];
    v_breakdown JSONB;
BEGIN
    SELECT id, code INTO v_cen_id, v_cen_prefix FROM stores WHERE code = 'CEN';
    SELECT id, code INTO v_nor_id, v_nor_prefix FROM stores WHERE code = 'NOR';
    SELECT id INTO v_user_cen FROM users WHERE email = 'vendedor1@monster.test';
    SELECT id INTO v_user_nor FROM users WHERE email = 'vendedor2@monster.test';
    SELECT array_agg(id ORDER BY id) INTO v_person_ids FROM people;

    FOR v_day IN REVERSE 29..0 LOOP
        IF v_day IN (0, 1) THEN
            v_sales_day := 3;
        ELSIF v_day % 4 = 0 THEN
            v_sales_day := 2;
        ELSE
            v_sales_day := 1;
        END IF;

        -- Venta de dispositivo serializado programada para este día
        v_device_pos := array_position(v_device_days, v_day);
        IF v_device_pos IS NOT NULL THEN
            SELECT d.id, d.store_id, d.sale_price, d.brand, d.model, d.imei
            INTO v_device
            FROM devices d
            WHERE d.imei = v_device_imeis[v_device_pos];

            IF v_device.store_id = v_cen_id THEN
                v_seq_cen := v_seq_cen + 1;
                v_seq := v_seq_cen;
                v_prefix := v_cen_prefix;
                v_user_id := v_user_cen;
            ELSE
                v_seq_nor := v_seq_nor + 1;
                v_seq := v_seq_nor;
                v_prefix := v_nor_prefix;
                v_user_id := v_user_nor;
            END IF;

            v_sale_time := (date_trunc('day', NOW() AT TIME ZONE 'America/Bogota') AT TIME ZONE 'America/Bogota')
                           - (v_day || ' days')::interval + INTERVAL '15 hours';
            v_method := v_methods[((v_day + v_device_pos) % 4) + 1];
            v_person_id := v_person_ids[((v_day + v_device_pos) % array_length(v_person_ids, 1)) + 1];
            v_total := v_device.sale_price;

            IF v_method = 'mixto' THEN
                v_breakdown := jsonb_build_object(
                    'efectivo', (v_total * 0.4)::numeric(12,2),
                    'transferencia', v_total - (v_total * 0.4)::numeric(12,2)
                );
            ELSE
                v_breakdown := '{}'::jsonb;
            END IF;

            INSERT INTO sales (
                store_id, user_id, person_id, receipt_number, sequence_number,
                subtotal, discount, total, payment_method, payment_breakdown,
                status, notes, created_at, updated_at
            ) VALUES (
                v_device.store_id, v_user_id, v_person_id,
                v_prefix || '-' || lpad(v_seq::text, 6, '0'), v_seq,
                v_total, 0, v_total, v_method, v_breakdown,
                'completada', 'Venta de dispositivo serializado', v_sale_time, v_sale_time
            ) RETURNING id INTO v_sale_id;

            INSERT INTO sale_items (sale_id, device_id, description, quantity, unit_price, discount, line_total)
            VALUES (
                v_sale_id, v_device.id,
                v_device.brand || ' ' || v_device.model || ' IMEI ' || v_device.imei,
                1, v_total, 0, v_total
            );

            UPDATE devices SET status = 'vendido', updated_at = v_sale_time WHERE id = v_device.id;
        END IF;

        -- Ventas de productos por cantidad
        FOR v_n IN 1..v_sales_day LOOP
            IF (v_day + v_n) % 2 = 0 THEN
                v_store_id := v_cen_id;
                v_user_id := v_user_cen;
                v_prefix := v_cen_prefix;
            ELSE
                v_store_id := v_nor_id;
                v_user_id := v_user_nor;
                v_prefix := v_nor_prefix;
            END IF;

            v_method := v_methods[((v_day + v_n - 1) % 4) + 1];
            v_item_count := 1 + ((v_day + v_n) % 2);
            v_subtotal := 0;
            v_item_ids := ARRAY[]::BIGINT[];
            v_item_qtys := ARRAY[]::INT[];
            v_item_prices := ARRAY[]::NUMERIC[];
            v_item_names := ARRAY[]::TEXT[];

            FOR v_item IN 1..v_item_count LOOP
                FOR v_attempt IN 0..16 LOOP
                    SELECT p.id, p.name, p.suggested_price
                    INTO v_product
                    FROM catalog_products p
                    ORDER BY p.id
                    OFFSET ((v_day * 3 + v_n + v_item + v_attempt) % 17)
                    LIMIT 1;

                    SELECT sl.quantity INTO v_qty_available
                    FROM stock_levels sl
                    WHERE sl.store_id = v_store_id AND sl.catalog_product_id = v_product.id;

                    EXIT WHEN COALESCE(v_qty_available, 0) > 0;
                END LOOP;

                v_item_ids := array_append(v_item_ids, v_product.id);
                v_item_qtys := array_append(v_item_qtys, 1);
                v_price := v_product.suggested_price;
                v_item_prices := array_append(v_item_prices, v_price);
                v_item_names := array_append(v_item_names, v_product.name);
                v_subtotal := v_subtotal + v_price;
            END LOOP;

            IF v_n = 2 AND v_subtotal > 100000 THEN
                v_discount := 10000;
            ELSE
                v_discount := 0;
            END IF;
            v_total := v_subtotal - v_discount;

            IF v_day = 0 THEN
                v_sale_time := NOW();
            ELSE
                v_sale_time := (date_trunc('day', NOW() AT TIME ZONE 'America/Bogota') AT TIME ZONE 'America/Bogota')
                               - (v_day || ' days')::interval + ((9 + v_n * 2) || ' hours')::interval;
            END IF;

            IF (v_day + v_n) % 2 = 0 THEN
                v_person_id := v_person_ids[((v_day + v_n) % array_length(v_person_ids, 1)) + 1];
            ELSE
                v_person_id := NULL;
            END IF;

            IF v_method = 'mixto' THEN
                v_breakdown := jsonb_build_object(
                    'efectivo', (v_total * 0.4)::numeric(12,2),
                    'transferencia', v_total - (v_total * 0.4)::numeric(12,2)
                );
            ELSE
                v_breakdown := '{}'::jsonb;
            END IF;

            IF v_store_id = v_cen_id THEN
                v_seq_cen := v_seq_cen + 1;
                v_seq := v_seq_cen;
            ELSE
                v_seq_nor := v_seq_nor + 1;
                v_seq := v_seq_nor;
            END IF;

            INSERT INTO sales (
                store_id, user_id, person_id, receipt_number, sequence_number,
                subtotal, discount, total, payment_method, payment_breakdown,
                status, notes, created_at, updated_at
            ) VALUES (
                v_store_id, v_user_id, v_person_id,
                v_prefix || '-' || lpad(v_seq::text, 6, '0'), v_seq,
                v_subtotal, v_discount, v_total, v_method, v_breakdown,
                'completada', NULL, v_sale_time, v_sale_time
            ) RETURNING id INTO v_sale_id;

            FOR v_item IN 1..array_length(v_item_ids, 1) LOOP
                INSERT INTO sale_items (sale_id, catalog_product_id, description, quantity, unit_price, discount, line_total)
                VALUES (v_sale_id, v_item_ids[v_item], v_item_names[v_item], 1, v_item_prices[v_item], 0, v_item_prices[v_item]);

                UPDATE stock_levels
                SET quantity = quantity - 1, updated_at = v_sale_time
                WHERE store_id = v_store_id AND catalog_product_id = v_item_ids[v_item] AND quantity >= 1;

                GET DIAGNOSTICS v_updated = ROW_COUNT;
                IF v_updated = 0 THEN
                    RAISE EXCEPTION 'Stock insuficiente para el producto % en la tienda %', v_item_ids[v_item], v_store_id;
                END IF;

                INSERT INTO stock_movements (
                    store_id, catalog_product_id, movement_type, quantity, reason,
                    reference_type, reference_id, user_id, created_at
                ) VALUES (
                    v_store_id, v_item_ids[v_item], 'salida', 1, 'Venta de producto',
                    'sale', v_sale_id, v_user_id, v_sale_time
                );
            END LOOP;
        END LOOP;
    END LOOP;

    UPDATE invoice_sequences SET next_number = v_seq_cen + 1 WHERE store_id = v_cen_id;
    UPDATE invoice_sequences SET next_number = v_seq_nor + 1 WHERE store_id = v_nor_id;
END;
$$;

-- Eventos de venta de dispositivos
INSERT INTO device_events (device_id, store_id, user_id, person_id, event_type, description, sale_id, created_at)
SELECT si.device_id, s.store_id, s.user_id, s.person_id, 'venta',
       'Venta del equipo. Comprobante ' || s.receipt_number || '. Total: $' || s.total::text ||
       '. Comprador: ' || pe.first_name || ' ' || pe.last_name || ' (CC ' || pe.document_number || ').',
       s.id, s.created_at
FROM sale_items si
JOIN sales s ON s.id = si.sale_id
JOIN people pe ON pe.id = s.person_id
WHERE si.device_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Caja: apertura de ayer y de hoy, egreso y cierre de ayer (Monster Centro)
-- ---------------------------------------------------------------------------
DO $$
DECLARE
    v_store_id BIGINT;
    v_admin BIGINT;
    v_yesterday DATE;
    v_today DATE;
    v_sales_total NUMERIC(12,2);
    v_sales_cash NUMERIC(12,2);
    v_sales_transfer NUMERIC(12,2);
    v_sales_card NUMERIC(12,2);
    v_sales_mixed NUMERIC(12,2);
    v_expenses NUMERIC(12,2) := 20000;
    v_opening NUMERIC(12,2) := 200000;
    v_expected NUMERIC(12,2);
    v_counted NUMERIC(12,2);
BEGIN
    SELECT id INTO v_store_id FROM stores WHERE code = 'CEN';
    SELECT id INTO v_admin FROM users WHERE email = 'admin1@monster.test';
    v_today := (NOW() AT TIME ZONE 'America/Bogota')::date;
    v_yesterday := v_today - 1;

    SELECT
        COALESCE(SUM(total), 0),
        COALESCE(SUM(total) FILTER (WHERE payment_method = 'efectivo'), 0)
            + COALESCE(SUM((payment_breakdown->>'efectivo')::numeric) FILTER (WHERE payment_method = 'mixto'), 0),
        COALESCE(SUM(total) FILTER (WHERE payment_method = 'transferencia'), 0)
            + COALESCE(SUM((payment_breakdown->>'transferencia')::numeric) FILTER (WHERE payment_method = 'mixto'), 0),
        COALESCE(SUM(total) FILTER (WHERE payment_method = 'tarjeta'), 0),
        COALESCE(SUM(total) FILTER (WHERE payment_method = 'mixto'), 0)
    INTO v_sales_total, v_sales_cash, v_sales_transfer, v_sales_card, v_sales_mixed
    FROM sales
    WHERE store_id = v_store_id
      AND status = 'completada'
      AND (created_at AT TIME ZONE 'America/Bogota')::date = v_yesterday;

    INSERT INTO cash_openings (store_id, user_id, business_date, opening_amount, notes, opened_at)
    VALUES (
        v_store_id, v_admin, v_yesterday, v_opening, 'Apertura de caja de prueba',
        (v_yesterday::timestamp + TIME '08:00') AT TIME ZONE 'America/Bogota'
    );

    -- Aperturas de hoy para probar el cierre de caja
    INSERT INTO cash_openings (store_id, user_id, business_date, opening_amount, notes, opened_at)
    VALUES
        (v_store_id, v_admin, v_today, 200000, 'Apertura de caja de hoy', NOW()),
        ((SELECT id FROM stores WHERE code = 'NOR'),
         (SELECT id FROM users WHERE email = 'admin2@monster.test'),
         v_today, 150000, 'Apertura de caja de hoy', NOW());

    INSERT INTO cash_movements (store_id, user_id, business_date, movement_type, concept, amount, payment_method, created_at)
    VALUES (
        v_store_id, v_admin, v_yesterday, 'egreso', 'Compra de bolsas y empaques', v_expenses, 'efectivo',
        (v_yesterday::timestamp + TIME '11:00') AT TIME ZONE 'America/Bogota'
    );

    -- Movimientos de caja generados por las ventas en efectivo de las cajas abiertas.
    INSERT INTO cash_movements (
        store_id, user_id, business_date, movement_type, concept, amount,
        payment_method, reference_type, reference_id, created_at
    )
    SELECT
        s.store_id,
        s.user_id,
        o.business_date,
        'ingreso',
        'Venta ' || s.receipt_number,
        CASE
            WHEN s.payment_method = 'efectivo' THEN s.total
            WHEN s.payment_method = 'mixto'
                THEN COALESCE((s.payment_breakdown->>'efectivo')::numeric, 0)
            ELSE 0
        END,
        'efectivo',
        'sale',
        s.id,
        s.created_at
    FROM sales s
    JOIN cash_openings o
      ON o.store_id = s.store_id
     AND o.business_date = (s.created_at AT TIME ZONE 'America/Bogota')::date
    WHERE s.status = 'completada'
      AND (
            s.payment_method = 'efectivo'
         OR (s.payment_method = 'mixto'
             AND COALESCE((s.payment_breakdown->>'efectivo')::numeric, 0) > 0)
      );

    v_expected := v_opening + v_sales_cash - v_expenses;
    v_counted := v_expected - 5000;

    INSERT INTO cash_closings (
        store_id, user_id, business_date, opening_amount, sales_cash, sales_transfer,
        sales_card, sales_mixed, sales_total, other_income, expenses, expected_cash,
        counted_cash, notes, status, closed_at, created_at, updated_at
    ) VALUES (
        v_store_id, v_admin, v_yesterday, v_opening, v_sales_cash, v_sales_transfer,
        v_sales_card, v_sales_mixed, v_sales_total, 0, v_expenses, v_expected,
        v_counted, 'Cierre de caja de prueba. Faltante de $5.000.', 'cerrada',
        (v_yesterday::timestamp + TIME '20:00') AT TIME ZONE 'America/Bogota',
        (v_yesterday::timestamp + TIME '20:00') AT TIME ZONE 'America/Bogota',
        (v_yesterday::timestamp + TIME '20:00') AT TIME ZONE 'America/Bogota'
    );
END;
$$;

-- ---------------------------------------------------------------------------
-- Configuración inicial
-- ---------------------------------------------------------------------------
INSERT INTO settings (store_id, key, value, description)
VALUES
    (NULL, 'warranty_text', 'Garantía de 1 año por defectos de fábrica. No cubre daños por líquidos, golpes o manipulación. Presente este comprobante.', 'Texto de garantía impreso en el ticket'),
    (NULL, 'warranty_days', '365', 'Días de cobertura para reclamos de garantía'),
    (NULL, 'ticket_width_mm', '80', 'Ancho del ticket térmico (80 o 58 mm)'),
    (NULL, 'label_size', '50x30', 'Tamaño de etiqueta en milímetros'),
    (NULL, 'loan_alert_days', '5', 'Días para alertar un préstamo sin devolver'),
    (NULL, 'currency', 'COP', 'Moneda del sistema'),
    (NULL, 'timezone', 'America/Bogota', 'Zona horaria de visualización');

COMMIT;

-- ---------------------------------------------------------------------------
-- Clientes por tienda: cada persona queda en la tienda de su primer movimiento
-- ---------------------------------------------------------------------------
UPDATE people p SET store_id = COALESCE(
    (SELECT u.store_id FROM (
        SELECT person_id, store_id, created_at FROM sales
        UNION ALL SELECT person_id, store_id, created_at FROM purchases
        UNION ALL SELECT person_id, origin_store_id, created_at FROM loans
    ) u WHERE u.person_id = p.id ORDER BY u.created_at, u.store_id LIMIT 1),
    (SELECT min(id) FROM stores)
)
WHERE NOT p.is_supplier;

-- Quien aparece también en otra tienda tiene allá su propia ficha.
INSERT INTO people (store_id, document_type, document_number, first_name, last_name, email, phone, address, notes)
SELECT DISTINCT u.store_id, p.document_type, p.document_number, p.first_name, p.last_name, p.email, p.phone, p.address, p.notes
FROM (SELECT person_id, store_id FROM sales UNION SELECT person_id, store_id FROM purchases
      UNION SELECT person_id, origin_store_id FROM loans) u
JOIN people p ON p.id = u.person_id AND p.store_id <> u.store_id;

UPDATE sales x SET person_id = n.id FROM people o, people n
WHERE o.id = x.person_id AND n.document_number = o.document_number AND n.store_id = x.store_id AND n.id <> o.id;
UPDATE purchases x SET person_id = n.id FROM people o, people n
WHERE o.id = x.person_id AND n.document_number = o.document_number AND n.store_id = x.store_id AND n.id <> o.id;
UPDATE loans x SET person_id = n.id FROM people o, people n
WHERE o.id = x.person_id AND n.document_number = o.document_number AND n.store_id = x.origin_store_id AND n.id <> o.id;
UPDATE device_events x SET person_id = n.id FROM people o, people n
WHERE o.id = x.person_id AND n.document_number = o.document_number AND n.store_id = x.store_id AND n.id <> o.id;
