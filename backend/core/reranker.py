"""
重排序模型 — 对检索结果进行二次精排
支持 Cross-Encoder 或 MiMo rerank
"""

import logging

logger = logging.getLogger(__name__)


class Reranker:
    """检索结果重排序器"""

    def __init__(self, model_name: str = "cross-encoder"):
        self.model_name = model_name
        self._model = None

    async def load(self):
        """加载重排序模型"""
        logger.info(f"Reranker loaded: {self.model_name}")
        # 实际实现会加载 cross-encoder 模型
        # 或调用 MiMo rerank API
        self._model = True  # 占位

    async def rerank(self, query: str, chunks: list) -> list:
        """
        对检索结果重排序
        
        Args:
            query: 用户查询
            chunks: 检索到的文档片段
        
        Returns:
            重排序后的文档片段
        """
        if not self._model or not chunks:
            return chunks

        # 计算 query-document 相关性分数
        scored_chunks = []
        for chunk in chunks:
            score = self._compute_relevance(query, chunk.content)
            chunk.rerank_score = score
            scored_chunks.append(chunk)

        # 按重排序分数排序
        scored_chunks.sort(key=lambda x: x.rerank_score, reverse=True)
        return scored_chunks

    def _compute_relevance(self, query: str, document: str) -> float:
        """计算 query-document 相关性分数"""
        # 简化实现：基于关键词重叠的启发式分数
        query_tokens = set(query.lower().split())
        doc_tokens = set(document.lower().split())

        if not query_tokens:
            return 0.0

        overlap = len(query_tokens & doc_tokens)
        return overlap / len(query_tokens)
