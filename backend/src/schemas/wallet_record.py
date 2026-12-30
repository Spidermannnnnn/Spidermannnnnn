from pydantic import BaseModel, ConfigDict
from datetime import datetime
from decimal import Decimal


class WalletRecordOut(BaseModel):
    id: int
    tenant_id: int
    user_id: int
    wallet_id: int
    amount: Decimal
    balance_after: Decimal
    type: str
    relate_order_no: str | None
    remark: str | None
    is_sandbox: bool | None = None
    created_at: datetime | None = None   # 库里存在 NULL 历史行，必须可空

    model_config = ConfigDict(from_attributes=True)
