-- 2026-12-30: Un administrador puede manejar varias tiendas.
-- users.store_id sigue siendo la tienda principal. Esta tabla guarda solo las
-- tiendas adicionales, por eso los usuarios actuales no cambian.

CREATE TABLE IF NOT EXISTS user_stores (
    user_id     BIGINT      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    store_id    BIGINT      NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, store_id)
);

CREATE INDEX IF NOT EXISTS user_stores_store_idx ON user_stores (store_id);
