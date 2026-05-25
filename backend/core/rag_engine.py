"""
RAG 核心引擎 — 检索增强生成管线
协调 Retriever → Reranker → MiMo 推理的完整流程
"""

import logging
from dataclasses import dataclass

from models.mimo_client import ChatMessage, ChatResponse, MiMoClient
from models.token_tracker import TokenTracker

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一个专业的技术文档问答助手。基于提供的上下文文档回答用户问题。

规则：
1. 只基于提供的上下文回答，不要编造信息
2. 如果上下文中没有相关信息，明确告知用户
3. 回答要准确、简洁，包含代码示例时保持格式正确
4. 引用来源时标注文档标题和章节
5. 支持中英文双语回答，跟随用户语言"""


@dataclass
class RetrievedChunk:
    """检索到的文档片段"""
    content: str
    source: str          # 来源文档路径/URL
    title: str           # 文档标题
    section: str         # 章节名
    score: float         # 检索相关性分数
    rerank_score: float  # 重排序分数（如有）


@dataclass
class RAGResponse:
    """RAG 引擎的完整响应"""
    answer: str
    sources: list[RetrievedChunk]
    usage: ChatResponse
    retrieval_time_ms: float
    generation_time_ms: float


class RAGEngine:
    """RAG 引擎：协调检索、重排序、生成"""

    def __init__(
        self,
        mimo_client: MiMoClient,
        token_tracker: TokenTracker,
        vector_store_path: str,
        top_k: int = 5,
        rerank_enabled: bool = True,
    ):
        self.mimo_client = mimo_client
        self.token_tracker = token_tracker
        self.vector_store_path = vector_store_path
        self.top_k = top_k
        self.rerank_enabled = rerank_enabled
        self._retriever = None
        self._reranker = None
        self._vector_store = None

    async def initialize(self):
        """初始化向量存储和检索器"""
        from indexer.vector_store import VectorStore
        from core.retriever import HybridRetriever
        from core.reranker import Reranker

        self._vector_store = VectorStore(path=self.vector_store_path)
        await self._vector_store.load()

        self._retriever = HybridRetriever(
            vector_store=self._vector_store,
            top_k=self.top_k * 2,  # 多召回，后面重排序筛选
        )

        if self.rerank_enabled:
            self._reranker = Reranker()
            await self._reranker.load()

        logger.info(
            f"RAG Engine initialized: top_k={self.top_k}, "
            f"rerank={self.rerank_enabled}, "
            f"store_size={self._vector_store.count()}"
        )

    async def query(
        self,
        question: str,
        chat_history: list[ChatMessage] | None = None,
        temperature: float = 0.3,
    ) -> RAGResponse:
        """
        完整 RAG 查询流程
        
        1. 检索相关文档片段
        2. 可选：重排序
        3. 构建 Prompt
        4. 调用 MiMo 生成回答
        5. 记录 Token 消耗
        """
        import time

        # Step 1: Retrieval
        retrieval_start = time.monotonic()
        chunks = await self._retriever.retrieve(question)
        retrieval_time = (time.monotonic() - retrieval_start) * 1000

        # Step 2: Rerank (optional)
        if self._reranker and chunks:
            chunks = await self._reranker.rerank(question, chunks)
            chunks = chunks[: self.top_k]

        # Step 3: Build prompt
        context = self._build_context(chunks)
        messages = self._build_messages(question, context, chat_history)

        # Step 4: Generate
        gen_start = time.monotonic()
        response = await self.mimo_client.chat(
            messages=messages,
            temperature=temperature,
            max_tokens=4096,
        )
        gen_time = (time.monotonic() - gen_start) * 1000

        # Step 5: Track usage
        await self.token_tracker.record(
            operation="rag_query",
            model=self.mimo_client.model,
            usage=response.usage,
            metadata={
                "question_length": len(question),
                "context_length": len(context),
                "chunks_count": len(chunks),
                "retrieval_ms": retrieval_time,
                "generation_ms": gen_time,
            },
        )

        return RAGResponse(
            answer=response.content,
            sources=chunks,
            usage=response,
            retrieval_time_ms=retrieval_time,
            generation_time_ms=gen_time,
        )

    def _build_context(self, chunks: list[RetrievedChunk]) -> str:
        """将检索到的片段组装成上下文字符串"""
        if not chunks:
            return "（未找到相关文档）"

        parts = []
        for i, chunk in enumerate(chunks, 1):
            parts.append(
                f"---\n"
                f"[来源 {i}] {chunk.title} > {chunk.section}\n"
                f"URL: {chunk.source}\n"
                f"相关度: {chunk.score:.3f}\n"
                f"---\n{chunk.content}\n"
            )
        return "\n".join(parts)

    def _build_messages(
        self,
        question: str,
        context: str,
        chat_history: list[ChatMessage] | None,
    ) -> list[ChatMessage]:
        """构建完整的对话消息列表"""
        messages = [ChatMessage(role="system", content=SYSTEM_PROMPT)]

        # 添加历史对话（最多保留最近 5 轮）
        if chat_history:
            messages.extend(chat_history[-10:])

        # 添加当前问题 + 检索上下文
        user_content = (
            f"## 检索到的文档片段\n\n{context}\n\n"
            f"## 用户问题\n\n{question}"
        )
        messages.append(ChatMessage(role="user", content=user_content))

        return messages

    async def cleanup(self):
        """清理资源"""
        if self._vector_store:
            await self._vector_store.close()
