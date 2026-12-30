"""统一配置入口：core.settings 直接复用 src.config.settings，避免两份配置不一致"""
from src.config import Settings, settings  # noqa: F401

__all__ = ["Settings", "settings"]
