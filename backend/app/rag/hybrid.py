"""Offline Hybrid RAG (ChromaDB dense + BM25 sparse + RRF) and local DeBERTa NLI pre-filter."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from rank_bm25 import BM25Okapi

from backend.app.config import get_settings, pick_torch_device

TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize_for_bm25(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


@dataclass(frozen=True)
class IndexedChunk:
    chunk_id: str
    case_id: str
    statement_id: str
    statement_title: str
    doc_type: str
    text: str
    char_start: int
    char_end: int
    page_number: int = 1


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: IndexedChunk
    rrf_score: float
    dense_rank: int | None
    bm25_rank: int | None


@dataclass(frozen=True)
class NLIScore:
    contradiction: float
    entailment: float
    neutral: float
    label: str


class LocalEmbedder:
    """Lazy-loaded offline SentenceTransformer embedder (BAAI/bge-small-en-v1.5)."""

    def __init__(self, model_path: str | None = None, device: str | None = None) -> None:
        settings = get_settings()
        self.model_path = model_path or settings.embed_model_path
        self.device = device
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            dev = self.device or pick_torch_device()
            self._model = SentenceTransformer(self.model_path, device=dev)
        return self._model

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [v.tolist() for v in vecs]


class LocalNLIPreFilter:
    """Lazy-loaded offline DeBERTa NLI cross-encoder for fast contradiction screening."""

    LABELS = ("contradiction", "entailment", "neutral")

    def __init__(self, model_path: str | None = None, device: str | None = None) -> None:
        settings = get_settings()
        self.model_path = model_path or settings.nli_model_path
        self.device = device
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from sentence_transformers import CrossEncoder

            dev = self.device or pick_torch_device()
            self._model = CrossEncoder(self.model_path, device=dev)
        return self._model

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[NLIScore]:
        if not pairs:
            return []
        model = self._load()
        probs = model.predict(pairs, apply_softmax=True, show_progress_bar=False)
        results: list[NLIScore] = []
        for row in probs:
            c, e, n = float(row[0]), float(row[1]), float(row[2])
            best_idx = int(row.argmax())
            results.append(
                NLIScore(
                    contradiction=round(c, 4),
                    entailment=round(e, 4),
                    neutral=round(n, 4),
                    label=self.LABELS[best_idx],
                )
            )
        return results


class HybridCaseIndex:
    """Per-case Hybrid RAG index combining ChromaDB dense search + BM25 lexical search via RRF."""

    def __init__(
        self,
        *,
        persist_dir: Path | None = None,
        ephemeral: bool = False,
        embed_fn: Callable[[list[str]], list[list[float]]] | None = None,
    ) -> None:
        chroma_cfg = ChromaSettings(anonymized_telemetry=False)
        if ephemeral:
            self._client = chromadb.EphemeralClient(settings=chroma_cfg)
        else:
            target = persist_dir or get_settings().chroma_path
            target.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(target), settings=chroma_cfg)

        self._embedder = LocalEmbedder() if embed_fn is None else None
        self._embed_fn = embed_fn or self._embedder.encode  # type: ignore[union-attr]
        # In-memory BM25 corpus per case (rebuilt lazily from Chroma metadata when needed)
        self._chunks_by_case: dict[str, dict[str, IndexedChunk]] = {}

    def _collection(self, case_id: str) -> Any:
        safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", f"case_{case_id}")[:60]
        return self._client.get_or_create_collection(
            name=safe_name,
            metadata={"hnsw:space": "cosine"},
        )

    def _ensure_case_loaded(self, case_id: str) -> dict[str, IndexedChunk]:
        if case_id in self._chunks_by_case:
            return self._chunks_by_case[case_id]
        col = self._collection(case_id)
        existing = col.get(include=["documents", "metadatas"])
        cache: dict[str, IndexedChunk] = {}
        for cid, doc, meta in zip(
            existing.get("ids", []),
            existing.get("documents", []) or [],
            existing.get("metadatas", []) or [],
            strict=False,
        ):
            if not meta:
                continue
            cache[cid] = IndexedChunk(
                chunk_id=cid,
                case_id=str(meta["case_id"]),
                statement_id=str(meta["statement_id"]),
                statement_title=str(meta.get("statement_title", "")),
                doc_type=str(meta.get("doc_type", "")),
                text=doc,
                char_start=int(meta["char_start"]),
                char_end=int(meta["char_end"]),
                page_number=int(meta.get("page_number", 1)),
            )
        self._chunks_by_case[case_id] = cache
        return cache

    def index_chunks(self, case_id: str, chunks: list[IndexedChunk]) -> int:
        if not chunks:
            return 0
        col = self._collection(case_id)
        embeddings = self._embed_fn([c.text for c in chunks])
        col.upsert(
            ids=[c.chunk_id for c in chunks],
            documents=[c.text for c in chunks],
            embeddings=embeddings,
            metadatas=[
                {
                    "case_id": c.case_id,
                    "statement_id": c.statement_id,
                    "statement_title": c.statement_title,
                    "doc_type": c.doc_type,
                    "char_start": c.char_start,
                    "char_end": c.char_end,
                    "page_number": c.page_number,
                }
                for c in chunks
            ],
        )
        cache = self._ensure_case_loaded(case_id)
        for c in chunks:
            cache[c.chunk_id] = c
        return len(chunks)

    def delete_case(self, case_id: str) -> None:
        safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", f"case_{case_id}")[:60]
        with contextlib.suppress(ValueError):
            self._client.delete_collection(safe_name)
        self._chunks_by_case.pop(case_id, None)

    def search(
        self,
        case_id: str,
        query: str,
        *,
        top_k: int = 5,
        exclude_statement_id: str | None = None,
        rrf_k: int = 60,
    ) -> list[RetrievedChunk]:
        """Hybrid dense + BM25 search fused with Reciprocal Rank Fusion (RRF)."""
        cache = self._ensure_case_loaded(case_id)
        pool = [
            c for c in cache.values()
            if exclude_statement_id is None or c.statement_id != exclude_statement_id
        ]
        if not pool:
            return []

        # 1. Dense ranking via ChromaDB
        col = self._collection(case_id)
        q_emb = self._embed_fn([query])[0]
        where_filter = (
            {"statement_id": {"$ne": exclude_statement_id}}
            if exclude_statement_id is not None
            else None
        )
        n_results = min(len(pool), max(top_k * 3, 10))
        dense_res = col.query(
            query_embeddings=[q_emb],
            n_results=n_results,
            where=where_filter,
        )
        dense_ids: list[str] = (dense_res.get("ids") or [[]])[0]
        dense_ranks = {cid: rank for rank, cid in enumerate(dense_ids, start=1)}

        # 2. Sparse ranking via BM25Okapi
        tokenized_corpus = [tokenize_for_bm25(c.text) for c in pool]
        bm25 = BM25Okapi(tokenized_corpus)
        q_tokens = tokenize_for_bm25(query)
        bm25_scores = bm25.get_scores(q_tokens) if q_tokens else [0.0] * len(pool)
        bm25_sorted = sorted(
            zip(pool, bm25_scores, strict=True),
            key=lambda x: x[1],
            reverse=True,
        )
        bm25_ranks: dict[str, int] = {}
        for rank, (chunk, score) in enumerate(bm25_sorted, start=1):
            if score > 0:
                bm25_ranks[chunk.chunk_id] = rank

        # 3. Reciprocal Rank Fusion
        fused: list[RetrievedChunk] = []
        for c in pool:
            dr = dense_ranks.get(c.chunk_id)
            br = bm25_ranks.get(c.chunk_id)
            if dr is None and br is None:
                continue
            score = (1.0 / (rrf_k + dr) if dr is not None else 0.0) + (
                1.0 / (rrf_k + br) if br is not None else 0.0
            )
            fused.append(
                RetrievedChunk(
                    chunk=c,
                    rrf_score=round(score, 6),
                    dense_rank=dr,
                    bm25_rank=br,
                )
            )
        fused.sort(key=lambda r: r.rrf_score, reverse=True)
        return fused[:top_k]
