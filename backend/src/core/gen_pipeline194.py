# -*- coding: utf-8 -*-
"""刀196 · 路A续：把 _tone 正弦波换成真 TTS（edge-tts），兜底正弦。只动这一坨，对外签名 render() 不变。"""
import os, io, json, uuid, time, math, asyncio, subprocess, logging
from PIL import Image, ImageDraw, ImageFont

LOG = logging.getLogger("src.core.gen_pipeline194")
MEDIA = r"E:\Project\ai_drama_saas\storage\media"
FFMPEG = os.environ.get("AIDRAMA_FFMPEG", "ffmpeg")
W, H, FPS = 1280, 720, 24
CNY_PER_SEC = 0.12
FALLBACK_SEC = 3.0

# ★角色 -> 嗓门（zh-CN 三把，男旁白 / 男老板 / 女店员；改这儿就换人）
VOICE_MAP = {
    "narrator": os.environ.get("AIDRAMA_V_NARR", "zh-CN-YunxiNeural"),
    "boss":     os.environ.get("AIDRAMA_V_BOSS",  "zh-CN-YunjianNeural"),
    "girl":     os.environ.get("AIDRAMA_V_GIRL",  "zh-CN-XiaoxiaoNeural"),
    "default":  os.environ.get("AIDRAMA_V_DEF",   "zh-CN-YunxiNeural"),
}
_RATE   = os.environ.get("AIDRAMA_TTS_RATE", "+0%")     # 语速，想快就 "+15%"
_TTS_OK = {"v": None}   # None=没试过, True=能用, False=退化正弦

def _font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhl.ttc",
              r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\WenQuanYi Micro Hei.ttf"):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, sz)
            except Exception: pass
    return ImageFont.load_default()

def _card(text, role, idx, path, badge=""):
    im = Image.new("RGB", (W, H), (14, 16, 24)); d = ImageDraw.Draw(im)
    for y in range(0, H, 4): d.line([(0, y), (W, y)], fill=(20, 23, 34))
    d.rectangle([40, 40, W-40, H-40], outline=(90, 110, 160), width=3)
    f_tag, f_txt, f_no = _font(34), _font(52), _font(24)
    d.text((64, 70), f"SHOT {idx:02d}  ·  {role}  ·  {badge}", font=f_tag, fill=(120, 200, 255))
    lines, cur = [], ""
    for ch in str(text):
        if d.textlength(cur + ch, font=f_txt) > W - 160: lines.append(cur); cur = ch
        else: cur += ch
    lines.append(cur)
    y0 = H//2 - (len(lines)*66)//2
    for i, ln in enumerate(lines): d.text((80, y0 + i*66), ln, font=f_txt, fill=(240, 242, 250))
    d.text((64, H-80), "AIDrama · 刀196 真TTS(edge-tts) · 画面仍占位,接画面见路B", font=f_no, fill=(110,116,140))
    im.save(path)

# ─────── ★ 真嗓子 ───────
async def _tts_one(text, voice, out_wav):
    import edge_tts
    c = edge_tts.Communicate(text, voice, rate=_RATE)
    buf = io.BytesIO()
    async for chunk in c.stream(): buf.write(chunk)
    mp3 = out_wav + ".src.mp3"
    open(mp3, "wb").write(buf.getvalue())
    # mp3 -> wav 44100 单声道，ffmpeg 量长度最省事
    r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", mp3,
                        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", out_wav],
                       capture_output=True, text=True)
    if r.returncode != 0: raise RuntimeError("ffmpeg mp3->wav: " + (r.stderr or "")[-200:])
    return out_wav

def _tone(sec, path, freq):     # 兜底：真TTS歇菜了才用
    import wave, struct
    n = int(sec*44100); w = wave.open(str(path),"wb"); w.setnchannels(1); w.setframerate(44100); w.setsampwidth(2)
    for i in range(0, n, 1024):
        w.writeframes(b"".join(struct.pack("<h", int(9000*math.sin(2*math.pi*freq*(i+j)/44100)*(1-(i+j)/n*0.3))) for j in range(1024))[:max(0,(n-i)*2)])
    w.close(); return path

def _probe(path):
    for fp in ("ffprobe", os.path.join(os.path.dirname(FFMPEG or ""), "ffprobe.exe")):
        try:
            p = subprocess.run([fp,"-v","error","-show_entries","format=duration","-of","default=nk=1:nw=1",str(path)],
                               capture_output=True,text=True)
            v = float(p.stdout.strip())
            if v > 0: return v
        except Exception: pass
    return None

def _voice_for(role): return VOICE_MAP.get(str(role or "").lower(), VOICE_MAP["default"])

def synth_all(shots, d):
    """-> list of (wav_path, duration, badge)"""
    out = []
    # 先试一次能不能用，不行全程退化，别一句一炸
    if _TTS_OK["v"] is None:
        try:
            asyncio.run(_tts_one("自检", _voice_for("narrator"), os.path.join(d, "_probe.wav")))
            _TTS_OK["v"] = True; LOG.info("[刀196] ★edge-tts 可用，真嗓子上岗")
        except Exception as e:
            _TTS_OK["v"] = False; LOG.warning("[刀196] ★edge-tts 歇菜(%s) → 全程退化正弦，链路照跑", repr(e)[:120])
    for i, s in enumerate(shots, 1):
        txt = str(s.get("text") or "").strip() or "…"
        role = str(s.get("role") or "narrator")
        wav = os.path.join(d, f"v{i:02d}.wav")
        if _TTS_OK["v"]:
            try:
                asyncio.run(_tts_one(txt, _voice_for(role), wav))
                dur = _probe(wav) or FALLBACK_SEC
                out.append((wav, dur, _voice_for(role).replace("zh-CN-",""))); continue
            except Exception as e:
                LOG.error("[刀196] 第%d句TTS炸，这句退化: %r", i, repr(e)[:120])
        _tone(FALLBACK_SEC, wav, 220.0 + 55.0*i)
        out.append((wav, FALLBACK_SEC, "sine-fallback"))
    return out

def render(job_id, payload, workdir=MEDIA):
    t0 = time.time(); os.makedirs(workdir, exist_ok=True)
    shots = [s for s in (payload.get("shots") or []) if (s.get("text") or "").strip()] or [{"role":"narrator","text":"untitled"}]
    tag = f"{str(job_id)[:8]}_{uuid.uuid4().hex[:6]}"
    d = os.path.join(workdir, tag); os.makedirs(d, exist_ok=True)

    voices = synth_all(shots, d)                      # ★先出声，再按声音长度配画面
    lst = open(os.path.join(d,"list.txt"),"w",encoding="utf-8")
    total = 0.0
    for i, (s, (wav, dur, badge)) in enumerate(zip(shots, voices), 1):
        png = os.path.join(d, f"shot{i:02d}.png"); seg = os.path.join(d, f"seg{i:02d}.mp4")
        _card(s.get("text"), s.get("role"), i, png, badge)
        # ★画面长度 = 音频长度（掐掉 -shortest 的赌博，显式 -t dur）
        cmd = [FFMPEG,"-y","-loglevel","error","-loop","1","-i",png,"-i",wav,
               "-t", f"{dur:.3f}", "-vf", f"fps={FPS},format=yuv420p",
               "-c:v","libx264","-preset","ultrafast","-tune","stillimage",
               "-c:a","aac","-b:a","96k","-ar","44100","-ac","2", seg]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            LOG.error("[刀196] 段%d炸: %s", i, (r.stderr or "")[-250:])
            subprocess.run([FFMPEG,"-y","-loglevel","error","-loop","1","-i",png,"-t",f"{dur:.3f}",
                            "-vf",f"fps={FPS},format=yuv420p","-c:v","libx264","-preset","ultrafast",seg],capture_output=True)
        lst.write("file '%s'\n" % seg.replace("\\","/")); total += dur
    lst.close()

    out = os.path.join(d, "drama_ep01.mp4")
    r = subprocess.run([FFMPEG,"-y","-loglevel","error","-f","concat","-safe","0",
                        "-i",os.path.join(d,"list.txt"),"-c","copy",out],capture_output=True,text=True)
    if r.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) < 1024:
        LOG.error("[刀196] concat炸，取第一段: %s", (r.stderr or "")[-250:]); out = os.path.join(d,"seg01.mp4")

    dur = _probe(out) or round(total, 2)
    cost = round(dur * CNY_PER_SEC, 4)
    return {"url": "/media/"+tag+"/drama_ep01.mp4", "abs": out, "duration": round(dur,2),
            "shots": len(shots), "cost_cny": cost,
            "provider": ("edge_tts" if _TTS_OK["v"] else "sine_fallback") + "+ffmpeg196",
            "voices": [b for _,_,b in voices], "took": round(time.time()-t0,2),
            "size_mb": round(os.path.getsize(out)/1048576,3) if os.path.exists(out) else 0.0,
            "msg": "刀196 真TTS占位成片（人声真的，画面还是字幕卡）"}

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
    print(json.dumps(render("selftest196", {"title":"t","episode":1,"shots":[
        {"role":"narrator","text":"凌晨一点，光谷。"},
        {"role":"boss","text":"坐吧，锅还开着。"},
        {"role":"girl","text":"第七版了，你们几点打烊？"}]}), ensure_ascii=False, indent=1))
