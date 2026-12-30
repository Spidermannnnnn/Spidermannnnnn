"""Database compatibility facade.

Keep legacy imports working while sharing the same engine and session
factory used by the rest of the application.
"""

from src.db.database import AsyncSessionLocal, Base, engine, get_db

__all__ = ["AsyncSessionLocal", "Base", "engine", "get_db"]