import pytest

from oscilon.domain.jobs import models as _models  # noqa: F401
from shared.database.session import create_all, reset_engine


@pytest.fixture(autouse=True)
def _reset_db_engine():
    reset_engine()
    yield
    reset_engine()


def make_sqlite_settings(tmp_path, **overrides):
    from shared.config import Settings

    db_path = tmp_path / "oscilon-test.db"
    settings = Settings(
        environment="test",
        animations_dir=tmp_path / "animations",
        database_url=f"sqlite:///{db_path}",
        langfuse_public_key="pk-test",
        langfuse_secret_key="sk-test",
        **overrides,
    )
    reset_engine()
    create_all(settings)
    return settings
