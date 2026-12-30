import os, asyncio
from pathlib import Path

FFMPEG = r'C:\Users\HP\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe'
MEDIA  = Path(r'E:\Project\ai_drama_saas\backend\media'); MEDIA.mkdir(exist_ok=True)
# MINIO_PUBLIC_BASE="/storage"  ->  真身落在 .data\minio (config.py:108)
STORAGE_REAL = Path(r'E:\Project\ai_drama_saas\.data\minio')
UPLOAD_REAL  = Path(r'E:\Project\ai_drama_saas\backend\uploads')


def _resolve(p):
    if not p:
        return None
    s = str(p).strip().replace("\\", "/")
    cand = None
    if s.startswith("/storage/"):
        cand = STORAGE_REAL / s[len("/storage/"):].replace("/", os.sep)
    elif s.startswith("/uploads/"):
        cand = UPLOAD_REAL / s[len("/uploads/"):].replace("/", os.sep)
    else:
        cand = Path(s)
    try:
        return str(cand) if (cand and cand.is_file() and cand.stat().st_size > 1024) else None
    except OSError:
        return None



ASSETS_POOL = sorted([str(p) for p in Path(r"E:\Project\ai_drama_saas\assets").rglob("*.png")
                      if p.is_file() and p.stat().st_size > 10240])


def _pick_asset(idx):
    """MinIO 没真图时, 从 assets 探针图里轮一张顶上(只为把管子跑通)"""
    if not ASSETS_POOL:
        return None
    return ASSETS_POOL[idx % len(ASSETS_POOL)]

def _card(text, sub, out_png, w=720, h=1280):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (w, h), (14, 14, 20)); d = ImageDraw.Draw(im)
    try:
        f1 = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 52)
        f2 = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 30)
    except Exception:
        f1 = f2 = ImageFont.load_default()
    d.text((40, h // 2 - 100), str(sub), font=f2, fill=(120, 120, 140))
    line, y = "", h // 2
    for ch in str(text or " "):
        if d.textlength(line + ch, font=f1) > w - 80:
            d.text((40, y), line, font=f1, fill=(240, 240, 245)); y += 76; line = ""
        line += ch
    if line: d.text((40, y), line, font=f1, fill=(240, 240, 245))
    im.save(out_png); return out_png


async def concat_prod_shots(rows, out_name, fps=24):
    """多 -i + concat 滤镜版: Windows 盘符不进清单文件, 躲开 demuxer 的 Permission denied"""
    out = MEDIA / out_name
    cards, inputs, durs = [], [], []
    try:
        for i, r in enumerate(rows, 1):
            src = _resolve(r.get("output_url")) or _resolve(r.get("keyframe_url")) or _pick_asset(i - 1)
            if not src:
                src = _card(r.get("dialogue") or r.get("prompt") or ("shot %d" % i),
                            "EP%s / SH%s / #%s" % (r.get("episode", "?"), r.get("seq", i), r.get("id")),
                            str(MEDIA / (out_name + "_%d.png" % i)),
                            int(r.get("render_w") or 720), int(r.get("render_h") or 1280))
                cards.append(i)
            inputs += ["-i", src]                       # ← 盘符在这儿, 是 argv, 不进文本文件
            durs.append(max(float(r.get("duration_sec") or 3.0), 0.4))

        w = int(rows[0].get("render_w") or 720); h = int(rows[0].get("render_h") or 1280)
        n = len(inputs) // 2
        # 每条流: 定住时长 + 统一 SAR/尺寸, 再 concat=n 段
        fc = "".join(
            "[%d:v]scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,"
            "setsar=1,format=yuv420p,loop=loop=-1:size=1:start=0,trim=duration=%.3f,fps=%d,setpts=PTS-STARTPTS[v%d];"
            % (i, w, h, w, h, durs[i], fps, i)
            for i in range(n))
        fc += "".join("[v%d]" % i for i in range(n)) + "concat=n=%d:v=1:a=0[outv]" % n
        cmd = [FFMPEG, "-y"] + inputs + [
            "-filter_complex", fc, "-map", "[outv]",
            "-c:v", "libx264", "-preset", "veryfast", "-r", str(fps),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
        p = await asyncio.create_subprocess_exec(*cmd,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        _, err = await p.communicate()
        if p.returncode != 0:
            raise RuntimeError("ffmpeg rc=%s :: %s" % (p.returncode, err.decode("utf-8", "ignore")[-600:]))
        return str(out), cards
    finally:
        for c in cards:
            pass  # 占位卡留着好查, 不删