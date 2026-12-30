# -*- coding: utf-8 -*-
"""★ 刀204: 配置单一真源 —— 缺口11(仨 .env 三国杀) + 缺口14(三件假货集中暴露)
   优先级: 进程环境变量 > backend/.env > 本文件默认值(默认值已是真值, 不是 postgres/5434 空碗)
   规矩: 别处一律 from src.core.config2 import settings, 不许再 os.getenv 散着捡
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent


def _load_dotenv(path: Path) -> dict[str, str]:
    d: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return d


# 仨 .env 按优先级叠: 根 .env 打底 → backend/.env 盖上去(真源只留这一份)
_env: dict[str, str] = {}
for _p in (REPO / ".env", BACKEND / ".env"):
    _env.update(_load_dotenv(_p))


def _get(key: str, default: str | None = None) -> str | None:
    return os.environ.get(key) or _env.get(key) or default


@dataclass
class Settings:
    # ── DB: 默认值摁成你真机那套, 空碗也别再拿 postgres 撞 5434 ──
    DB_HOST: str = field(default_factory=lambda: _get("DB_HOST", "127.0.0.1") or "127.0.0.1")
    DB_PORT: str = field(default_factory=lambda: _get("DB_PORT", "5434") or "5434")
    DB_USER: str = field(default_factory=lambda: _get("DB_USER", "drama_app") or "drama_app")
    DB_PASS: str = field(default_factory=lambda: _get("DB_PASS", "drama_app") or "drama_app")
    DB_NAME: str = field(default_factory=lambda: _get("DB_NAME", "dh_saas") or "dh_saas")

    # ── 服务 ──
    API_HOST: str = field(default_factory=lambda: _get("API_HOST", "127.0.0.1") or "127.0.0.1")
    API_PORT: int = field(default_factory=lambda: int(_get("API_PORT", "8100") or "8100"))
    DEV_TOKEN: str = field(default_factory=lambda: _get("DEV_TOKEN", "dev-local-please-change") or "dev-local-please-change")

    # ── 多租户: 真身就是 integer 0, 别再当 varchar 切 ──
    DEFAULT_TENANT_ID: int = field(default_factory=lambda: int(_get("DEFAULT_TENANT_ID", "0") or "0"))

    # ── 缺口14: 三件假货集中在这儿, 上线前挨个摁真 ──
    ARK_BASE_URL: str = field(default_factory=lambda: _get("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3") or "")
    ARK_API_KEY: str | None = field(default_factory=lambda: _get("ARK_API_KEY"))
    PAY_PROVIDER: str = field(default_factory=lambda: _get("PAY_PROVIDER", "mock") or "mock")   # mock|sandbox|alipay
    PAY_NOTIFY_URL: str | None = field(default_factory=lambda: _get("PAY_NOTIFY_URL"))
    RECHARGE_MAX: int = field(default_factory=lambda: int(_get("RECHARGE_MAX", "50000") or "50000"))

    # ── 出片 ──
    OUTPUT_ROOT: Path = field(default_factory=lambda: Path(_get("OUTPUT_DIR", str(BACKEND / "output_drama")) or (BACKEND / "output_drama")))
    FFMPEG_BIN: str = field(default_factory=lambda: _get("FFMPEG_BIN", "ffmpeg") or "ffmpeg")
    FFPROBE_BIN: str = field(default_factory=lambda: _get("FFPROBE_BIN", "ffprobe") or "ffprobe")
    ALLOW_PLACEHOLDER: bool = field(default_factory=lambda: (_get("ALLOW_PLACEHOLDER", "true") or "true").lower() in ("1", "true", "yes"))
    WELD_TIMEOUT_SEC: int = field(default_factory=lambda: int(_get("WELD_TIMEOUT_SEC", "600") or "600"))

    @property
    def DB_URL(self) -> str:
        return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASS}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    @property
    def fake_flags(self) -> dict[str, bool]:
        """★ 上线闸门: 这仨有一个是假的, /healthz 就把它吼出来"""
        return {
            "model_is_fake": (not self.ARK_API_KEY) or "example.com" in self.ARK_BASE_URL,
            "pay_is_fake": self.PAY_PROVIDER == "mock",
            "tenant_is_fake": self.DEFAULT_TENANT_ID == 0,
        }

    @property
    def production_ready(self) -> bool:
        return not any(self.fake_flags.values())

    def masked(self) -> dict:
        k = self.ARK_API_KEY
        return {
            "DB_URL": f"postgresql+asyncpg://{self.DB_USER}:****@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}",
            "PAY_PROVIDER": self.PAY_PROVIDER,
            "ARK_BASE_URL": self.ARK_BASE_URL,
            "ARK_API_KEY": (k[:4] + "****" + k[-4:]) if k and len(k) > 8 else (" SET" if k else " EMPTY"),
            "DEFAULT_TENANT_ID": self.DEFAULT_TENANT_ID,
            "RECHARGE_MAX": self.RECHARGE_MAX,
            "fake": self.fake_flags,
        }


settings = Settings()

__all__ = ["settings", "Settings", "BACKEND"]
