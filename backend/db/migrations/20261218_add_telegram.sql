-- 2026-12-18: Notificaciones y comandos de Telegram para administradores.
-- Cada administrador vincula su chat privado desde Configuración con un
-- código de un solo uso. Los avisos de ventas, garantías y compras de usados
-- llegan a los chats vinculados; /cuadre y /reporte responden según su rol.

CREATE TABLE IF NOT EXISTS telegram_links (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chat_id           BIGINT,
    telegram_username VARCHAR(64),
    link_code         VARCHAR(40),
    code_expires_at   TIMESTAMPTZ,
    linked_at         TIMESTAMPTZ,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS telegram_links_user_unique ON telegram_links (user_id);
CREATE UNIQUE INDEX IF NOT EXISTS telegram_links_chat_unique ON telegram_links (chat_id) WHERE chat_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS telegram_links_code_unique ON telegram_links (link_code) WHERE link_code IS NOT NULL;

-- Telegram reintenta un update si no recibe respuesta; esto evita responder dos veces.
CREATE TABLE IF NOT EXISTS telegram_updates (
    update_id   BIGINT PRIMARY KEY,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
