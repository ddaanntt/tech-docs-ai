"""
Embedding 生成器 — 支持本地模型和 API 调用
"""

import logging
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


class EmbeddingGenerator:
    """Embedding 向量生成器"""

    def __init__(self, model_name: str = "local", api_key: str = None):
        self.model_name = model_name
        self.api_key = api_key
        self._model = None

    async def load(self):
        """加载 embedding 模型"""
        if self.model_name == "local":
            await self._load_local_model()
        logger.info(f"Embedding model loaded: {self.model_name}")

    async def _load_local_model(self):
        """加载本地 embedding 模型"""
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Loaded local embedding model: all-MiniLM-L6-v2")
        except ImportError:
            logger.warning("sentence-transformers not installed, using random embeddings")
            self._model = None

    async def embed_texts(self, texts: list[str]) -> np.ndarray:
        """批量生成文本 embedding"""
        if self._model is not None:
            embeddings = self._model.encode(texts, show_progress_bar=False)
            return np.array(embeddings, dtype=np.float32)
        else:
            # Fallback: 随机向量（仅用于开发测试）
            logger.warning("Using random embeddings (model not loaded)")
            return np.random.randn(len(texts), 1536).astype(np.float32)

    async def embed_query(self, query: str) -> np.ndarray:
        """生成单条查询的 embedding"""
        if self._model is not None:
            embedding = self._model.encode([query], show_progress_bar=False)
            return np.array(embedding[0], dtype=np.float32)
        else:
            return np.random.randn(1536).astype(np.float32)
