from PIL import Image, ImageDraw, ImageFont
import io
from src.services.minio_service import upload_bytes

async def make_share_poster(drama_title: str, invite_code: str, qrcode_bin: bytes):
    base = Image.new("RGB", (750, 1334), "#111111")
    draw = ImageDraw.Draw(base)
    try:
        ft = ImageFont.truetype("simhei.ttf", 36)
    except Exception:
        ft = ImageFont.load_default()
    draw.text((60, 120), drama_title, font=ft, fill="#ffffff")
    draw.text((60, 180), f"邀请码：{invite_code}", font=ft, fill="#ffd700")
    qr = Image.open(io.BytesIO(qrcode_bin)).resize((420,420))
    base.paste(qr, (165, 400))
    buf = io.BytesIO()
    base.save(buf, format="JPEG", quality=85)
    buf.seek(0)
    url = await upload_bytes(f"poster/{invite_code}.jpg", buf.read(), "image/jpeg")
    return url
