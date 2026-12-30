# -*- coding: utf-8 -*-
import os, subprocess, json, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT   = os.path.join(ROOT, "output_drama", "ep01")
ASSET = os.path.join(ROOT, "assets", "shots")
TMP   = os.path.join(OUT, "shots")
os.makedirs(TMP, exist_ok=True)
W, H = 1080, 1920
TITLE = "water_tower"
CN = ["\u628a\u6700\u540e\u4e00\u70b9\u6c34\uff0c\u7f1d\u8fdb\u8863\u91cc\u3002",
      "\u5730\u88c2\u4e86\uff0c\u4eba\u8fd8\u6ca1\u6563\u3002",
      "\u6c34\u5854\u8fd8\u7acb\u7740\uff0c\u5c31\u8fd8\u80fd\u558a\u4e00\u55d3\u5b50\u3002",
      "\u961f\u4f0d\u5f80\u660f\u5149\u91cc\u8d70\uff0c\u6ca1\u4e00\u4e2a\u56de\u56de\u5934\u3002",
      "\u522b\u7ffb\u5feb\u4e86\uff0c\u5149\u53ea\u7167\u8fd9\u4e00\u9875\u3002",
      "\u5b57\u8fd8\u5728\uff0c\u6c34\u8fd8\u5269\u534a\u74f6\u3002"]
WHO = ["narrator","narrator","boss","narrator","girl","narrator"]

def log(m): print("  " + m, flush=True)

def ff(c):
    r = subprocess.run(c, capture_output=True, text=True)
    if r.returncode != 0 and r.stderr:
        log("  ! ffmpeg: " + r.stderr.strip().splitlines()[-1][:130])
    return r.returncode == 0

def pick(i):
    n = "s%02d" % i
    for e in ("mp4", "png", "jpg", "jpeg", "webp"):
        p = os.path.join(ASSET, n + "." + e)
        if os.path.exists(p) and os.path.getsize(p) > 2048:
            return p, ("REAL_VIDEO" if e == "mp4" else "REAL_IMAGE")
    raise RuntimeError("MISSING shot " + n + " -> grab frames first")

def tts(text, wav, who="narrator"):
    ps = ("Add-Type -AssemblyName System.Speech; "
          "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$w = @($s.GetInstalledVoices() | %% { $_.VoiceInfo.Name }); "
          "$p = $w | Where-Object { $_ -match 'Huihui|Yaoyao|Kangkang|Chinese' } | Select-Object -First 1; "
          "if ($p) { $s.SelectVoice($p) }; $s.Rate = -1; $s.Volume = 100; "
          "$s.SetOutputToWaveFile('%s'); $s.Speak('%s'); $s.Dispose(); "
          "if ($p) { Write-Output ('VOICE:' + $p) }") % (wav.replace("'", "''"), text.replace("'", "''"))
    try:
        import asyncio, edge_tts
        _v = {"boss": "zh-CN-YunxiNeural", "girl": "zh-CN-XiaoxiaoNeural"}.get(who, "zh-CN-YunyangNeural")
        asyncio.run(edge_tts.Communicate(text, _v, rate="-5%").save(wav))
        if os.path.exists(wav) and os.path.getsize(wav) > 2048:
            log("  voice=edge:%s" % _v); return True
        log("  ! edge-tts 空文件，掉 System.Speech")
    except Exception as _e:
        log("  ! edge-tts 不通(%s) -> 掉 System.Speech" % type(_e).__name__)
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True)
        return True
    except Exception as e:
        log("  ! no voice -> silence (no buzz) [" + type(e).__name__ + "]")
        ff(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
            "-i", "anullsrc=r=44100:cl=stereo", "-t", "3", wav])
        return False

def dur(w):
    try:
        return max(2.0, float(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", w], capture_output=True, text=True).stdout.strip()) + 0.4)
    except Exception:
        return 3.0

def main():
    t0 = time.time(); segs = []
    print("\n=== %s | 6shot %dx%d | v6 | card=DEAD buzz=DEAD ===" % (TITLE, W, H))
    for i in range(1, 7):
        media, tag = pick(i)
        wav = os.path.join(TMP, "v%02d.wav" % i)
        seg = os.path.join(TMP, "seg%02d.mp4" % i)
        tts(CN[i - 1], wav, WHO[i - 1])
        d = dur(wav)
        vf = "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1" % (W, H, W, H)
        common = ["-i", wav, "-t", "%.2f" % d, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
                  "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                  "-ar", "44100", "-ac", "2", "-map", "0:v", "-map", "1:a", "-shortest", seg]
        if tag == "REAL_VIDEO":
            c = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", media] + common
        else:
            c = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", media, "-r", "24"] + common
        if not ff(c):
            raise RuntimeError("seg %d fail" % i)
        segs.append(seg)
        log("shot%d/6 [%-9s] %%.2fs pic=%s  (%.1fs)" % (i, WHO[i-1], tag, time.time() - t0) if False else
            "shot%d/6 [%-9s] %.2fs pic=%s  (%.1fs)" % (i, WHO[i-1], d, tag, time.time() - t0))
    lst = os.path.join(TMP, "list.txt")
    open(lst, "w", encoding="utf-8").write("".join("file '%s'\n" % s.replace("\\", "/") for s in segs))
    fin = os.path.join(OUT, "drama_ep01.mp4")
    if not ff(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
               "-c", "copy", "-movflags", "+faststart", fin]):
        ff(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", fin])
    tot = sum(dur(s) for s in segs)
    sz = os.path.getsize(fin) / 1048576.0 if os.path.exists(fin) else -1.0
    print("=== OUTPUT %s\n    %.2fs  %.1fMB  ok %d/6  (%.1fs)\n" % (fin, tot, sz, len(segs), time.time() - t0))
    json.dump({"title": TITLE, "shots_ok": "%d/6" % len(segs), "total_sec": tot,
               "cost_cny": 0.0, "final": fin},
              open(os.path.join(OUT, "billing_record.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

main()