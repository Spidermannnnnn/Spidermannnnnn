import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from sqlalchemy.engine import make_url

from src.core.settings import Settings
from src.core.database import engine as core_engine
from src.db.database import engine
from src.db.session import engine as session_engine


class DatabaseSettingsTests(unittest.TestCase):
    def test_database_modules_share_the_async_engine(self):
        self.assertIs(core_engine, engine)
        self.assertIs(session_engine, engine)

    def test_postgresql_url_uses_async_driver(self):
        settings = Settings(
            _env_file=None,
            DATABASE_URL="postgresql://user:pass@localhost/drama",
        )

        self.assertEqual(
            make_url(settings.DATABASE_URL).drivername,
            "postgresql+asyncpg",
        )

    def test_legacy_database_fields_encode_password(self):
        password = "p@ss /?#"
        with patch.dict("os.environ", {}, clear=True):
            settings = Settings(
                _env_file=None,
                DB_DRIVER="postgresql",
                DB_HOST="localhost",
                DB_PORT=5432,
                DB_USER="user",
                DB_PASS=password,
                DB_NAME="drama",
            )

        url = make_url(settings.DATABASE_URL)
        self.assertEqual(url.drivername, "postgresql+asyncpg")
        self.assertEqual(url.password, password)
        self.assertNotIn(password, repr(settings))


if __name__ == "__main__":
    unittest.main()
