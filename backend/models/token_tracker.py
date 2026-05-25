"""
Token 用量追踪器 — 记录每次 API 调用的 token 消耗和成本
支持 SQLite 持久化和实时统计
"""

import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path


class TokenTracker:
    """Token 消耗追踪与统计"""

    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS token_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    operation TEXT NOT NULL,
                    model TEXT NOT NULL,
                    prompt_tokens INTEGER DEFAULT 0,
                    completion_tokens INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    cache_hit_tokens INTEGER DEFAULT 0,
                    cache_miss_tokens INTEGER DEFAULT 0,
                    cost_usd REAL DEFAULT 0,
                    latency_ms REAL DEFAULT 0,
                    metadata TEXT
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_timestamp 
                ON token_usage(timestamp)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_operation 
                ON token_usage(operation)
            """)

    async def record(
        self,
        operation: str,
        model: str,
        usage,
        metadata: dict | None = None,
    ):
        """记录一次 token 消耗"""
        import json

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT INTO token_usage 
                   (timestamp, operation, model, prompt_tokens, completion_tokens,
                    total_tokens, cache_hit_tokens, cache_miss_tokens, cost_usd,
                    latency_ms, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    time.time(),
                    operation,
                    model,
                    usage.prompt_tokens,
                    usage.completion_tokens,
                    usage.total_tokens,
                    usage.cache_hit_tokens,
                    usage.cache_miss_tokens,
                    usage.cost_usd,
                    usage.latency_ms,
                    json.dumps(metadata) if metadata else None,
                ),
            )

    def get_summary(self, days: int = 30) -> dict:
        """获取指定天数内的汇总统计"""
        cutoff = time.time() - (days * 86400)
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                """SELECT 
                       COUNT(*) as total_requests,
                       SUM(prompt_tokens) as total_prompt,
                       SUM(completion_tokens) as total_completion,
                       SUM(total_tokens) as total_tokens,
                       SUM(cache_hit_tokens) as total_cache_hit,
                       SUM(cache_miss_tokens) as total_cache_miss,
                       SUM(cost_usd) as total_cost,
                       AVG(latency_ms) as avg_latency
                   FROM token_usage WHERE timestamp > ?""",
                (cutoff,),
            ).fetchone()

            daily = conn.execute(
                """SELECT 
                       DATE(timestamp, 'unixepoch') as day,
                       SUM(total_tokens) as tokens,
                       SUM(cost_usd) as cost,
                       COUNT(*) as requests
                   FROM token_usage WHERE timestamp > ?
                   GROUP BY day ORDER BY day""",
                (cutoff,),
            ).fetchall()

            by_operation = conn.execute(
                """SELECT 
                       operation,
                       COUNT(*) as count,
                       SUM(total_tokens) as tokens,
                       SUM(cost_usd) as cost
                   FROM token_usage WHERE timestamp > ?
                   GROUP BY operation ORDER BY tokens DESC""",
                (cutoff,),
            ).fetchall()

        return {
            "period_days": days,
            "total_requests": row[0] or 0,
            "total_prompt_tokens": row[1] or 0,
            "total_completion_tokens": row[2] or 0,
            "total_tokens": row[3] or 0,
            "cache_hit_tokens": row[4] or 0,
            "cache_miss_tokens": row[5] or 0,
            "cache_hit_rate": (row[4] / row[5] * 100) if row[5] else 0,
            "total_cost_usd": round(row[6] or 0, 4),
            "avg_latency_ms": round(row[7] or 0, 1),
            "daily_breakdown": [
                {"date": d[0], "tokens": d[1], "cost": d[2], "requests": d[3]}
                for d in daily
            ],
            "by_operation": [
                {"operation": o[0], "count": o[1], "tokens": o[2], "cost": o[3]}
                for o in by_operation
            ],
        }

    def get_today(self) -> dict:
        """获取今日统计"""
        return self.get_summary(days=1)
