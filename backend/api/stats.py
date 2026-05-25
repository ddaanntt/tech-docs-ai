"""
用量统计 API — Token 消耗、成本、缓存命中率
"""

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/summary")
async def get_usage_summary(request: Request, days: int = 30):
    """获取指定天数内的用量汇总"""
    tracker = request.app.state.token_tracker
    return tracker.get_summary(days=days)


@router.get("/today")
async def get_today_usage(request: Request):
    """获取今日用量"""
    tracker = request.app.state.token_tracker
    return tracker.get_today()


@router.get("/health")
async def get_system_health(request: Request):
    """系统健康检查 + MiMo 连接状态"""
    mimo = request.app.state.mimo_client
    return {
        "status": "healthy",
        "mimo_model": mimo.model,
        "mimo_stats": mimo.stats,
    }
