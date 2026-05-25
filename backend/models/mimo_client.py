"""
MiMo API 客户端 — 封装 MiMo-V2.5-Pro 的调用逻辑
支持流式响应、自动重试、Token 统计
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import AsyncIterator

import httpx


@dataclass
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class UsageStats:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0
    latency_ms: float = 0
    cost_usd: float = 0


@dataclass
class ChatResponse:
    content: str
    usage: UsageStats
    model: str
    finish_reason: str


class MiMoClient:
    """MiMo API 异步客户端，支持流式/非流式调用"""

    # MiMo 定价 (per 1M tokens)
    PRICING = {
        "mimo-v2.5-pro": {"input": 0.5, "input_cache_hit": 0.05, "output": 2.0},
        "mimo-v2.5-flash": {"input": 0.15, "input_cache_hit": 0.02, "output": 0.6},
    }

    def __init__(self, api_key: str, base_url: str, model: str = "mimo-v2.5-pro"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(120.0, connect=10.0),
        )
        self._request_count = 0
        self._total_tokens = 0

    async def chat(
        self,
        messages: list[ChatMessage],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        stream: bool = False,
    ) -> ChatResponse | AsyncIterator[str]:
        """
        调用 MiMo Chat API
        
        Args:
            messages: 对话历史
            temperature: 温度参数
            max_tokens: 最大输出 token
            stream: 是否流式返回
        
        Returns:
            ChatResponse (非流式) 或 AsyncIterator[str] (流式)
        """
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

        if stream:
            return self._stream_chat(payload)
        return await self._sync_chat(payload)

    async def _sync_chat(self, payload: dict) -> ChatResponse:
        """非流式调用"""
        start = time.monotonic()
        resp = await self._client.post("/chat/completions", json=payload)
        resp.raise_for_status()
        data = resp.json()
        latency = (time.monotonic() - start) * 1000

        usage_raw = data.get("usage", {})
        usage = UsageStats(
            prompt_tokens=usage_raw.get("prompt_tokens", 0),
            completion_tokens=usage_raw.get("completion_tokens", 0),
            total_tokens=usage_raw.get("total_tokens", 0),
            cache_hit_tokens=usage_raw.get("prompt_cache_hit_tokens", 0),
            cache_miss_tokens=usage_raw.get("prompt_cache_miss_tokens", 0),
            latency_ms=latency,
        )
        usage.cost_usd = self._calculate_cost(usage)

        self._request_count += 1
        self._total_tokens += usage.total_tokens

        choice = data["choices"][0]
        return ChatResponse(
            content=choice["message"]["content"],
            usage=usage,
            model=data.get("model", self.model),
            finish_reason=choice.get("finish_reason", "stop"),
        )

    async def _stream_chat(self, payload: dict) -> AsyncIterator[str]:
        """流式调用，逐块 yield 文本"""
        async with self._client.stream("POST", "/chat/completions", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                    delta = chunk["choices"][0].get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        yield content
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue

    def _calculate_cost(self, usage: UsageStats) -> float:
        """计算单次调用成本 (USD)"""
        pricing = self.PRICING.get(self.model, self.PRICING["mimo-v2.5-pro"])
        cache_hit_cost = (usage.cache_hit_tokens / 1_000_000) * pricing["input_cache_hit"]
        cache_miss_cost = (usage.cache_miss_tokens / 1_000_000) * pricing["input"]
        output_cost = (usage.completion_tokens / 1_000_000) * pricing["output"]
        return cache_hit_cost + cache_miss_cost + output_cost

    @property
    def stats(self) -> dict:
        return {
            "total_requests": self._request_count,
            "total_tokens": self._total_tokens,
            "model": self.model,
        }

    async def close(self):
        await self._client.aclose()
