# -*- coding: utf-8 -*-
"""★ 缺口1/2/3/7/12: 把补全件接进你 E 盘那份现存 main.py / models\__init__.py / api\v1\__init__.py
   幂等: 跑几遍都一样; 动手前每个文件先留 .bak_wire_<时间戳>
   用法: .venv\Scripts\python.exe scripts\wire_main.py [backend目录]
"""
from __future__ import annotations

import datetime as _dt
import re
import shutil
import sys
from pathlib import Path

BE = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]).resolve()
ST = _dt.datetime.now().strftime("%H%M%S")
log: list[str] = []


def rd(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig") if p.is_file() else ""


def wr(p: Path, s: str) -> None:
    if p.is_file():
        shutil.copy2(p, p.with_suffix(p.suffix + f".bak_wire_{ST}"))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")
    log.append("  ✎ " + str(p.relative_to(BE)))


def bak_only(p: Path) -> None:
    if p.is_file():
        shutil.copy2(p, p.with_suffix(p.suffix + f".bak_wire_{ST}"))


# ── 1. models/__init__.py:38 那行 —— 缺口1 的根, 指到 prod_tables, 老的 drama.py 一根毛不动 ──
mi = BE / "src" / "models" / "__init__.py"
s = rd(mi)
LINE = "from src.models.prod_tables import Artifact, GenJob, GenJobStep, ProdShot, ProdBase  # noqa: F401,E402  ★刀203"
if "prod_tables" in s:
    log.append("  ✔ models/__init__ 已指 prod_tables, 不动")
else:
    s2, n = re.subn(r"^from src\.models\.drama import[^\r\n]*$", LINE, s, flags=re.M)
    if n == 0:
        s2 = s.rstrip() + "\r\n" + LINE + "\r\n"
    wr(mi, s2)
    log.append("     └─ 第38行 Artifact 那个不存在的名字 → prod_tables")

# ── 2. api/v1/__init__.py: 挂 drama + health 路由 ──
ai = BE / "src" / "api" / "v1" / "__init__.py"
s = rd(ai)
add = []
if "api.v1.drama" not in s and "import drama" not in s:
    add.append("from src.api.v1 import drama as _drama_mod  # ★刀203")
if "api.v1.health" not in s and "import health" not in s:
    add.append("from src.api.v1.health import router as _health_router  # ★刀203")
if add:
    s2 = s.rstrip() + "\r\n" + "\r\n".join(add) + "\r\n"
    # 挂在 api_router 定义之后(找 include_router 的第一行插前面也行, 直接尾部挂最稳)
    s2 += ("\r\ntry:\r\n"
           "    api_router.include_router(_drama_mod.router, prefix='/drama', tags=['drama-prod'])"
           "  # noqa\r\n"
           "except NameError:  # 有的工程叫 router / v1_router\r\n"
           "    _r = globals().get('api_router') or globals().get('router') or globals().get('v1_router')\r\n"
           "    if _r is not None: _r.include_router(_drama_mod.router, prefix='/drama', tags=['drama-prod'])\r\n"
           "try:\r\n"
           "    api_router.include_router(_health_router, tags=['health'])\r\n"
           "except NameError:\r\n"
           "    _r = globals().get('api_router') or globals().get('router') or globals().get('v1_router')\r\n"
           "    if _r is not None: _r.include_router(_health_router, tags=['health'])\r\n")
    wr(ai, s2)
else:
    log.append("  ✔ api/v1/__init__ 路由已挂, 不动")

# ── 3. main.py: /healthz 兜底 + output_drama mount(缩进进 try, 168 那四个空格) ──
mp = BE / "main.py"
s = rd(mp)
if not s:
    alt = BE / "src" / "main.py"
    s = rd(alt)
    if s:
        mp = alt
if s:
    bak_only(mp)
    changed = False
    if "health" not in s.split("app =")[0][-400:]:
        anchor = None
        for m in re.finditer(r"include_router\([^\n]*\)", s):
            anchor = m
        if anchor:
            ind = re.match(r"\s*", s[anchor.start():].split("\n")[0] if False else "").group(0)
            line_ind = (re.match(r"\n(\s*)", s[max(0, anchor.start() - 1):]) or re.match(r"()", "")).group(1)
            ins = anchor.end()
            s = (s[:ins] + "\r\n" + line_ind
                 + "try:  # ★刀203 healthz(即便 v1 挂载炸了, 门卫也有心跳可敲)\r\n"
                 + line_ind + "    from src.api.v1.health import router as _hz\r\n"
                 + line_ind + "    app.include_router(_hz, tags=['health'])\r\n"
                 + line_ind + "except Exception as _e:  # noqa: 只喊不吞\r\n"
                 + line_ind + "    logging.getLogger('uvicorn.error').exception('healthz 挂不上: %r', _e)\r\n")
            changed = True
    if "StaticFiles" not in s or "output_drama" not in s:
        # 找最后一个 app.include_router 所在的缩进块, 跟它同级挂 mount
        m = None
        for m in re.finditer(r"^(\s*)app\.include_router\([^\n]*\)$", s, re.M):
            pass
        if m:
            ind = m.group(1)
            s = s.rstrip() + "\r\n\r\n" + ind + "# ★刀203: 出片目录门牌(168 那四个空格 —— 必须在 try 里带缩进)\r\n" + ind + "try:\r\n" \
                + ind + "    from fastapi.staticfiles import StaticFiles as _SF\r\n" \
                + ind + "    from src.core.paths import backend_root as _br\r\n" \
                + ind + "    import os as _os\r\n" \
                + ind + "    _od = _os.path.join(_br(), 'output_drama')\r\n" \
                + ind + "    _os.makedirs(_od, exist_ok=True)\r\n" \
                + ind + "    app.mount('/output_drama', _SF(directory=_od, html=False), name='output_drama')\r\n" \
                + ind + "except Exception as _e:  # noqa\r\n" \
                + ind + "    logging.getLogger('uvicorn.error').exception('mount output_drama 炸了: %r', _e)\r\n"
            changed = True
        else:
            log.append("  ⚠ main.py 里没找着 app.include_router 锚点 —— mount 手动贴(见 README 接线段)")
    if changed:
        wr(mp, s)
    else:
        log.append("  ✔ main.py healthz+mount 都在, 不动")
else:
    log.append("  ⚠ 没找着 main.py(backend/main.py 或 backend/src/main.py)")

# ── 4. auth.py: except Exception → 500 + logger.exception(只 ValueError→401) ──
af = BE / "src" / "api" / "v1" / "auth.py"
s = rd(af)
if af.is_file() and "auth_patch" not in s:
    bak_only(af)
    s = ("# ★刀203: 最贵的一行 —— 只有 ValueError(密码错)才 401, 其余原样 500 + traceback\r\n"
         "from src.api.v1.auth_patch import map_login_error as _map_login_error  # noqa: F401  (供 login 处调用)\r\n"
         + s)
    # 把 login 函数体里 `except Exception ... credentials_error/raise XXX401` 换成映射
    s2 = re.sub(r"except Exception[^:\n]*:\s*\n((\s+)(?:raise[^\n]*(?:401|credential| unauthorized)[^\n]*|\w+\([^)]*401[^)]*\))[^\n]*\n))",
                lambda m: "except Exception as _e:  # ★刀203 不洗 401\r\n"
                          + m.group(2) + "raise _map_login_error(_e)\r\n", s, flags=re.I)
    if s2 != s:
        wr(af, s2)
        log.append("     └─ auth.py 那声'登录失效'改成 500+logger.exception")
    else:
        wr(af, s)
        log.append("  ⚠ auth.py 的 except 没自动匹配上 —— 手动把 login 的 except Exception 体换成 raise _map_login_error(e)")

# ── 5. User.last_login_at (缺就加列, 建表时补) ──
uf = BE / "src" / "models" / "user.py"
s = rd(uf)
if uf.is_file() and "last_login_at" not in s:
    bak_only(uf)
    m = re.search(r"^(\s*)(updated_at\s*[:=][^\n]*)$", s, re.M)
    if m:
        s = s[:m.end()] + "\n" + m.group(1) + "last_login_at = mapped_column(DateTime, nullable=True)  # ★刀203" + s[m.end():]
        wr(uf, s)
        log.append("  ＋ User.last_login_at")
    else:
        log.append("  ⚠ user.py 没找着 updated_at 锚点, last_login_at 手动加")

print("接线完成 (" + ST + "):")
print("\n".join(log) or "  (啥都没动)")
