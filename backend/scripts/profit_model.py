"""盈利模型：把「卖多少钱 / 一分钟成片花多少钱 / 多少用户打平」算成可复跑的表。

为什么要脚本：定价和成本都会变，口算一张表第二周就过期。参数集中在这里，
改参数重跑即出 `docs/Profit-Model.md`。

成本口径（2026-11 调研，单位元）：
- 云端出片：火山方舟 Seedance 2.5 flash 720p = 4.97 元/5 秒 ≈ 0.99 元/秒；
  Seedance 2.0 mini 720p = 0.605 元/秒；Seedance 2.0 480p = 0.562 元/秒。
- 语音合成：豆包语音合成 2.0 推理 API 3 元/万字符（资源包 2.8 元/万字符）。
- 本地出片：MuseTalk 自建，只有设备折旧 + 电费，吞吐量至今未实测（OOM），按乐观/保守两档估。

用法（backend 目录）：
    ..\\.venv\\Scripts\\python.exe scripts\\profit_model.py
"""
from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "docs" / "Profit-Model.md"

# ---------- 售价（读的是库里真实套餐）----------
PLANS = [
    ("免费体验版", 0, 10),
    ("基础创作者版", 99, 60),
    ("专业工作室版", 299, 300),
    ("企业版", 899, 1200),
]
YEAR_DISCOUNT = {99: 950, 299: 2870, 899: 8630}   # 年付价，折算月均

# ---------- 成本参数 ----------
CLOUD_SEC = {
    "Seedance 2.5 flash 720p": 0.99,
    "Seedance 2.0 mini 720p": 0.605,
    "Seedance 2.0 480p": 0.562,
}
TTS_YUAN_PER_10K = 3.0          # 元/万字符
TTS_CHARS_PER_MIN = 180         # 一分钟成片大约 180 字台词（语速 3 字/秒）
STORAGE_CDN_PER_MIN = 0.02      # 存储 + 交付：720p 约 20MB/分钟，对象存储 0.12 元/GB·月
                                # 折算 0.0024 元/月，站内播放/下载 3 次约 60MB ≈ 0.012 元，取 0.02

GPU_HOST_COST = 7000            # 单机（3060 级）含税
GPU_LIFE_MONTHS = 36
GPU_POWER_KWH_PER_H = 0.35
ELEC_YUAN_PER_KWH = 0.65
GPU_HOURS_PER_MONTH = 240       # 单机月有效出片时长


def local_cost_per_min(minutes_of_gpu_per_finish_min: float) -> dict:
    monthly_dep = GPU_HOST_COST / GPU_LIFE_MONTHS
    monthly_elec = GPU_HOURS_PER_MONTH * GPU_POWER_KWH_PER_H * ELEC_YUAN_PER_KWH
    capacity_min = GPU_HOURS_PER_MONTH * 60 / minutes_of_gpu_per_finish_min
    per_min_hw = (monthly_dep + monthly_elec) / capacity_min
    tts = TTS_CHARS_PER_MIN / 10000 * TTS_YUAN_PER_10K
    return {
        "hardware": per_min_hw,
        "tts": tts,
        "storage": STORAGE_CDN_PER_MIN,
        "total": per_min_hw + tts + STORAGE_CDN_PER_MIN,
        "capacity_min": capacity_min,
    }


def cloud_cost_per_min(sec_price: float) -> dict:
    return {
        "video": sec_price * 60,
        "tts": TTS_CHARS_PER_MIN / 10000 * TTS_YUAN_PER_10K,
        "storage": STORAGE_CDN_PER_MIN,
        "total": sec_price * 60 + TTS_CHARS_PER_MIN / 10000 * TTS_YUAN_PER_10K + STORAGE_CDN_PER_MIN,
    }


def main() -> int:
    fast = local_cost_per_min(4.0)    # 乐观：1 分钟成片耗 4 分钟 GPU
    slow = local_cost_per_min(12.0)   # 保守：含换脸重跑、抽帧、编码
    cloud = {k: cloud_cost_per_min(v) for k, v in CLOUD_SEC.items()}

    L: list[str] = ["# 盈利模型（可复跑）", "",
                    "> 由 `backend/scripts/profit_model.py` 生成。改参数重跑即刷新，别口算。", ""]

    L += ["## 一、一分钟成片的真实成本", "",
          "| 出片方式 | 视频 | 语音 | 存储/CDN | 合计 元/分钟 |", "| --- | --- | --- | --- | --- |"]
    for name, c in cloud.items():
        L.append(f"| 云端 {name} | {c['video']:.1f} | {c['tts']:.2f} | {c['storage']:.2f} | **{c['total']:.1f}** |")
    for label, c in (("本地 MuseTalk 乐观(4×实时)", fast), ("本地 MuseTalk 保守(12×实时)", slow)):
        L.append(f"| {label} | {c['hardware']:.2f} | {c['tts']:.2f} | {c['storage']:.2f} | **{c['total']:.2f}** |")
    L += ["", f"单机月产能：乐观 {fast['capacity_min']:.0f} 分钟，保守 {slow['capacity_min']:.0f} 分钟（240 有效小时/月）。", ""]

    L += ["## 二、套餐毛利（本地出片）", "",
          "| 套餐 | 月付价 | 额度分钟 | 成本(元) | 毛利 | 毛利率 |", "| --- | --- | --- | --- | --- | --- |"]
    for name, price, mins in PLANS:
        if price == 0:
            L.append(f"| {name} | 0 | {mins} | {fast['total']*mins:.2f} | -{fast['total']*mins:.2f} | —（获客成本） |")
            continue
        cost = fast["total"] * mins
        gross = price - cost
        L.append(f"| {name} | {price} | {mins} | {cost:.2f} | {gross:.2f} | {gross/price*100:.0f}% |")
    L += ["", "同一套餐如果全走云端（Seedance 2.0 mini 720p）：", "",
          "| 套餐 | 月付价 | 额度分钟 | 云端成本 | 毛利 | 毛利率 |", "| --- | --- | --- | --- | --- | --- |"]
    for name, price, mins in PLANS:
        if price == 0:
            continue
        cost = cloud["Seedance 2.0 mini 720p"]["total"] * mins
        gross = price - cost
        L.append(f"| {name} | {price} | {mins} | {cost:.0f} | {gross:.0f} | {gross/price*100:.0f}% |")
    L += ["", "结论：云端出片 36 元/分钟起，任何套餐按分钟卖都是倒贴；本地出片把成本压到分角级，套餐才有可能赚钱。", ""]

    L += ["## 三、混合出片比例对毛利的影响（基础版 99 元 / 60 分钟）", "",
          "| 云端占比 | 出片成本 | 毛利 | 毛利率 |", "| --- | --- | --- | --- |"]
    cloud_mini = cloud["Seedance 2.0 mini 720p"]["total"]
    for pct in (0, 10, 20, 30, 50, 100):
        cost = 60 * (fast["total"] * (1 - pct / 100) + cloud_mini * (pct / 100))
        gross = 99 - cost
        L.append(f"| {pct}% | {cost:.1f} | {gross:.1f} | {gross/99*100:.0f}% |")
    affordable = (99 - 60 * fast["total"]) / cloud_mini
    L += ["", f"99 元套餐的毛利空间只够约 {affordable:.1f} 分钟云端成片（占 60 分钟额度的 "
              f"{affordable/60*100:.0f}%）。所以云端必须单独按秒计价，不能吃套餐额度。", ""]

    base_gross = 99 - fast["total"] * 60
    pro_gross = 299 - fast["total"] * 300
    ent_gross = 899 - fast["total"] * 1200
    blended_price = 0.3 * 99 + 0.5 * 299 + 0.2 * 899
    blended_gross = 0.3 * base_gross + 0.5 * pro_gross + 0.2 * ent_gross

    L += ["## 四、盈亏平衡（固定成本摊销）", "",
          "| 固定月成本 | 场景 | 需要的基础版用户 | 需要的均衡结构用户 | 均衡结构月收入 |",
          "| --- | --- | --- | --- | --- |"]
    for fixed, scene in ((800, "单机内测：1 台 GPU 自持 + 云主机 + 对象存储"),
                         (3000, "小规模上线：3 台 GPU + CDN + 短信/风控"),
                         (15000, "正式运营：8 台 GPU + 2 名兼职运营")):
        need_base = fixed / base_gross
        need_alt = fixed / blended_gross
        L.append(f"| {fixed} | {scene} | {need_base:.0f} | {need_alt:.0f} | {need_alt*blended_price:.0f} |")
    L += ["", f"「均衡结构」= 30% 基础版 / 50% 专业版 / 20% 企业版，客单价 {blended_price:.0f} 元、"
              f"每用户毛利 {blended_gross:.0f} 元。",
          f"本地出片下单个套餐月毛利：99 元 → {base_gross:.0f} 元，299 元 → {pro_gross:.0f} 元，"
          f"899 元 → {ent_gross:.0f} 元。",
          f"产能约束：166 个基础版用户就要 166×60 = {166*60} 分钟/月，单机乐观产能只有 "
          f"{fast['capacity_min']:.0f} 分钟，至少需要 {-(-166*60//int(fast['capacity_min']))} 台；"
          "卖超了就只能排队或转云端，峰值要按 1.5 倍硬件冗余备。", ""]

    L += ["## 五、收入结构建议（按可信度排序）", "",
          "1. **订阅**：主收入。基础版接近成本价做入口，专业/企业版吃毛利。",
          "2. **云端高质量片段按秒另售**：成本 0.605 元/秒，卖 1.5~2 元/秒，毛利 60~70%，不占套餐额度。",
          "3. **代出片服务**：本地出片按 3~5 元/分钟卖，成本 0.2 元/分钟，是当前毛利最高的一项。",
          f"4. **CPS 分销**：站内 `CPS_RATE=0.12`，99 元套餐分 {99*0.12:.2f} 元，仍留 "
          f"{base_gross - 99*0.12:.0f} 元毛利，适合冷启动铺量。",
          "5. **企业版定制**：备案、审核留痕、私有化部署单独报价，别塞进订阅。", ""]

    L += ["## 六、还没被算进来的成本（别忽略）", "",
          "- **获客**：自然流量几乎为零时，短剧工具类 CPA 常在 30~80 元/注册；99 元首月很难回本，需要年付或次月续费兜住。",
          f"- **留存**：月流失 60% 时 LTV ≈ 99×{base_gross/99:.2f}×(1/0.6) ≈ {99*(base_gross/99)/0.6:.0f} 元，"
          "仅够一次获客。留存比定价更决定盈亏。",
          "- **合规**：备案号（当前 3 部剧里 2 部为空）、AI 生成标识、内容审核人工复核，都是上线前置成本。",
          "- **支付**：`PAY_PROVIDER=mock`，微信/支付宝商户资质、结算周期（T+1/T+7）会压现金流。",
          "- **本地出片未验证**：MuseTalk 在本机 4 次 OOM，产能和良品率都是 0 实测，上面本地成本是「假设能跑」的乐观值。", ""]

    L += ["## 七、三条马上能做的动作", "",
          "1. 把套餐额度拆成「本地出片额度」和「云端秒数」，云端秒数单独扣费（改 `TIMELINE_EXPORT_COST_PER_MIN` 与 shot 计费两套口径）。",
          "2. 先测本地出片吞吐：一台 3060 跑 1 分钟成片到底要几分钟，这个数决定所有毛利数字。",
          "3. 上线前把 3 部剧的备案号补齐，AI 标识与审核留痕写进交付物，否则平台侧无法过审。", ""]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"已生成 {OUT}")
    print(f"本地成本 乐观 {fast['total']:.2f} / 保守 {slow['total']:.2f} 元每分钟；"
          f"云端 mini {cloud_mini:.1f} 元每分钟")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
