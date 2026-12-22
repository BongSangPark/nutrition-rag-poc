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
    embedding_model text NOT NULL CHECK (embedding_model = 'text-embedding-3-large'),
    embedding vector(1536) NOT NULL
);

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
