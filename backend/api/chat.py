"""
对话 API — WebSocket 流式对话 + REST 非流式接口
"""

import json
import logging
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request
from pydantic import BaseModel

from models.mimo_client import ChatMessage

logger = logging.getLogger(__name__)
router = APIRouter()


class ChatRequest(BaseModel):
    question: str
    session_id: str | None = None
    stream: bool = False
    temperature: float = 0.3


class ChatResponseModel(BaseModel):
    answer: str
    sources: list[dict]
    session_id: str
    usage: dict


# 内存会话存储（生产环境应用 Redis）
_sessions: dict[str, list[ChatMessage]] = {}


@router.post("/query", response_model=ChatResponseModel)
async def chat_query(req: ChatRequest, request: Request):
    """非流式问答接口"""
    rag_engine = request.app.state.rag_engine
    session_id = req.session_id or str(uuid4())

    # 获取历史
    history = _sessions.get(session_id, [])

    # RAG 查询
    result = await rag_engine.query(
        question=req.question,
        chat_history=history,
        temperature=req.temperature,
    )

    # 更新会话历史
    history.append(ChatMessage(role="user", content=req.question))
    history.append(ChatMessage(role="assistant", content=result.answer))
    # 只保留最近 10 轮
    _sessions[session_id] = history[-20:]

    return ChatResponseModel(
        answer=result.answer,
        sources=[
            {
                "title": s.title,
                "section": s.section,
                "source": s.source,
                "score": round(s.score, 3),
            }
            for s in result.sources
        ],
        session_id=session_id,
        usage={
            "prompt_tokens": result.usage.usage.prompt_tokens,
            "completion_tokens": result.usage.usage.completion_tokens,
            "total_tokens": result.usage.usage.total_tokens,
            "cache_hit_tokens": result.usage.usage.cache_hit_tokens,
            "cost_usd": result.usage.usage.cost_usd,
            "latency_ms": result.usage.usage.latency_ms,
        },
    )


@router.websocket("/ws/{session_id}")
async def chat_websocket(websocket: WebSocket, session_id: str):
    """WebSocket 流式对话接口"""
    await websocket.accept()
    rag_engine = websocket.app.state.rag_engine

    if session_id not in _sessions:
        _sessions[session_id] = []

    try:
        while True:
            # 接收用户消息
            data = await websocket.receive_text()
            payload = json.loads(data)
            question = payload.get("question", "")
            temperature = payload.get("temperature", 0.3)

            if not question.strip():
                continue

            history = _sessions.get(session_id, [])

            # 发送检索开始信号
            await websocket.send_json({"type": "status", "stage": "retrieving"})

            # 先做检索
            import time
            from core.rag_engine import RAGResponse

            chunks = await rag_engine._retriever.retrieve(question)
            if rag_engine._reranker and chunks:
                chunks = await rag_engine._reranker.rerank(question, chunks)
                chunks = chunks[: rag_engine.top_k]

            # 发送检索结果
            await websocket.send_json({
                "type": "sources",
                "sources": [
                    {"title": c.title, "section": c.section, "score": c.score}
                    for c in chunks
                ],
            })

            # 构建消息并流式生成
            context = rag_engine._build_context(chunks)
            messages = rag_engine._build_messages(question, context, history)

            await websocket.send_json({"type": "status", "stage": "generating"})

            # 流式调用 MiMo
            full_answer = ""
            async for chunk in await rag_engine.mimo_client.chat(
                messages=messages,
                temperature=temperature,
                stream=True,
            ):
                full_answer += chunk
                await websocket.send_json({"type": "chunk", "content": chunk})

            # 发送完成信号
            await websocket.send_json({"type": "done"})

            # 更新会话
            history.append(ChatMessage(role="user", content=question))
            history.append(ChatMessage(role="assistant", content=full_answer))
            _sessions[session_id] = history[-20:]

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {session_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await websocket.close(code=1011, reason=str(e))


@router.get("/sessions/{session_id}/history")
async def get_session_history(session_id: str):
    """获取会话历史"""
    history = _sessions.get(session_id, [])
    return {
        "session_id": session_id,
        "messages": [{"role": m.role, "content": m.content} for m in history],
    }


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """清除会话"""
    _sessions.pop(session_id, None)
    return {"status": "cleared"}
