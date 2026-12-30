"""团队共享素材库 + 成员协同 单测。"""
import pytest
from fastapi import HTTPException

from src.models.production import ProdAsset
from src.routers.production import _asset_dict
from src.routers import canvas_member as cm


def test_asset_dict_exposes_owner_and_shared():
    a = ProdAsset(tenant_id=1, owner_id=42, shared=True, seed="s1")
    d = _asset_dict(a)
    assert d["owner_id"] == 42
    assert d["shared"] is True


@pytest.mark.parametrize("role,allowed", [
    ("owner", True), ("editor", True), ("viewer", False), (None, False),
])
def test_ensure_write_role(role, allowed):
    member = None if role is None else type("M", (), {"role": role})()
    if allowed:
        cm._ensure_write(member)
    else:
        with pytest.raises(HTTPException) as ei:
            cm._ensure_write(member)
        assert ei.value.status_code == 403


def test_role_set():
    assert cm.ROLES == {"owner", "editor", "viewer"}
    assert cm.WRITE_ROLES == {"owner", "editor"}
    assert "root" not in cm.ROLES
