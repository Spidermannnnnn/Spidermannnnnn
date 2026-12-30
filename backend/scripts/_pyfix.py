import io, re, sys, shutil, os

def rd(p):
    return io.open(p, encoding="utf-8").read()

def wr(p, s):
    io.open(p, "w", encoding="utf-8").write(s)

# ---------- 1. live.py : 装闸 + 补 push ----------
w = "src/routers/live.py"
shutil.copy(w, w + ".bak_pyfix")
t = rd(w)
if "from src.core.live_guard import" not in t:
    t = t.replace("from src.core.auth import get_current_user",
                  "from src.core.auth import get_current_user\nfrom src.core.live_guard import guard_name, guard_remark", 1)
old = "async def create_live(payload: LiveCreate, user=Depends(get_current_user)):\n    async with AsyncSessionLocal() as sess:"
new = ("async def create_live(payload: LiveCreate, user=Depends(get_current_user)):\n"
       "    _name = guard_name(payload.name)\n"
       "    _remark = guard_remark(getattr(payload, 'remark', ''))\n"
       "    async with AsyncSessionLocal() as sess:")
if old in t:
    t = t.replace(old, new, 1)
elif "_name = guard_name" not in t:
    # 缩进兜底：按函数体实际缩进来插
    m = re.search(r"(async def create_live\([^\n]*\)\s*:\s*\n)(\s*)async with AsyncSessionLocal\(\) as sess:", t)
    if m:
        ind = m.group(2)
        t = t[:m.end(2)] + "_name = guard_name(payload.name)\n" + ind + "_remark = guard_remark(getattr(payload, 'remark', ''))\n" + ind + t[m.end(2):]
t = t.replace("name=payload.name,", "name=_name,")
# return 里补 rtmp_publish_url（用单引号拼，躲开 PS 那种引号地狱）
if 'rtmp_publish_url' not in t.split("async def create_live",1)[1].split("\n@router",1)[0]:
    t = t.replace('"status": stream.status,\n            }',
                  '"status": stream.status,\n'
                  '                "rtmp_publish_url": "rtmp://127.0.0.1:8554/" + stream.stream_key + "/" + stream.stream_key,\n'
                  '            }', 1)
wr(w, t)
print("live.py   ->", [l.strip() for l in rd(w).splitlines() if "guard_name" in l or "rtmp_publish_url" in l or "name=_name" in l])

# ---------- 2. wallet.py : type 白名单（第 N+4 次，按函数锚点插，不猜缩进）----------
k = "src/routers/wallet.py"
shutil.copy(k, k + ".bak_pyfix")
t = rd(k)
if "bad adjust type" not in t:
    m = re.search(r"(async def adjust_wallet\([^)]*\)\s*:\s*\n)([ \t]*)(?=.*)", t)
    lines = t.splitlines()
    di = next(i for i, l in enumerate(lines) if l.startswith("async def adjust_wallet"))
    si = next(i for i in range(di + 1, len(lines)) if "scope_ids(" in lines[i])
    ind = re.match(r"\s*", lines[si]).group(0)
    block = [ind + '# ★ 签名里 type="admin_adjust" 是喘气口：query 不许伪装系统入账',
             ind + 'if type not in ("admin_adjust", "recharge", "consume", "refund", "settle"):',
             ind + '    raise HTTPException(400, "bad adjust type")']
    lines[si+1:si+1] = block
    t = "\n".join(lines) + ("\n" if t.endswith("\n") else "")
    wr(k, t)
print("wallet.py ->", [l.strip() for l in rd(k).splitlines() if "bad adjust type" in l])

# ---------- 3. live_control.py : switch-node 捞库 + 比归属 ----------
c = "src/routers/live_control.py"
shutil.copy(c, c + ".bak_pyfix")
t = rd(c)
needle = "async with AsyncSessionLocal() as session:"
anchor = '"""主播后台强制切换镜头：先写审计日志，再下发切换指令到 worker。"""'
if "cannot switch another principal" not in t and needle in t:
    guard = ('\n        _row = await session.get(LiveStream, stream_id)\n'
             '        if _row is None:\n'
             '            raise HTTPException(404, "room not found")\n'
             '        if int(getattr(_row, "user_id", 0) or 0) != int(user.id) and not bool(getattr(user, "is_superuser", False)):\n'
             '            raise HTTPException(403, "cannot switch another principal\'s stream")\n'
             '        if len(str(target_node_id)) > 128 or any(ch in str(target_node_id) for ch in "..\\/\'\"$;`"):\n'
             '            raise HTTPException(400, "bad target_node_id")')
    if anchor in t:
        t = t.replace(anchor, anchor + guard, 1)
    else:
        t = t.replace(needle, needle + guard, 1)
    if "import LiveStream" not in t.split("\n@router",1)[0]:
        t = t.replace("from src.models.live_audit_log",
                      "from src.models.live_stream import LiveStream\nfrom src.models.live_audit_log", 1)
    wr(c, t)
print("live_control.py ->", [l.strip() for l in rd(c).splitlines() if "cannot switch" in l or "room not found" in l or "LiveStream" in l])

# ---------- 4. gift_rank.py : 那行裸 user_id: int ----------
g = "src/routers/gift_rank.py"
if os.path.exists(g):
    shutil.copy(g, g + ".bak_pyfix")
    t = rd(g)
    if "cannot send gift as another user" not in t:
        t = re.sub(r"user_id\s*:\s*int\s*,", "user_id: int | None = None,", t, count=1)
        t = re.sub(r"(db:\s*AsyncSession\s*=\s*Depends\(get_db\))\s*\)",
                   "db: AsyncSession = Depends(get_db),\n                    user = Depends(get_current_user))", t, count=1)
        head = "from src.core.auth import get_current_user\nfrom src.core.live_guard import guard_key\n"
        if "get_current_user" not in t.split("\n@router",1)[0]:
            t = head + t
        # 函数体首行插归属比对
        m = re.search(r"(async def send_gift\([^)]*\)\s*:\s*\n)(\s*)", t)
        if m:
            ind = m.group(2)
            g_ = (ind + "if user_id is not None and int(user_id) != int(user.id):\n"
                  + ind + '    raise HTTPException(403, "cannot send gift as another user")\n'
                  + ind + "me_u = int(user.id)\n"
                  + ind + "stream_key = guard_key(stream_key)\n"
                  + ind + "if count <= 0 or count > 999:\n"
                  + ind + '    raise HTTPException(400, "bad count: 1-999")\n')
            t = t[:m.end(2)] + g_ + t[m.end(2):]
        wr(g, t)
    print("gift_rank.py ->", [l.strip() for l in rd(g).splitlines() if "cannot send gift" in l or "get_current_user" in l])
print("ALL DONE")
