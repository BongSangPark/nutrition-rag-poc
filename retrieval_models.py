"""Local multilingual retrieval. No provider credentials or chat calls required."""
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path
from threading import RLock

EMBED_MODEL = "intfloat/multilingual-e5-small"
DIMENSIONS = 384
RERANK_MODEL = "BAAI/bge-reranker-v2-m3-int8"
_MODEL_LOCK = RLock()


def cache_dir():
    root = Path(os.getenv("LOCALAPPDATA", Path.home() / ".cache"))
    return Path(os.getenv("FASTEMBED_CACHE_PATH") or root / "nutrition-rag-poc" / "bge")


@lru_cache(maxsize=1)
def embedding_model():
    from fastembed import TextEmbedding
    from fastembed.common.model_description import ModelSource, PoolingType

    if not any(m["model"] == EMBED_MODEL for m in TextEmbedding.list_supported_models()):
        TextEmbedding.add_custom_model(
            model=EMBED_MODEL, pooling=PoolingType.MEAN, normalization=True,
            sources=ModelSource(hf=EMBED_MODEL), dim=DIMENSIONS, model_file="onnx/model.onnx",
        )
    return TextEmbedding(model_name=EMBED_MODEL, cache_dir=str(cache_dir()), threads=6)


@lru_cache(maxsize=1)
def encoder():
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(
        model_name=RERANK_MODEL, cache_dir=str(cache_dir()),
        specific_model_path=os.getenv("BGE_MODEL_PATH") or None,
        threads=6, enable_cpu_mem_arena=False,
    )


def vector_literal(values):
    if len(values) != DIMENSIONS or not all(math.isfinite(value) for value in values) or not any(values):
        raise ValueError(f"Invalid {DIMENSIONS}-dimensional embedding")
    return json.dumps([float(value) for value in values], separators=(",", ":"), allow_nan=False)


def embed(texts, *, query=False):
    if not texts or any(not text.strip() for text in texts):
        raise ValueError("Embedding inputs must contain text")
    prefix = "query: " if query else "passage: "
    with _MODEL_LOCK:
        result = [vector_literal(vec) for vec in embedding_model().embed(
            [prefix + text for text in texts], batch_size=16
        )]
    if len(result) != len(texts):
        raise ValueError("Embedding count mismatch")
    return result


def passage_text(title, section):
    # The full, unmodified cells remain in PostgreSQL for verification and display.
    # Encode the food identity and this group's column labels, not hundreds of bare numbers.
    if not section.name:
        return f"{title}\n{section.body}"
    _, _, cells = section.body.partition("\n")
    labels = []
    for cell in cells.split(" | "):
        label = cell.split(":", 1)[0].strip()
        if label.startswith(("DB", "10개정", "식품명", "출처", "식품군")):
            continue
        label = re.sub(r"\((?:g|mg|μg|µg|kcal)\)$", "", label)
        labels.append(label)
    return f"{section.name} {section.code} 영양성분 " + " ".join(labels)


def rank_text(question, chunk):
    # Keep the relevant cells within the cross-encoder's token budget.
    header, sep, cells = chunk.text.partition("\n")
    if not (sep and header.startswith("식품명:")):
        return f"{chunk.title}\n{chunk.text}"
    query = question.replace(" ", "").lower()
    for alias, name in (("열량", "에너지"), ("칼로리", "에너지"),
                        ("소금", "나트륨"), ("섬유질", "식이섬유")):
        if alias in query:
            query += name
    parts = [p for p in cells.split(" | ") if not p.startswith(("DB", "10개정", "식품명:", "출처:"))]
    def match(cell):
        name = cell.split("(", 1)[0].split(":", 1)[0].replace(" ", "").lower()
        return bool(name) and name in query
    parts.sort(key=match, reverse=True)
    return header + "\n" + " | ".join(parts[:10])


def matching_food_forms(question, ranked):
    """Disambiguate explicitly named foods after the BGE relevance cut."""
    query = re.sub(r"\s+", "", question.casefold())
    names = {}
    for chunk in ranked:
        if not chunk.text.startswith("식품명: "):
            continue
        header = chunk.text.split("\n", 1)[0].split(" | ")
        code = next((s.removeprefix("식품 코드: ") for s in header if s.startswith("식품 코드: ")), "")
        name = header[0].removeprefix("식품명: ")
        parts = [re.sub(r"\s+", "", p.casefold()).removesuffix("것") for p in name.split(",")]
        names[chunk.id] = (parts[0], parts[1:], code.casefold())
    codes = {code for _, _, code in names.values() if code and code in query}
    if codes:
        return [c for c in ranked if c.id in names and names[c.id][2] in codes]

    # Within a family prefer the most specific form the question asked for.
    forms = {}
    for base, modifiers, _ in names.values():
        if len(base) >= 2 and base in query and all(m in query for m in modifiers):
            forms[base] = max(len(modifiers), forms.get(base, -1))
    if not forms:
        return ranked
    selected = []
    for c in ranked:
        if c.id not in names:
            selected.append(c)
            continue
        base, modifiers, _ = names[c.id]
        if base not in forms:
            if base in query and not any(base in other for other in forms):
                selected.append(c)
        elif len(modifiers) == forms[base] and all(m in query for m in modifiers):
            selected.append(c)
    return selected


def rerank(question, candidates, threshold, score=None):
    if not candidates:
        return []
    if not 0 < threshold < 1:
        raise ValueError("BGE_MIN_SCORE must be between zero and one")
    passages = [rank_text(question, item) for item in candidates]
    if score is None:
        with _MODEL_LOCK:
            logits = list(encoder().rerank(question, passages, batch_size=4))
    else:
        logits = list(score(question, passages))
    if len(logits) != len(candidates) or not all(math.isfinite(x) for x in logits):
        raise ValueError("Invalid BGE scores")
    accepted = [pair for pair in zip(candidates, logits)
                if 1 / (1 + math.exp(-max(-60, min(60, pair[1])))) >= threshold]
    ranked = [chunk for chunk, _ in sorted(accepted, key=lambda pair: -pair[1])]
    return matching_food_forms(question, ranked)[:5]
