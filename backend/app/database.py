import os
from pathlib import Path
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "bymap.db"
DATABASE_URL = os.getenv("BYMAP_DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_feedback_columns() -> None:
    """Add multilingual feedback fields to an existing local feedback table."""
    table = "derja_feedback_example"
    inspector = inspect(engine)
    if not inspector.has_table(table):
        return
    existing = {column["name"] for column in inspector.get_columns(table)}
    additions = {
        "generated_fr": "TEXT",
        "corrected_fr": "TEXT",
        "generated_ar": "TEXT",
        "corrected_ar": "TEXT",
    }
    with engine.begin() as connection:
        for name, sql_type in additions.items():
            if name not in existing:
                connection.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"
                )


def ensure_rule_application_columns() -> None:
    """Add Phase 5 analytics metadata to pre-existing application logs safely."""
    table = "rule_applications"
    inspector = inspect(engine)
    if not inspector.has_table(table):
        return
    existing = {column["name"] for column in inspector.get_columns(table)}
    if "revert_reason" not in existing:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                f"ALTER TABLE {table} ADD COLUMN revert_reason VARCHAR(100)"
            )
