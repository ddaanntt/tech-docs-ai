"""
Tech-Docs-AI: 基于 MiMo 的技术文档智能问答系统
FastAPI 后端入口
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.chat import router as chat_router
from api.docs import router as docs_router
from api.stats import router as stats_router
from core.rag_engine import RAGEngine
from models.mimo_client import MiMoClient
from models.token_tracker import TokenTracker


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: initialize and cleanup resources."""
    # Startup
    app.state.mimo_client = MiMoClient(
        api_key=os.getenv("MIMO_API_KEY"),
        base_url=os.getenv("MIMO_BASE_URL", "https://api.xiaomimimo.com/v1"),
        model=os.getenv("MIMO_MODEL", "mimo-v2.5-pro"),
    )
    app.state.token_tracker = TokenTracker(
        db_path=os.getenv("TOKEN_DB_PATH", "./data/token_usage.db")
    )
    app.state.rag_engine = RAGEngine(
        mimo_client=app.state.mimo_client,
        token_tracker=app.state.token_tracker,
        vector_store_path=os.getenv("VECTOR_STORE_PATH", "./data/vectors"),
        top_k=int(os.getenv("RAG_TOP_K", "5")),
        rerank_enabled=os.getenv("RERANK_ENABLED", "true").lower() == "true",
    )
    await app.state.rag_engine.initialize()
    yield
    # Shutdown
    await app.state.mimo_client.close()
    await app.state.rag_engine.cleanup()


app = FastAPI(
    title="Tech-Docs-AI",
    description="基于 MiMo 大模型的技术文档智能问答系统",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router, prefix="/api/chat", tags=["chat"])
app.include_router(docs_router, prefix="/api/docs", tags=["docs"])
app.include_router(stats_router, prefix="/api/stats", tags=["stats"])


@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "0.1.0"}
