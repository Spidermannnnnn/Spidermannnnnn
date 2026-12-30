# -*- coding: utf-8 -*-
"""★ 刀203/204: 门卫 —— 缺口3(import 干跑) + 七十三(BOM/is_file) + 七十四(Die 真停)
   用法:
     python scripts/guard.py            # ast 全树 + import src.main 干跑
     python scripts/guard.py --ast-only # 只 ast
   退出码非 0 就不许 Start-Process, 不许 Restart-Service, 一个字都不许往下印。
"""
from __future__ import annotations

import ast
import io
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve()
BACKEND = HERE.parents[1]
SRC = BACKEND / "src"
MAIN = BACKEND / "src" / "main.py"


def _read_py(p: pathlib.Path) -> str | None:
    """★ 七十三: 目录/读不动的一律跳过(models_pay\\__init__.py 那种目录别撞)
       ★ 七十一: BOM 剥掉再 parse"""
    try:
        if not p.is_file():          # ← 关键, 目录直接 False
            return None
        raw = p.read_bytes()
    except (PermissionError, OSError):
        return None
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")


def ast_sweep() -> tuple[list[tuple[str, int, str]], int, int]:
    bad: list[tuple[str, int, str]] = []
    nbom = nskip = 0
    files = list(SRC.rglob("*.py"))
    if MAIN.is_file():
        files.append(MAIN)
    for p in files:
        if not p.is_file():                       # ★ 双保险
            nskip += 1
            continue
        try:
            if p.read_bytes().startswith(b"\xef\xbb\xbf"):
                nbom += 1
        except OSError:
            nskip += 1
            continue
        s = _read_py(p)
        if s is None:
            nskip += 1
            continue
        try:
            ast.parse(s, filename=str(p))
        except SyntaxError as e:
            bad.append((str(p), e.lineno or 0, e.msg))
    return bad, nbom, nskip


def import_dry_run() -> tuple[bool, str]:
    """★ 缺口3: 起崽之前先把 main 整条 import 链走完。
       Artifact 那种名字断在这儿现形, 不用陪 10048 演三屏。"""
    sys.path.insert(0, str(BACKEND))
    try:
        import src.main  # noqa: F401
        return True, "import src.main 通了"
    except Exception as e:  # noqa
        import traceback
        tb = traceback.format_exc(limit=8)
        return False, tb


def main() -> int:
    ast_only = "--ast-only" in sys.argv
    bad, nbom, nskip = ast_sweep()
    if bad:
        print("  ✘✘ ast 崩了 " + str(len(bad)) + " 个:")
        for f, ln, msg in bad[:12]:
            print("     " + f.replace(str(BACKEND), "<be>") + ":" + str(ln) + "  " + msg)
        return 1
    print("  ✔ ast 全树过 (剥BOM " + str(nbom) + ", 跳非文件 " + str(nskip) + ")")

    if ast_only:
        return 0

    ok, msg = import_dry_run()
    if not ok:
        print("  ✘✘ import 链断了 —— 崽起不来, 别 Start-Process:")
        for line in msg.splitlines():
            print("     🔥 " + line.strip())
        return 2
    print("  ✔ " + msg + "  —— 这回崽起得来")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
