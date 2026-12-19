from collections.abc import Generator
from pathlib import Path
import os

import dotenv
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
dotenv.load_dotenv(ROOT_DIR / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT_DIR / 'control_panel.db'}")
# Heroku may provide `postgres://`; SQLAlchemy must use the bundled psycopg 3 driver.
if DATABASE_URL.startswith(("postgres://", "postgresql://")):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.split("://", 1)[1]

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    from backend import db_models  # noqa: F401

    if (
        os.getenv("APP_ENV", "development").lower() == "production"
        and os.getenv("AUTO_CREATE_SCHEMA", "0") != "1"
    ):
        return
    Base.metadata.create_all(bind=engine)
    upgrade_legacy_schema()


_ADDED_COLUMNS = {
    "booking_configs": {
        "time_constraint_ids": "TEXT",
        "place_mode": "VARCHAR(8) NOT NULL DEFAULT 'exact'",
    },
    "booking_jobs": {
        "time_constraint_ids": "TEXT",
        "place_mode": "VARCHAR(8) NOT NULL DEFAULT 'exact'",
        "candidates": "TEXT",
        "candidate_outcomes": "TEXT",
        "submission_count": "INTEGER NOT NULL DEFAULT 0",
    },
}


def upgrade_legacy_schema(bind=engine) -> None:
    """Bring development databases created before Alembic revisions up to date."""
    for table_name, added in _ADDED_COLUMNS.items():
        inspector = inspect(bind)
        if table_name not in inspector.get_table_names():
            continue
        columns = {column["name"] for column in inspector.get_columns(table_name)}
        missing = [(name, ddl) for name, ddl in added.items() if name not in columns]
        if not missing:
            continue
        with bind.begin() as connection:
            for name, ddl in missing:
                connection.exec_driver_sql(f'ALTER TABLE "{table_name}" ADD COLUMN "{name}" {ddl}')
    for table_name in ("booking_configs", "booking_jobs"):
        inspector = inspect(bind)
        if table_name not in inspector.get_table_names():
            continue
        columns = {column["name"] for column in inspector.get_columns(table_name)}
        if "monthly_ticket" not in columns:
            continue
        with bind.begin() as connection:
            connection.exec_driver_sql(
                f'ALTER TABLE "{table_name}" DROP COLUMN "monthly_ticket"'
            )


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
