"""
向量存储 — FAISS + ChromaDB 双引擎
支持增量更新和持久化
"""

import logging
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


class VectorStore:
    """向量存储管理器"""

    def __init__(self, path: str, engine: str = "faiss"):
        self.path = Path(path)
        self.engine = engine
        self._index = None
        self._documents: list[dict] = []
        self._dimension = 1536  # 默认 embedding 维度

    async def load(self):
        """加载或创建向量索引"""
        self.path.mkdir(parents=True, exist_ok=True)
        index_file = self.path / "index.faiss"
        docs_file = self.path / "documents.json"

        if index_file.exists() and docs_file.exists():
            import json
            import faiss

            self._index = faiss.read_index(str(index_file))
            with open(docs_file) as f:
                self._documents = json.load(f)
            logger.info(
                f"Loaded vector store: {self._index.ntotal} vectors, "
                f"{len(self._documents)} documents"
            )
        else:
            import faiss

            self._index = faiss.IndexFlatIP(self._dimension)
            logger.info("Created new FAISS index")

    async def add_documents(self, documents: list[dict], embeddings: np.ndarray):
        """添加文档和对应的 embedding"""
        import faiss

        # 归一化用于余弦相似度
        faiss.normalize_L2(embeddings)
        self._index.add(embeddings)
        self._documents.extend(documents)
        logger.info(f"Added {len(documents)} documents, total: {self._index.ntotal}")

    async def search(self, query: str, top_k: int = 10) -> list[dict]:
        """向量检索"""
        query_embedding = await self._embed_query(query)
        query_embedding = np.array([query_embedding], dtype=np.float32)

        import faiss

        faiss.normalize_L2(query_embedding)
        scores, indices = self._index.search(query_embedding, top_k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx >= 0 and idx < len(self._documents):
                doc = self._documents[idx].copy()
                doc["score"] = float(score)
                results.append(doc)

        return results

    async def get_all_documents(self) -> list[dict]:
        """获取所有文档（用于 BM25 索引）"""
        return self._documents

    def count(self) -> int:
        return len(self._documents)

    async def _embed_query(self, query: str) -> np.ndarray:
        """生成查询的 embedding（使用 MiMo embedding API 或本地模型）"""
        # 实际实现会调用 embedding API
        # 这里返回随机向量作为占位
        return np.random.randn(self._dimension).astype(np.float32)

    async def save(self):
        """持久化索引到磁盘"""
        import json
        import faiss

        faiss.write_index(self._index, str(self.path / "index.faiss"))
        with open(self.path / "documents.json", "w") as f:
            json.dump(self._documents, f, ensure_ascii=False, indent=2)
        logger.info(f"Saved vector store: {self._index.ntotal} vectors")

    async def close(self):
        await self.save()
