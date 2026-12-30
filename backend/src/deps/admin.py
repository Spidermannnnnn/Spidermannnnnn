from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from src.settings import settings

security = HTTPBearer()

async def get_admin(cred: HTTPAuthorizationCredentials = Depends(security)):
    if cred.credentials != settings.ADMIN_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="不是管理员，无权操作兑换码后台"
        )
    return cred.credentials
