"""Query PostgreSQL with the same local E5 embedding as the app (python -m docs.run_vector_query)."""

import argparse

from retrieval_models import DIMENSIONS, embed
from settings import load_settings
from store import connect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", help="Question to embed and search")
    args = parser.parse_args()
    load_settings()
    vector = embed([args.question], query=True)[0]

    print(f"질문: {args.question} · 벡터 차원: {DIMENSIONS}")
    with connect("DATABASE_URL") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        candidates = db.execute(
            """SELECT id, food_name, 1 - (embedding <=> %s::vector) AS cosine_similarity
               FROM public.rag_chunks
               ORDER BY embedding <=> %s::vector, id
               LIMIT 3""",
            (vector, vector),
        ).fetchall()
        for chunk_id, food_name, similarity in candidates:
            print(f"{similarity:.4f}  {chunk_id}  {food_name}")
        if not candidates:
            print("저장된 청크가 없습니다.")
            return
        selected_id = candidates[0][0]
        chunk_id, body = db.execute(
            "SELECT id, body FROM public.rag_chunks WHERE id = %s", (selected_id,)
        ).fetchone()
        print(f"선택한 청크 ID: {chunk_id}\n{body}")


if __name__ == "__main__":
    main()
