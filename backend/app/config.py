from os import getenv
from pathlib import Path


def database_url() -> str:
    database_path = Path(getenv("VALUATION_DB_PATH", "backend/data/valuation.db"))
    return f"sqlite:///{database_path.as_posix()}"
