from __future__ import annotations

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema_columns():
    """Safely add newly introduced columns when upgrading an existing local database."""
    migrations = {
        "suppliers": [
            ("accepts_expired_returns", "BOOLEAN NOT NULL DEFAULT 1"),
            ("return_window_days", "INTEGER NOT NULL DEFAULT 30"),
        ],
        "medicines": [
            ("return_eligible", "BOOLEAN NOT NULL DEFAULT 1"),
        ],
        "reorder_recommendations": [
            ("sent_to_staff", "BOOLEAN NOT NULL DEFAULT 0"),
            ("sent_by", "INTEGER NULL"),
            ("sent_at", "DATETIME NULL"),
            ("staff_acknowledged", "BOOLEAN NOT NULL DEFAULT 0"),
            ("acknowledged_by", "INTEGER NULL"),
            ("acknowledged_at", "DATETIME NULL"),
            ("staff_note", "TEXT NULL"),
        ],
    }
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, cols in migrations.items():
            if table not in existing_tables:
                continue
            present = {c["name"] for c in insp.get_columns(table)}
            for col_name, col_def in cols:
                if col_name not in present:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"))
