import os
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from rag import Chunk, embed, fuse, rerank

SEARCH_LIMIT = 30
# Keep common question particles from swamping matches for ingredient names and units.
STOP_WORDS = {"얼마", "얼마나", "인가요", "알려줘", "알려주세요", "있나요", "인가", "대해", "대한", "어떻게", "어떤"}


def connect(variable):
    import psycopg

    return psycopg.connect(os.environ[variable], connect_timeout=10, prepare_threshold=None)


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def search_terms(question):
    return list(dict.fromkeys(
        token for token in re.findall(r"[\w-]{2,}", normalize(question))
        if token not in STOP_WORDS
    ))[:12]


SELECT_CHUNK = "c.id, c.body, s.title, s.source_url, c.locator, s.publisher"


def keyword_search(conn, question):
    query = normalize(question)
    terms = search_terms(question) or [query]
    rows = conn.execute(
        f"""
        WITH terms AS (SELECT unnest(%s::text[]) AS term),
        candidates AS (
            SELECT c.id, sum(word_similarity(t.term, c.search_text)
                             + word_similarity(t.term, c.food_name)) AS strength
            FROM terms t
            JOIN rag_chunks c ON c.search_text %%> t.term
            GROUP BY c.id
        ),
        exact AS (
            SELECT c.id, CASE WHEN c.food_code <> ''
                AND strpos(' ' || regexp_replace(%s, '[^[:alnum:]-]+', ' ', 'g') || ' ',
                           ' ' || c.food_code || ' ') > 0 THEN 3
                WHEN strpos(%s, c.food_name) > 0 THEN 2 ELSE 1 END AS priority
            FROM rag_chunks c
            WHERE (c.food_code <> '' AND strpos(' ' || regexp_replace(%s, '[^[:alnum:]-]+', ' ', 'g') || ' ',
                                                ' ' || c.food_code || ' ') > 0)
               OR (c.food_name <> '' AND length(c.food_name) >= 2 AND strpos(%s, c.food_name) > 0)
               OR trim(split_part(c.food_name, ',', 1)) IN (SELECT term FROM terms)
        ),
        ranked AS (
            SELECT coalesce(k.id, e.id) AS id, coalesce(e.priority, 0) AS priority,
                   coalesce(k.strength, 0) AS strength
            FROM candidates k FULL OUTER JOIN exact e ON k.id = e.id
        )
        SELECT {SELECT_CHUNK}
        FROM ranked r JOIN rag_chunks c ON c.id = r.id JOIN rag_sources s USING (filename)
        ORDER BY r.priority DESC, r.strength DESC, c.id
        LIMIT %s
        """,
        (terms, query, query, query, query, SEARCH_LIMIT),
    ).fetchall()
    return [Chunk(*row) for row in rows]


def semantic_search(conn, vector):
    rows = conn.execute(
        f"""
        SELECT {SELECT_CHUNK}
        FROM rag_chunks c JOIN rag_sources s USING (filename)
        ORDER BY c.embedding <=> %s::vector, c.id
        LIMIT %s
        """,
        (vector, SEARCH_LIMIT),
    ).fetchall()
    return [Chunk(*row) for row in rows]


def retrieve(question, threshold, *, keyword_only=False):
    with connect("DATABASE_URL") as conn:
        # Read both rankings from the same corpus version even during a concurrent import.
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        conn.execute("SET LOCAL statement_timeout = '15s'")
        if not conn.execute("SELECT EXISTS (SELECT 1 FROM rag_chunks)").fetchone()[0]:
            return []
        if keyword_only:
            keyword = keyword_search(conn, question)
            semantic = []
        else:
            with ThreadPoolExecutor(max_workers=1) as executor:
                embedding = executor.submit(embed, [question])
                keyword = keyword_search(conn, question)
                semantic = semantic_search(conn, embedding.result()[0])
    return rerank(question, fuse(keyword, semantic), threshold)
