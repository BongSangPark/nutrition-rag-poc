CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS rag_sources (
    filename text PRIMARY KEY,
    fingerprint text NOT NULL,
    title text NOT NULL,
    publisher text NOT NULL,
    source_url text NOT NULL,
    edition text NOT NULL,
    license text NOT NULL
);

CREATE TABLE IF NOT EXISTS rag_chunks (
    id text PRIMARY KEY,
    filename text NOT NULL REFERENCES rag_sources(filename) ON DELETE CASCADE,
    locator text NOT NULL,
    body text NOT NULL,
    search_text text NOT NULL,
    food_name text NOT NULL DEFAULT '',
    food_code text NOT NULL DEFAULT '',
    embedding_model text NOT NULL CHECK (embedding_model = 'intfloat/multilingual-e5-small'),
    embedding vector(384) NOT NULL
);

-- Upgrade only an empty copy of the original 1536-dimensional classroom schema.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'rag_chunks'::regclass
               AND attname = 'embedding' AND atttypmod = 1536) THEN
        LOCK TABLE rag_chunks IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT FROM rag_chunks) THEN
            RAISE EXCEPTION 'Existing embeddings detected. Use a fresh database for local E5.';
        END IF;
        ALTER TABLE rag_chunks DROP CONSTRAINT IF EXISTS rag_chunks_embedding_model_check;
        ALTER TABLE rag_chunks ALTER COLUMN embedding TYPE vector(384);
        ALTER TABLE rag_chunks ADD CONSTRAINT rag_chunks_embedding_model_check
            CHECK (embedding_model = 'intfloat/multilingual-e5-small');
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS rag_chunks_filename ON rag_chunks (filename);
CREATE INDEX IF NOT EXISTS rag_chunks_search ON rag_chunks USING gin (search_text gin_trgm_ops);

CREATE TABLE IF NOT EXISTS rag_ocr_pages (
    fingerprint text NOT NULL,
    page integer NOT NULL,
    text_body text NOT NULL,
    unreadable text[] NOT NULL,
    reviewed_text text,
    PRIMARY KEY (fingerprint, page)
);

CREATE TABLE IF NOT EXISTS app_users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username text NOT NULL UNIQUE,
    password_hash text NOT NULL
);

ALTER TABLE app_users ADD COLUMN IF NOT EXISTS access_level text NOT NULL DEFAULT 'member'
    CHECK (access_level IN ('member', 'read_only', 'disabled'));
ALTER TABLE app_users ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();

CREATE TABLE IF NOT EXISTS app_login_attempts (
    scope text PRIMARY KEY,
    window_started timestamptz NOT NULL,
    attempts integer NOT NULL
);

CREATE TABLE IF NOT EXISTS app_chats (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
    title text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS app_chats_owner ON app_chats (user_id, updated_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS app_chat_turns (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_id bigint NOT NULL REFERENCES app_chats(id) ON DELETE CASCADE,
    question text NOT NULL,
    answer jsonb NOT NULL,
    sources jsonb NOT NULL
);

CREATE INDEX IF NOT EXISTS app_chat_turns_chat ON app_chat_turns (chat_id, id);

-- The app sets nutrition.user_id only inside the current chat transaction.
-- With no identity the runtime role sees no chats. The migration owner is separate.
ALTER TABLE app_chats ENABLE ROW LEVEL SECURITY;
ALTER TABLE app_chat_turns ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS app_chats_read_own ON app_chats;
CREATE POLICY app_chats_read_own ON app_chats FOR SELECT USING (
    user_id = NULLIF(current_setting('nutrition.user_id', true), '')::bigint
    AND EXISTS (SELECT 1 FROM app_users u WHERE u.id = user_id AND u.access_level IN ('member', 'read_only'))
);

DROP POLICY IF EXISTS app_chats_create_own ON app_chats;
CREATE POLICY app_chats_create_own ON app_chats FOR INSERT WITH CHECK (
    user_id = NULLIF(current_setting('nutrition.user_id', true), '')::bigint
    AND EXISTS (SELECT 1 FROM app_users u WHERE u.id = user_id AND u.access_level = 'member')
);

DROP POLICY IF EXISTS app_chats_update_own ON app_chats;
CREATE POLICY app_chats_update_own ON app_chats FOR UPDATE USING (
    user_id = NULLIF(current_setting('nutrition.user_id', true), '')::bigint
    AND EXISTS (SELECT 1 FROM app_users u WHERE u.id = user_id AND u.access_level = 'member')
);

DROP POLICY IF EXISTS app_turns_read_own ON app_chat_turns;
CREATE POLICY app_turns_read_own ON app_chat_turns FOR SELECT USING (
    EXISTS (SELECT 1 FROM app_chats c WHERE c.id = chat_id)
);

DROP POLICY IF EXISTS app_turns_create_own ON app_chat_turns;
CREATE POLICY app_turns_create_own ON app_chat_turns FOR INSERT WITH CHECK (
    EXISTS (SELECT 1 FROM app_chats c JOIN app_users u ON u.id = c.user_id
            WHERE c.id = chat_id AND u.access_level = 'member')
);
