"""弹幕/实时统计跨进程、跨实例广播回归（Redis Pub/Sub 总线）

覆盖：
1. 本实例内广播：两个客户端连同一个直播间，A 发的弹幕 B 能收到（改造前完全收不到）
2. 跨实例广播：8100 与 8101（另一个 uvicorn 进程，2 worker）互相可见
3. 连接断开不污染共享 Redis 连接池（改造前 finally 里 close() 会把池关掉，之后所有弹幕都报错）
4. 实时统计：任意实例投一个 bus:stat 事件，两个实例上的统计订阅者都能收到刷新
5. 弹幕历史列表被裁剪在最近 500 条

用法（CWD=backend，两个实例都已启动）：
  ..\\.venv\\Scripts\\python.exe scripts\\test_ws_bus.py `
      --a http://127.0.0.1:8100 --b http://127.0.0.1:8101
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

import websockets

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FAILS: list[str] = []
TOKEN = int(time.time() * 1000)  # 每次跑用新文本，避免和上一次的残留混淆


def check(name: str, cond: bool, extra: str = "") -> None:
    if cond:
        print(f"  [OK]   {name}")
    else:
        print(f"  [FAIL] {name}   {extra}")
        FAILS.append(name)


def ws_url(base: str, path: str) -> str:
    return base.replace("http://", "ws://").replace("https://", "wss://") + path


async def recv_json(ws, timeout: float = 5.0) -> dict:
    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
    return json.loads(raw)


async def recv_type(ws, types, timeout: float = 5.0) -> dict:
    """跳过广播来的 danmaku 帧，只取「发给发送方自己的」回执帧。

    广播改造后，发送方也会从总线收到自己那条弹幕（danmaku 帧），
    所以拿 ACK/限流回执时不能盲取下一帧。
    """
    deadline = asyncio.get_event_loop().time() + timeout
    while True:
        left = deadline - asyncio.get_event_loop().time()
        if left <= 0:
            return {}
        raw = await asyncio.wait_for(ws.recv(), timeout=left)
        msg = json.loads(raw)
        if msg.get("type") in types:
            return msg


async def connect(url: str, settle: float = 0.35):
    """连上后等一小会儿再发消息。

    WebSocket 握手完成 ≠ 服务端已经把这条连接登记进本地注册表；如果连上立刻 publish，
    这条广播就会漏掉（这不是 bug，是「订阅要生效」的正常时序）。测试里显式等一下。"""
    ws = await websockets.connect(url)
    await asyncio.sleep(settle)
    return ws


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="http://127.0.0.1:8100")
    ap.add_argument("--b", default="http://127.0.0.1:8101")
    ap.add_argument("--stream", type=int, default=1)
    args = ap.parse_args()

    from src.core.redis_client import get_redis

    rc = get_redis()
    stream = args.stream
    dpath = f"/api/v1/live/danmaku/{stream}"
    spath = f"/api/v1/live/stat/{stream}"

    print("== 1. 本实例内：A 发的弹幕 B 能收到 ==")
    a1 = await connect(ws_url(args.a, dpath))
    a2 = await connect(ws_url(args.a, dpath))
    sender = await connect(ws_url(args.a, dpath))
    text1 = f"同实例-{TOKEN}"
    await sender.send(json.dumps({"uid": "t_sender", "text": text1, "color": "#ff0"}))
    ack = await recv_type(sender, {"ok", "blocked", "rate_limit", "room_limit"})
    check("发送方收到 ACK", ack.get("type") == "ok", str(ack)[:120])
    r1, r2 = await asyncio.gather(recv_json(a1), recv_json(a2))
    check("同实例观众 1 收到弹幕", r1.get("type") == "danmaku" and r1.get("text") == text1, str(r1)[:120])
    check("同实例观众 2 收到弹幕", r2.get("type") == "danmaku" and r2.get("text") == text1, str(r2)[:120])
    check("消息带来源实例标识 via", bool(r1.get("via")), str(r1.get("via")))

    print("== 2. 跨实例：8100 与 8101 互通 ==")
    b1 = await connect(ws_url(args.b, dpath))
    b2 = await connect(ws_url(args.b, dpath))  # 8101 有 2 个 worker，两个连接大概率落在不同 worker
    text2 = f"跨实例-{TOKEN}"
    await sender.send(json.dumps({"uid": "t_sender", "text": text2, "color": "#0ff"}))
    await recv_type(sender, {"ok"})
    got = await asyncio.gather(recv_json(a1), recv_json(a2), recv_json(b1), recv_json(b2))
    check("8100 的 2 个连接都收到", all(g.get("text") == text2 for g in got[:2]), str([g.get("text") for g in got])[:120])
    check("8101（另一进程/2 worker）的 2 个连接都收到",
          all(g.get("text") == text2 for g in got[2:]), str([g.get("text") for g in got])[:120])

    print("== 3. 断开一个连接不影响其它（共享连接池回归）==")
    await a1.close()
    text3 = f"断开后-{TOKEN}"
    await sender.send(json.dumps({"uid": "t_sender", "text": text3}))
    await recv_type(sender, {"ok"})
    rest = await asyncio.gather(recv_json(a2), recv_json(b1), recv_json(b2))
    check("剩余连接仍能收到（连接池没被关掉）",
          all(g.get("text") == text3 for g in rest), str([g.get("text") for g in rest])[:120])
    # 再发一条，确认写入 Redis 的历史列表也没断
    text4 = f"写历史-{TOKEN}"
    await sender.send(json.dumps({"uid": "t_sender", "text": text4}))
    await recv_type(sender, {"ok"})
    await asyncio.gather(recv_json(a2), recv_json(b1), recv_json(b2))
    n = await rc.llen(f"live:{stream}:danmaku")
    last = await rc.lindex(f"live:{stream}:danmaku", -1)
    check("弹幕写进 Redis 历史列表", n > 0 and json.loads(last).get("text") == text4, f"len={n}")

    print("== 4. 实时统计：跨实例事件投递 ==")
    s1 = await connect(ws_url(args.a, spath))
    s2 = await connect(ws_url(args.b, spath))
    g1, g2 = await asyncio.gather(recv_json(s1), recv_json(s2))
    check("连上即收到一次统计", g1.get("type") == "stat_update" and g2.get("type") == "stat_update",
          f"{g1.get('type')}/{g2.get('type')}")
    check("统计结构含 branch_top", isinstance(g1.get("data", {}).get("branch_top"), list))
    # 模拟「任意一个实例触发」：直接投总线事件
    await rc.publish("bus:stat", json.dumps({"stream_id": stream, "reason": "test"}))
    h1, h2 = await asyncio.gather(recv_json(s1), recv_json(s2), return_exceptions=True)
    check("8100 统计订阅者收到事件", isinstance(h1, dict) and h1.get("type") == "stat_update", str(h1)[:120])
    check("8101 统计订阅者收到事件", isinstance(h2, dict) and h2.get("type") == "stat_update", str(h2)[:120])

    print("== 5. 历史列表裁剪 ==")
    check("列表长度不超过 500", n <= 500, f"len={n}")

    print("== 6. 限流桶跨实例共享（同一 uid 在 8100/8101 共用配额）==")
    # 默认 danmaku_user_max=5 / window=10s。同 uid 在两个实例各发 4 条，总 8 条，
    # 若计数是进程内的就一条都不会被限；走 Redis 则超额部分必须被 rate_limit 拒绝。
    l1 = await connect(ws_url(args.a, dpath))
    l2 = await connect(ws_url(args.b, dpath))
    lim_uid = f"t_limiter_{TOKEN}"
    results = []
    for conn in (l1, l1, l1, l1, l2, l2, l2, l2):
        await conn.send(json.dumps({"uid": lim_uid, "text": f"limit-{len(results)}"}))
        results.append((await recv_type(conn, {"ok", "rate_limit", "room_limit", "blocked"})).get("type"))
        await asyncio.sleep(0.05)
    allowed = sum(1 for x in results if x == "ok")
    print(f"     8 发结果 {results}")
    check("同 uid 跨实例合计被限在 5 条以内", allowed <= 5, f"allowed={allowed}")
    check("确实出现 rate_limit", "rate_limit" in results, str(results))

    for ws in (a2, b1, b2, sender, s1, s2, l1, l2):
        try:
            await ws.close()
        except Exception:  # noqa: BLE001
            pass

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: {FAILS}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
