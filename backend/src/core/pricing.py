"""定价读取/覆盖（P3-1）：估算与计费统一从这里取单价。

优先级：租户行 > 全局行(tenant_id=0) > settings 默认值。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select

from src.config import settings
from src.db.database import AsyncSessionLocal
from src.models.pricing import PricingConfig

_PRICE_FIELDS = (
    "draft_per_min", "final_per_min", "cloud_price_per_sec",
    "cloud_cost_per_sec", "cloud_min_purchase_sec",
)


def _defaults() -> dict[str, Any]:
    return {
        "draft_per_min": settings.SHOT_DRAFT_COST_PER_MIN,
        "final_per_min": settings.SHOT_FINAL_COST_PER_MIN,
        "cloud_price_per_sec": settings.CLOUD_PRICE_PER_SEC,
        "cloud_cost_per_sec": settings.CLOUD_COST_PER_SEC,
        "cloud_min_purchase_sec": settings.CLOUD_MIN_PURCHASE_SEC,
        "model_rates": {},
    }


def _merge(out: dict[str, Any], row: PricingConfig) -> None:
    for k in _PRICE_FIELDS:
        v = getattr(row, k, None)
        if v is not None:
            out[k] = v
    mr = getattr(row, "model_rates", None)
    if mr:
        base = dict(out.get("model_rates") or {})
        for mid, spec in mr.items():
            base[mid] = {**(base.get(mid) or {}), **(spec or {})}
        out["model_rates"] = base


def rate_for_model(pricing: dict[str, Any], model_id: str | None,
                   quality: str, provider_kind: str | None = None) -> tuple[float, float, float]:
    """取某模型在档位下的单价：返回 (per_min, cloud_price_per_sec, cloud_cost_per_sec)。

    模型梯度表内配置优先；缺字段回退基础单价。
    """
    per_min = pricing["draft_per_min"] if quality == "draft" else pricing["final_per_min"]
    cloud_price = pricing["cloud_price_per_sec"]
    cloud_cost = pricing["cloud_cost_per_sec"]
    if model_id:
        spec = (pricing.get("model_rates") or {}).get(model_id) or {}
        per_min = spec.get("draft_per_min" if quality == "draft" else "final_per_min", per_min)
        cloud_price = spec.get("cloud_price_per_sec", cloud_price)
        cloud_cost = spec.get("cloud_cost_per_sec", cloud_cost)
    return per_min, cloud_price, cloud_cost


async def get_pricing(tenant_id: int) -> dict[str, Any]:
    """合并全局行 + 租户行，缺省回退 settings。"""
    out = _defaults()
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(
            select(PricingConfig).where(PricingConfig.tenant_id.in_([0, int(tenant_id)])))
        by = {r.tenant_id: r for r in res.scalars().all()}
    if glob := by.get(0):
        _merge(out, glob)
    if t := by.get(int(tenant_id)):
        _merge(out, t)
    return out


async def upsert_pricing(tenant_id: int, payload: dict[str, Any],
                         user_id: int | None = None, global_row: bool = False) -> PricingConfig:
    """写入定价覆盖行。global_row=True 写全局行(tenant_id=0)，否则写租户行。"""
    target_tid = 0 if global_row else int(tenant_id)
    async with AsyncSessionLocal() as sess:
        row = await sess.scalar(select(PricingConfig).where(PricingConfig.tenant_id == target_tid))
        if not row:
            row = PricingConfig(tenant_id=target_tid, updated_by=user_id)
            sess.add(row)
        for k in _PRICE_FIELDS:
            if payload.get(k) is not None:
                setattr(row, k, payload[k])
        if payload.get("model_rates") is not None:
            row.model_rates = payload["model_rates"]
        if payload.get("note") is not None:
            row.note = payload["note"]
        row.updated_by = user_id
        await sess.commit()
        await sess.refresh(row)
        return row
