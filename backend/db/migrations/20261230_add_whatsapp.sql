-- 2026-12-30: Consultas por WhatsApp para administradores.
-- Cada administrador vincula su WhatsApp desde Configuración con un código de
-- un solo uso. Meta identifica a la persona con wa_user_id y puede ocultar el
-- teléfono, por eso se guardan ambos.

CREATE TABLE IF NOT EXISTS whatsapp_links (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    wa_user_id      VARCHAR(160),
    phone           VARCHAR(20),
    link_code       VARCHAR(40),
    code_expires_at TIMESTAMPTZ,
    linked_at       TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS whatsapp_links_user_unique ON whatsapp_links (user_id);
CREATE UNIQUE INDEX IF NOT EXISTS whatsapp_links_wa_user_unique ON whatsapp_links (wa_user_id) WHERE wa_user_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS whatsapp_links_code_unique ON whatsapp_links (link_code) WHERE link_code IS NOT NULL;

-- Meta reintenta un mensaje hasta por 7 días, esto evita responder dos veces.
CREATE TABLE IF NOT EXISTS whatsapp_messages (
    message_id  VARCHAR(255) PRIMARY KEY,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
