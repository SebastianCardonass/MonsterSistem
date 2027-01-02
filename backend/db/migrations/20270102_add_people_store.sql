-- 2027-01-02: Clientes independientes por tienda.
-- Cada cliente queda en la tienda donde tiene movimientos. Si tiene en varias,
-- cada una recibe su propia ficha y sus documentos pasan a apuntar a ella.
-- Los proveedores (is_supplier) siguen compartidos, con store_id NULL; si
-- ademas compraron, la tienda recibe una ficha de cliente aparte.
-- No se borra ninguna persona. Se puede volver a ejecutar.

ALTER TABLE people ADD COLUMN IF NOT EXISTS store_id BIGINT REFERENCES stores(id) ON DELETE RESTRICT;

ALTER TABLE people DROP CONSTRAINT IF EXISTS people_document_unique;

CREATE UNIQUE INDEX IF NOT EXISTS people_store_document_unique
    ON people (store_id, document_number) WHERE store_id IS NOT NULL AND deleted_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS people_shared_document_unique
    ON people (document_number) WHERE store_id IS NULL AND deleted_at IS NULL;

-- Tiendas donde cada persona sin tienda tiene movimientos.
CREATE TEMP TABLE people_usage AS
SELECT u.person_id, u.store_id, min(u.used_at) AS first_used, NULL::bigint AS new_id
FROM (
    SELECT person_id, store_id, created_at AS used_at FROM sales
    UNION ALL SELECT person_id, store_id, created_at FROM layaways
    UNION ALL SELECT person_id, origin_store_id, created_at FROM loans
    UNION ALL SELECT person_id, store_id, created_at FROM warranty_claims
    UNION ALL SELECT x.person_id, x.store_id, x.created_at FROM purchases x
        JOIN people p ON p.id = x.person_id AND NOT p.is_supplier
    UNION ALL SELECT x.creditor_person_id, x.store_id, x.created_at FROM debts x
        JOIN people p ON p.id = x.creditor_person_id AND NOT p.is_supplier
    UNION ALL SELECT x.supplier_id, x.store_id, x.created_at FROM devices x
        JOIN people p ON p.id = x.supplier_id AND NOT p.is_supplier
) u
JOIN people p ON p.id = u.person_id AND p.store_id IS NULL
WHERE u.store_id IS NOT NULL
GROUP BY u.person_id, u.store_id;

-- Sin movimientos: la tienda de quien registro a la persona.
INSERT INTO people_usage (person_id, store_id, first_used)
SELECT DISTINCT ON (a.entity_id) a.entity_id, a.store_id, a.created_at
FROM audit_log a
JOIN people p ON p.id = a.entity_id AND p.store_id IS NULL AND NOT p.is_supplier
JOIN stores s ON s.id = a.store_id
WHERE a.action = 'create_person' AND a.entity_type = 'person'
  AND NOT EXISTS (SELECT 1 FROM people_usage u WHERE u.person_id = a.entity_id)
ORDER BY a.entity_id, a.created_at;

-- La ficha original se queda en la primera tienda que la uso.
UPDATE people p SET store_id = f.store_id
FROM (
    SELECT DISTINCT ON (person_id) person_id, store_id
    FROM people_usage ORDER BY person_id, first_used, store_id
) f
WHERE f.person_id = p.id AND NOT p.is_supplier
  AND NOT EXISTS (
      SELECT 1 FROM people o
      WHERE o.store_id = f.store_id AND o.document_number = p.document_number
        AND o.deleted_at IS NULL AND p.deleted_at IS NULL
  );

UPDATE people_usage u SET new_id = p.id
FROM people p WHERE p.id = u.person_id AND p.store_id = u.store_id;

-- Las demas tiendas reciben su propia ficha.
INSERT INTO people (store_id, document_type, document_number, first_name, last_name, email,
                    phone, address, notes, is_supplier, is_customer, created_at, deleted_at)
SELECT u.store_id, p.document_type, p.document_number, p.first_name, p.last_name, p.email,
       p.phone, p.address, CASE WHEN p.is_supplier THEN NULL ELSE p.notes END,
       FALSE, TRUE, p.created_at, p.deleted_at
FROM people_usage u JOIN people p ON p.id = u.person_id
WHERE u.new_id IS NULL
  AND NOT EXISTS (
      SELECT 1 FROM people o
      WHERE o.store_id = u.store_id AND o.document_number = p.document_number
  );

UPDATE people_usage u SET new_id = (
    SELECT o.id FROM people o
    WHERE o.store_id = u.store_id AND o.document_number = p.document_number
    ORDER BY o.deleted_at NULLS FIRST, o.id LIMIT 1
)
FROM people p WHERE p.id = u.person_id AND u.new_id IS NULL;

DELETE FROM people_usage WHERE new_id IS NULL OR new_id = person_id;

UPDATE sales x SET person_id = u.new_id FROM people_usage u
WHERE x.person_id = u.person_id AND x.store_id = u.store_id;
UPDATE layaways x SET person_id = u.new_id FROM people_usage u
WHERE x.person_id = u.person_id AND x.store_id = u.store_id;
UPDATE loans x SET person_id = u.new_id FROM people_usage u
WHERE x.person_id = u.person_id AND x.origin_store_id = u.store_id;
UPDATE warranty_claims x SET person_id = u.new_id FROM people_usage u
WHERE x.person_id = u.person_id AND x.store_id = u.store_id;
UPDATE purchases x SET person_id = u.new_id FROM people_usage u, people p
WHERE x.person_id = u.person_id AND x.store_id = u.store_id AND p.id = u.person_id AND NOT p.is_supplier;
UPDATE debts x SET creditor_person_id = u.new_id FROM people_usage u, people p
WHERE x.creditor_person_id = u.person_id AND x.store_id = u.store_id AND p.id = u.person_id AND NOT p.is_supplier;
UPDATE devices x SET supplier_id = u.new_id FROM people_usage u, people p
WHERE x.supplier_id = u.person_id AND x.store_id = u.store_id AND p.id = u.person_id AND NOT p.is_supplier;
UPDATE device_events x SET person_id = u.new_id FROM people_usage u, people p
WHERE x.person_id = u.person_id AND x.store_id = u.store_id AND p.id = u.person_id
  AND (NOT p.is_supplier OR x.event_type <> 'compra');

DROP TABLE people_usage;
