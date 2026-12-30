"""审核失效关闸（fail-closed）回归。

自建一条干净的剧目（含 AI 标识、备案号），挂一条已出片的镜头，然后：
  1. 没配视觉审核端点时，预审必须落 pending（不放行），verdict=unverified
  2. pending 记录进入挂起队列
  3. 镜头不会被自动置 approved
  4. 人工复核 approved 后镜头才放行，且记录不能再改
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import httpx

BASE = "http://127.0.0.1:8100"
PROBE_MP4 = BACKEND / "uploads" / "_gate_probe.mp4"
TITLE = "GATE-PROBE-审核关闸"

PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(("  OK   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))


def login(c: httpx.Client) -> str:
    r = c.post(f"{BASE}/api/v1/auth/login", data={"username": "admin", "password": "Admin@2026"})
    r.raise_for_status()
    j = r.json()
    return j.get("access_token") or j.get("token") or j["data"]["access_token"]


def make_probe_video():
    PROBE_MP4.parent.mkdir(parents=True, exist_ok=True)
    if PROBE_MP4.exists():
        return
    ff = "D:/Dowload/MSYS/ucrt64/bin/ffmpeg.exe"
    subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "testsrc=size=360x640:rate=25:duration=3",
                    "-pix_fmt", "yuv420p", str(PROBE_MP4)], check=True)


async def _seed() -> tuple[int, int]:
    from sqlalchemy import delete, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from src.config import settings
    from src.models.drama import Drama
    from src.models.production import ProdReview, ProdShot

    eng = create_async_engine(settings.DATABASE_URL)
    Session = async_sessionmaker(eng, expire_on_commit=False)
    try:
        async with Session() as sess:
            old = (await sess.execute(select(Drama).where(Drama.title == TITLE))).scalars().all()
            for d in old:
                await sess.execute(delete(ProdShot).where(ProdShot.drama_id == d.id))
                await sess.execute(delete(ProdReview).where(ProdReview.drama_id == d.id))
                await sess.delete(d)
            await sess.commit()

            drama = Drama(title=TITLE, description="审核关闸测试", price=0, status="draft",
                          tenant_id=0, ai_generated=True, ai_label_text="本片由AI生成",
                          filing_no="网剧审字(2026)第T001号")
            sess.add(drama)
            await sess.flush()
            shot = ProdShot(tenant_id=0, drama_id=drama.id, episode=1, seq=1, title="关闸镜头",
                            prompt="测试画面", dialogue="", duration_sec=3.0, aspect="9:16",
                            status="ready", output_url="/uploads/_gate_probe.mp4",
                            provider="mock", quality="draft")
            sess.add(shot)
            await sess.commit()
            return drama.id, shot.id
    finally:
        await eng.dispose()


async def _shot_statuses(drama_id: int) -> list[str]:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from src.config import settings
    from src.models.production import ProdShot

    eng = create_async_engine(settings.DATABASE_URL)
    Session = async_sessionmaker(eng, expire_on_commit=False)
    try:
        async with Session() as sess:
            rows = (await sess.execute(
                select(ProdShot).where(ProdShot.drama_id == drama_id))).scalars().all()
            return [r.status for r in rows]
    finally:
        await eng.dispose()


def main() -> int:
    make_probe_video()
    drama_id, _ = asyncio.run(_seed())

    with httpx.Client(timeout=180) as c:
        h = {"Authorization": f"Bearer {login(c)}"}

        r = c.post(f"{BASE}/api/v1/production/dramas/{drama_id}/submit-review", headers=h)
        check("submit-review 200", r.status_code == 200, str(r.status_code))
        j = r.json()
        mod = j.get("moderation") or {}
        check("未配端点 verdict=unverified", mod.get("verdict") == "unverified", str(mod.get("verdict")))
        check("fail_closed 生效", mod.get("fail_closed") is True, str(mod.get("fail_closed")))
        check("状态落 pending", j.get("status") == "pending", str(j.get("status")))
        check("requires_manual_review=True", j.get("requires_manual_review") is True)
        check("publishable=False", j.get("publishable") is False)

        rid = j["id"]
        r = c.get(f"{BASE}/api/v1/production/reviews/pending", headers=h)
        rows = (r.json() or {}).get("data") or []
        check("挂起队列可见", any(x["id"] == rid for x in rows), f"{len(rows)} 条")

        st = asyncio.run(_shot_statuses(drama_id))
        check("镜头没被自动放行", all(s != "approved" for s in st), ",".join(sorted(set(st))))

        r = c.post(f"{BASE}/api/v1/production/reviews/{rid}/decide",
                   headers=h, json={"status": "approved", "note": "人工复核通过"})
        check("人工复核可裁决", r.status_code == 200, str(r.status_code))
        check("裁决后 approved", (r.json() or {}).get("status") == "approved")

        st = asyncio.run(_shot_statuses(drama_id))
        check("裁决后镜头放行", all(s == "approved" for s in st), ",".join(sorted(set(st))))

        r = c.post(f"{BASE}/api/v1/production/reviews/{rid}/decide",
                   headers=h, json={"status": "rejected"})
        check("已裁决记录不能再改", r.status_code == 409, str(r.status_code))

        r = c.post(f"{BASE}/api/v1/production/reviews/{rid}/decide", headers=h, json={"status": "xx"})
        check("非法状态 400", r.status_code == 400, str(r.status_code))

    print(f"\n通过 {len(PASS)} / 失败 {len(FAIL)}")
    if FAIL:
        print("失败项:", FAIL)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    raise SystemExit(main())
