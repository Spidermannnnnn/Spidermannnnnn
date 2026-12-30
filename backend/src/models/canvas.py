import json

from sqlalchemy import Column, Integer, String, Text, Float
from src.db.database import Base
import datetime

class Canvas(Base):
    __tablename__ = "canvas"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200))
    content = Column(Text)
    flow_data = Column(Text, nullable=True) # 存储json nodes+edges
    bgm_id = Column(Integer, nullable=True)
    bgm_volume = Column(Float, default=0.18)
    user_id = Column(Integer)
    tenant_id = Column(Integer, nullable=True)
    created_at = Column(String, default=lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def _flow(self) -> dict:
        try:
            data = json.loads(self.flow_data or "{}")
            return data if isinstance(data, dict) else {}
        except (TypeError, ValueError):
            return {}

    @property
    def nodes(self) -> str:
        return json.dumps(self._flow().get("nodes", []), ensure_ascii=False)

    @nodes.setter
    def nodes(self, value) -> None:
        data = self._flow()
        data["nodes"] = json.loads(value) if isinstance(value, str) else value
        self.flow_data = json.dumps(data, ensure_ascii=False)

    @property
    def edges(self) -> str:
        return json.dumps(self._flow().get("edges", []), ensure_ascii=False)

    @edges.setter
    def edges(self, value) -> None:
        data = self._flow()
        data["edges"] = json.loads(value) if isinstance(value, str) else value
        self.flow_data = json.dumps(data, ensure_ascii=False)
