from sqlalchemy.ext.asyncio import AsyncSession

class CRUDBase:
    def __init__(self, model):
        self.model = model
