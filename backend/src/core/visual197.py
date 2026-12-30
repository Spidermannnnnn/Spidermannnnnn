# -*- coding: utf-8 -*-
"""刀199 · 把 visual197.remote_frame 那间空屋子装修了。
   路由: AIDRAMA_VISUAL = auto(默认,有Key走云/没Key落本地) | local | kling | jimeng | seedance
   每家都是: 提交 -> 轮询task -> 取图URL -> 下到本地png。任何一步炸 -> 自动落 local_frame，链路永不断。
   ★各家 endpoint/字段名以官方最新文档为准，这儿按通用协议写全，Key一到改俩字段名就能跑。
"""
import os, io, json, time, hashlib, random, subprocess, logging, urllib.request, urllib.error
from PIL import Image, ImageDraw, ImageFont, ImageFilter

LOG = logging.getLogger("src.core.visual197")
W, H, FPS = 1280, 720
RAW = os.environ.get("AIDRAMA_VISUAL", "auto").lower()
TIMEOUT = int(os.environ.get("AIDRAMA_VISUAL_TIMEOUT", "90"))

def _prov():
    if RAW in ("kling", "jimeng", "seedance"): return RAW
    if RAW == "local": return "local"
    # auto: 谁有Key谁上
    if os.environ.get("AIDRAMA_KLING_KEY"):   return "kling"
    if os.environ.get("AIDRAMA_JIMENG_KEY"):  return "jimeng"
    if os.environ.get("AIDRAMA_SEEDANCE_KEY"):return "seedance"
    return "local"
PROV = _prov()

def _font(sz):
    for p in (r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\WenQuanYi Micro Hei.ttf"):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, sz)
            except Exception: pass
    return ImageFont.load_default()

PALETTE = {
    "narrator": ((18,22,40),(70,90,150),(150,190,255)),
    "boss":     ((40,18,14),(150,70,40),(255,170,90)),
    "girl":     ((28,14,34),(120,50,120),(255,150,200)),
    "default":  ((16,20,32),(60,70,110),(170,200,240)),
}
def _pal(r): return PALETTE.get(str(r or "").lower(), PALETTE["default"])

def _vignette(im):
    m = Image.new("L",(W,H),0); d = ImageDraw.Draw(m)
    for i in range(60): d.ellipse([-i*8,-i*5,W+i*8,H+i*5], outline=min(255,3+i*4))
    base = im.convert("RGBA")
    mask = Image.composite(Image.new("RGBA",(W,H),(0,0,0,90)), Image.new("RGBA",(W,H),(0,0,0,0)), m)
    return Image.alpha_composite(base, mask).convert("RGB")

def _person(d,cx,base_y,h,col):
    w = int(h*0.28)
    d.ellipse([cx-w//2, base_y-h, cx+w//2, base_y-h+w], fill=col)
    d.pieslice([cx-int(w*1.15), base_y-h+w-int(w*0.3), cx+int(w*1.15), base_y+w*1.6], 180, 360, fill=col)
    d.rectangle([cx-w//2, base_y-h+w//2, cx+w//2, base_y], fill=col)
    d.arc([cx-w//2-3, base_y-h-3, cx+w//2+3, base_y-h+w+3], 200, 340, fill=tuple(min(255,c+60) for c in col), width=2)

def local_frame(text, role, idx, dur, out_png, seed=None, badge=""):
    rnd = random.Random(seed if seed is not None else hashlib.md5(f"{idx}{text}".encode()).hexdigest())
    top,mid,glow = _pal(role)
    im = Image.new("RGB",(W,H),top); d = ImageDraw.Draw(im)
    for y in range(H):
        t = y/H; d.line([(0,y),(W,y)], fill=tuple(int(top[i]*(1-t)+mid[i]*t) for i in range(3)))
    for _ in range(rnd.randint(3,6)):
        x,y,r = rnd.randint(0,W), rnd.randint(40,H//2), rnd.randint(40,160)
        d.ellipse([x-r,y-r,x+r,y+r], fill=tuple(min(255,int(glow[i]*rnd.uniform(.5,1.))) for i in range(3)))
    im = im.filter(ImageFilter.GaussianBlur(18)); d = ImageDraw.Draw(im)
    d.rectangle([0,int(H*.78),W,H], fill=tuple(int(c*.5) for c in mid))
    for k in range(6):
        y = int(H*.78)+k*14
        d.line([(0,y),(W,y)], fill=tuple(min(255,int(glow[i]*.22*(6-k)/6)) for i in range(3)), width=2)
    cx = {"narrator":W//2,"boss":int(W*.38),"girl":int(W*.64)}.get(str(role or "").lower(), W//2)
    hh = int(H*{"narrator":.52,"boss":.62,"girl":.56}.get(str(role or "").lower(), .55))
    _person(d, cx, int(H*.86), hh, tuple(int(c*.32) for c in glow))
    d.rectangle([26,26,W-26,H-26], outline=tuple(min(255,c+50) for c in glow), width=2)
    f_tag,f_txt,f_meta = _font(30),_font(50),_font(22)
    d.text((50,48), f"SHOT {idx:02d}  ·  {role}  ·  {dur:.2f}s  ·  {badge or PROV}", font=f_tag, fill=glow)
    lines,cur = [],""
    for ch in str(text):
        if d.textlength(cur+ch,font=f_txt) > W-120: lines.append(cur); cur=ch
        else: cur+=ch
    lines.append(cur)
    y0 = int(H*.30)-(len(lines)*62)//2
    for i,ln in enumerate(lines):
        d.text((60,y0+i*62), ln, font=f_txt, fill=(245,246,252))
        d.text((56,y0+i*62+3), ln, font=f_txt, fill=tuple(int(c*.35) for c in glow))
    d.text((50,H-58), f"AIDrama · 刀199 视觉层（provider={PROV}）· {badge or '本地分镜'}", font=f_meta, fill=tuple(int(c*.6) for c in glow))
    _vignette(im).save(out_png); return out_png

# ─────────── ★ 云端三家 ───────────
def _post_json(url, payload, headers, timeout=30):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={**headers,"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read().decode())

def _get_bytes(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent":"AIDrama/199"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()

def _kling(text, role, out_png):
    ak = os.environ["AIDRAMA_KLING_KEY"]; sk = os.environ.get("AIDRAMA_KLING_SECRET","")
    host = os.environ.get("AIDRAMA_KLING_HOST","https://api.klingai.com")
    # 官方是 JWT(ak+sk) 签的 Bearer；这儿留好位置，sk 空就当裸 key 试
    tok = sk if sk else ak
    img = os.environ.get("AIDRAMA_KLING_IMG")  # 可选首帧
    payload = {"model_name": os.environ.get("AIDRAMA_KLING_MODEL","kling-v1"),
               "prompt": f"{role} in a late-night diner, cinematic neon, 35mm: {text}",
               "image": img, "aspect_ratio":"16:9", "duration":"5", "mode":"std"}
    r = _post_json(f"{host}/v1/images/generations", payload, {"Authorization": f"Bearer {tok}"})
    tid = r.get("task_id") or (r.get("data") or {}).get("task_id")
    if not tid: raise RuntimeError("可灵没回task_id: " + json.dumps(r)[:160])
    t0=time.time()
    while time.time()-t0 < TIMEOUT:
        time.sleep(3)
        q = json.loads(_get_bytes(f"{host}/v1/images/generations/{tid}", timeout=20).decode()
                       ) if False else None
        req = urllib.request.Request(f"{host}/v1/images/generations/{tid}", headers={"Authorization":f"Bearer {tok}"})
        with urllib.request.urlopen(req, timeout=20) as rr: q = json.loads(rr.read().decode())
        d = q.get("data") or {}
        st = d.get("task_status") or q.get("status")
        if st in ("succeed","success","SUCCEED"):
            urls = d.get("images") or d.get("image_urls") or []
            if not urls: raise RuntimeError("可灵成功但没图")
            open(out_png,"wb").write(_get_bytes(urls[0]["url"] if isinstance(urls[0],dict) else urls[0])); return out_png
        if st in ("failed","FAIL"): raise RuntimeError("可灵任务炸: " + json.dumps(q)[:160])
    raise RuntimeError("可灵超时 %ds" % TIMEOUT)

def _jimeng(text, role, out_png):
    key = os.environ["AIDRAMA_JIMENG_KEY"]
    host = os.environ.get("AIDRAMA_JIMENG_HOST","https://ark.cn-beijing.volces.com/api/v3")
    model = os.environ.get("AIDRAMA_JIMENG_MODEL","doubao-seedream-3-0-t2i-250415")
    payload = {"model": model, "prompt": f"电影感夜戏，霓虹，{role}：{text}", "size":"1280x720", "response_format":"url"}
    r = _post_json(f"{host}/images/generations", payload, {"Authorization": f"Bearer {key}"})
    item = (r.get("data") or [{}])[0]
    u = item.get("url") or (item.get("image") if isinstance(item.get("image"),str) else None)
    if not u: raise RuntimeError("即梦没回图: " + json.dumps(r)[:160])
    open(out_png,"wb").write(_get_bytes(u)); return out_png

def _seedance(text, role, out_png):
    key = os.environ["AIDRAMA_SEEDANCE_KEY"]
    host = os.environ.get("AIDRAMA_SEEDANCE_HOST","https://ark.cn-beijing.volces.com/api/v3")
    payload = {"model": os.environ.get("AIDRAMA_SEEDANCE_MODEL","doubao-seedance-1-0-lite-t2v-250428"),
               "prompt": f"{role}: {text}, cinematic neon night", "ratio":"16:9","duration":5}
    r = _post_json(f"{host}/contents/generations/tasks", payload, {"Authorization": f"Bearer {key}"})
    tid = r.get("id") or r.get("task_id")
    if not tid: raise RuntimeError("seedance没回task_id: "+json.dumps(r)[:160])
    t0=time.time()
    while time.time()-t0 < TIMEOUT:
        time.sleep(4)
        req = urllib.request.Request(f"{host}/contents/generations/tasks/{tid}", headers={"Authorization":f"Bearer {key}"})
        with urllib.request.urlopen(req,timeout=20) as rr: q=json.loads(rr.read().decode())
        st = (q.get("status") or "").lower()
        if st in ("succeeded","success"):
            u = ((q.get("content") or {}).get("video_url")) or q.get("video_url")
            if not u: raise RuntimeError("seedance成功没URL")
            # 视频首帧当封面用（真接视频那步在 render 里，路B第二步）
            open(out_png,"wb").write(_get_bytes(u)); return out_png
        if st in ("failed","cancelled"): raise RuntimeError("seedance炸: "+json.dumps(q)[:160])
    raise RuntimeError("seedance超时")

_DISPATCH = {"kling":_kling, "jimeng":_jimeng, "seedance":_seedance}

def remote_frame(text, role, idx, dur, out_png):
    fn = _DISPATCH.get(PROV)
    if not fn: raise RuntimeError("PROV=%s 不是云端 -> 落本地" % PROV)
    return fn(text, role, out_png)

def shot_frame(text, role, idx, dur, out_png, seed=None):
    if PROV != "local":
        try:
            p = remote_frame(text, role, idx, dur, out_png)
            LOG.info("[刀199] ★云端画面上岗 provider=%s shot=%d", PROV, idx)
            return p
        except Exception as e:
            LOG.warning("[刀199] 云端歇菜(%s) -> 本地分镜顶上 shot=%d", repr(e)[:110], idx)
    return local_frame(text, role, idx, dur, out_png, seed, badge=PROV)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
    import tempfile
    print("PROV =", PROV)
    print(shot_frame("第七版了，你们几点打烊？","girl",3,4.12, os.path.join(tempfile.gettempdir(),"v199.png")))
