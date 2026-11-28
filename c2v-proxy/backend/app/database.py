from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import settings

engine = create_engine(
    f"sqlite:///{settings.db_path}",
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    migrate_db()


def migrate_db():
    """Add columns for existing SQLite databases."""
    from sqlalchemy import text

    with engine.begin() as conn:
        rows = conn.execute(text("PRAGMA table_info(proxy_pools)")).fetchall()
        names = {row[1] for row in rows}
        if "vpn_provider" not in names:
            conn.execute(
                text(
                    "ALTER TABLE proxy_pools "
                    "ADD COLUMN vpn_provider VARCHAR(32) NOT NULL DEFAULT 'nord'"
                )
            )
        if "vpn_username" not in names:
            conn.execute(
                text("ALTER TABLE proxy_pools ADD COLUMN vpn_username VARCHAR(255)")
            )
        if "vpn_password" not in names:
            conn.execute(
                text("ALTER TABLE proxy_pools ADD COLUMN vpn_password VARCHAR(255)")
            )
        if "rotate_strategy" not in names:
            conn.execute(
                text(
                    "ALTER TABLE proxy_pools "
                    "ADD COLUMN rotate_strategy VARCHAR(16) NOT NULL DEFAULT 'random'"
                )
            )
        if "rotate_pool_json" not in names:
            conn.execute(
                text("ALTER TABLE proxy_pools ADD COLUMN rotate_pool_json TEXT")
            )
        if "rotate_interval_seconds" not in names:
            conn.execute(
                text(
                    "ALTER TABLE proxy_pools "
                    "ADD COLUMN rotate_interval_seconds INTEGER NOT NULL DEFAULT 600"
                )
            )
            conn.execute(
                text(
                    "UPDATE proxy_pools SET rotate_interval_seconds = "
                    "CASE WHEN rotate_interval_minutes > 0 "
                    "THEN rotate_interval_minutes * 60 ELSE 600 END"
                )
            )
        if "rotate_country" not in names:
            conn.execute(
                text("ALTER TABLE proxy_pools ADD COLUMN rotate_country VARCHAR(16)")
            )

        conn.execute(
            text(
                """
                UPDATE proxy_pools
                SET vpn_provider = 'surfshark'
                WHERE id IN (
                    SELECT pp.id FROM proxy_pools pp
                    JOIN vpn_configs vc ON pp.vpn_config_id = vc.id
                    WHERE lower(vc.filename) LIKE '%surfshark%'
                )
                """
            )
        )
