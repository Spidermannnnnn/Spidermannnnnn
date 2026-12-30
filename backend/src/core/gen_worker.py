# ---- 刀195_real_stub_pipeline : 路A 把 stub produced 换成真ffmpeg占位管线 ----
import sys as _sys195, os as _os195
_sys195.path.insert(0, _os195.path.dirname(_os195.path.abspath(__file__)))
try:
    from src.core.gen_pipeline194 import render as _render195
except Exception:
    try:
        from gen_pipeline194 import render as _render195
    except Exception as _e195:
        _render195 = None
        import logging as _l195; _l195.getLogger('src.core.gen_worker').error('[刀195] 管线import炸: %r', _e195)

# ---- 刀221 : 补回 main.py:323 点名的入口（刀195 把焊没了）----
import threading as _t221
_GW221 = {"t": None, "stop": False}

def _loop221():
    import time, logging as _l
    _l.getLogger("src.core.gen_worker").info("[刀221] gen_worker 空转心跳起（真管线在 prod_shot_task，这儿不抢活）")
    while not _GW221["stop"]:
        time.sleep(5)

def start_gen_worker():
    if _GW221["t"] and _GW221["t"].is_alive():
        return _GW221["t"]
    _GW221["stop"] = False
    _t = _t221.Thread(target=_loop221, name="gen_worker_221", daemon=True)
    _t.start(); _GW221["t"] = _t
    return _t

def stop_gen_worker():
    _GW221["stop"] = True
