"""
混合检索器 — 结合向量语义检索 + BM25 关键词检索
支持 Reciprocal Rank Fusion (RRF) 融合排序
"""

import logging
from dataclasses import dataclass

from core.rag_engine import RetrievedChunk

logger = logging.getLogger(__name__)


class HybridRetriever:
    """
    混合检索器：向量检索 + BM25 关键词检索
    使用 RRF (Reciprocal Rank Fusion) 融合两路结果
    """

    def __init__(self, vector_store, top_k: int = 10):
        self.vector_store = vector_store
        self.top_k = top_k
        self._bm25_index = None

    async def retrieve(self, query: str) -> list[RetrievedChunk]:
        """
        执行混合检索
        
        1. 向量检索 — 语义相似度
        2. BM25 检索 — 关键词匹配
        3. RRF 融合排序
        """
        import asyncio

        # 并行执行两路检索
        vector_task = asyncio.create_task(self._vector_search(query))
        bm25_task = asyncio.create_task(self._bm25_search(query))

        vector_results, bm25_results = await asyncio.gather(vector_task, bm25_task)

        # RRF 融合
        fused = self._rrf_fusion(vector_results, bm25_results, k=60)
        return fused[: self.top_k]

    async def _vector_search(self, query: str) -> list[RetrievedChunk]:
        """向量语义检索"""
        results = await self.vector_store.search(query, top_k=self.top_k * 2)
        return [
            RetrievedChunk(
                content=r["content"],
                source=r["metadata"].get("source", ""),
                title=r["metadata"].get("title", ""),
                section=r["metadata"].get("section", ""),
                score=r["score"],
                rerank_score=0.0,
            )
            for r in results
        ]

    async def _bm25_search(self, query: str) -> list[RetrievedChunk]:
        """BM25 关键词检索"""
        if self._bm25_index is None:
            await self._build_bm25_index()

        import numpy as np

        # BM25 scoring
        tokenized_query = query.lower().split()
        scores = self._bm25_index.get_scores(tokenized_query)

        # 获取 top-k
        top_indices = np.argsort(scores)[::-1][: self.top_k * 2]
        results = []
        for idx in top_indices:
            if scores[idx] > 0:
                doc = self._bm25_docs[idx]
                results.append(
                    RetrievedChunk(
                        content=doc["content"],
                        source=doc["metadata"].get("source", ""),
                        title=doc["metadata"].get("title", ""),
                        section=doc["metadata"].get("section", ""),
                        score=float(scores[idx]),
                        rerank_score=0.0,
                    )
                )
        return results

    async def _build_bm25_index(self):
        """构建 BM25 索引"""
        from rank_bm25 import BM25Okapi

        all_docs = await self.vector_store.get_all_documents()
        self._bm25_docs = all_docs
        tokenized = [doc["content"].lower().split() for doc in all_docs]
        self._bm25_index = BM25Okapi(tokenized)
        logger.info(f"BM25 index built with {len(all_docs)} documents")

    def _rrf_fusion(
        self,
        list_a: list[RetrievedChunk],
        list_b: list[RetrievedChunk],
        k: int = 60,
    ) -> list[RetrievedChunk]:
        """
        Reciprocal Rank Fusion
        RRF(d) = Σ 1/(k + rank_i(d))
        """
        scores: dict[str, float] = {}
        chunk_map: dict[str, RetrievedChunk] = {}

        for rank, chunk in enumerate(list_a):
            key = f"{chunk.source}:{chunk.section}:{chunk.content[:100]}"
            scores[key] = scores.get(key, 0) + 1.0 / (k + rank + 1)
            chunk_map[key] = chunk

        for rank, chunk in enumerate(list_b):
            key = f"{chunk.source}:{chunk.section}:{chunk.content[:100]}"
            scores[key] = scores.get(key, 0) + 1.0 / (k + rank + 1)
            if key not in chunk_map:
                chunk_map[key] = chunk

        # 按融合分数排序
        sorted_keys = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
        results = []
        for key in sorted_keys:
            chunk = chunk_map[key]
            chunk.score = scores[key]
            results.append(chunk)

        return results
