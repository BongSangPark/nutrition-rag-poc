import os
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from rag import Chunk, fuse
from retrieval_models import embed, rerank

SEARCH_LIMIT = 30
# Keep common question particles from swamping matches for ingredient names and units.
STOP_WORDS = {"얼마", "얼마나", "인가요", "알려줘", "알려주세요", "있나요", "인가", "대해", "대한", "어떻게", "어떤"}


def connect(variable):
    import psycopg

    return psycopg.connect(os.environ[variable], connect_timeout=10, prepare_threshold=None)


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def search_terms(question):
    terms = []
    for token in re.findall(r"[\w-]{2,}", normalize(question)):
        if token in STOP_WORDS:
            continue
        terms.append(token)
        stem = re.sub(r"(?<=[가-힣])(?:에는|에서|으로|은|는|이|가|을|를|와|과|의|에|도)$", "", token)
        if len(stem) >= 2:
            terms.append(stem)
    for alias, term in (("열량", "에너지"), ("칼로리", "에너지"), ("섬유질", "식이섬유")):
        if alias in question:
            terms.append(term)
    return list(dict.fromkeys(terms))[:12]


def source_catalog():
    with connect("DATABASE_URL") as conn:
        return conn.execute(
            """SELECT s.title, s.publisher, s.source_url, s.license, count(c.id)
               FROM rag_sources s JOIN rag_chunks c USING (filename)
               GROUP BY s.filename ORDER BY count(c.id) DESC"""
        ).fetchall()


SELECT_CHUNK = "c.id, c.body, s.title, s.source_url, c.locator, s.publisher"


def keyword_search(conn, question):
    query = normalize(question)
    terms = search_terms(question) or [query]
    # Match exact cell contents cheaply. Trigram scoring on all numeric cells in the
    # workbook is expensive and gives common units a misleadingly high rank.
    rows = conn.execute(
        f"""
        WITH terms AS (SELECT unnest(%s::text[]) AS term),
        ranked AS (
            SELECT c.id, sum(
                CASE WHEN strpos(c.food_name, t.term) > 0 THEN 6
                     WHEN c.food_name <> '' AND c.food_name %%> t.term THEN 3
                     ELSE 1 END
            ) AS strength
            FROM rag_chunks c CROSS JOIN terms t
            WHERE strpos(c.search_text, t.term) > 0
               OR (c.food_name <> '' AND c.food_name %%> t.term)
               OR (c.food_name = '' AND c.search_text %%> t.term)
            GROUP BY c.id
        )
        SELECT {SELECT_CHUNK}
        FROM rag_chunks c JOIN rag_sources s USING (filename)
        LEFT JOIN ranked r ON r.id = c.id
        WHERE r.id IS NOT NULL OR (c.food_name <> '' AND length(c.food_name) >= 2
                                     AND strpos(%s, c.food_name) > 0)
        ORDER BY (c.food_code <> '' AND c.food_code IN (SELECT term FROM terms)) DESC,
                 (c.food_name <> '' AND length(c.food_name) >= 2 AND strpos(%s, c.food_name) > 0) DESC,
                 r.strength DESC NULLS LAST, c.id
        LIMIT %s
        """,
        (terms, query, query, SEARCH_LIMIT),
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


def retrieve(question, threshold):
    if not question.strip():
        return []
    with connect("DATABASE_URL") as conn:
        # Read both rankings from the same corpus version even during a concurrent import.
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        conn.execute("SET LOCAL statement_timeout = '15s'")
        if not conn.execute("SELECT EXISTS (SELECT 1 FROM rag_chunks)").fetchone()[0]:
            return []
        with ThreadPoolExecutor(max_workers=1) as executor:
            embedding = executor.submit(embed, [question], query=True)
            keyword = keyword_search(conn, question)
            semantic = semantic_search(conn, embedding.result()[0])
    return rerank(question, fuse(keyword, semantic), threshold)
