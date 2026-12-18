-- 2026-12-18: Vitrina pública por tienda.
-- El administrador genera un enlace secreto que muestra, sin iniciar sesión,
-- los equipos en stock de su tienda con fotos, precio y características.
-- Desactivar el enlace (revoked_at) lo deja de mostrar de inmediato.

CREATE TABLE IF NOT EXISTS vitrina_links (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store_id    BIGINT       NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    token       VARCHAR(64)  NOT NULL,
    label       VARCHAR(80),
    created_by  BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    revoked_at  TIMESTAMPTZ,
    last_viewed_at TIMESTAMPTZ,
    view_count  INTEGER      NOT NULL DEFAULT 0,
    CONSTRAINT vitrina_links_token_chk CHECK (char_length(token) >= 32)
);

CREATE UNIQUE INDEX IF NOT EXISTS vitrina_links_token_unique ON vitrina_links (token);
CREATE INDEX IF NOT EXISTS vitrina_links_store_idx ON vitrina_links (store_id) WHERE revoked_at IS NULL;
