import volcengine.visual as visual
from src.config import settings

ak = settings.VOLC_AK
sk = settings.VOLC_SK
region = "cn-north-1"

async def audit_text(content: str):
    service = visual.VisualService()
    service.set_ak(ak)
    service.set_sk(sk)
    params = {
        "Text": content,
        "Service": "text_antispam"
    }
    resp = service.text_antispam(params)
    return resp

async def audit_image(url: str):
    service = visual.VisualService()
    service.set_ak(ak)
    service.set_sk(sk)
    params = {"ImageUrl": url, "Service": "image_antispam"}
    return service.image_antispam(params)

async def submit_video_audit(video_url: str, callback_url: str):
    service = visual.VisualService()
    service.set_ak(ak)
    service.set_sk(sk)
    params = {
        "VideoUrl": video_url,
        "CallbackUrl": callback_url,
        "Service": "video_antispam"
    }
    return service.async_video_antispam(params)
