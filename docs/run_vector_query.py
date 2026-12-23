"""Run the lecture's two Neon queries with a live OpenAI question embedding."""

import argparse
from pathlib import Path

from dotenv import load_dotenv
from openai import RateLimitError

from rag import DIMENSIONS, embed
from store import connect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", help="Question to embed and search")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", encoding="utf-8-sig", interpolate=False)

    try:
        vector = embed([args.question])[0]
    except RateLimitError as exc:
        if exc.code in {"credit_balance_exhausted", "insufficient_quota"}:
            parser.exit(1, "OpenAI credits exhausted. No question embedding or vector search was performed.\n")
        raise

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
