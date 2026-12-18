"""数据库初始化与会话管理模块"""

from collections.abc import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """SQLAlchemy ORM 基类"""


def _buildConnectArgs(databaseUrl: str) -> dict:
    """为 SQLite 配置线程安全参数"""
    if databaseUrl.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


settings.ensureDirectories()

engine = create_engine(
    settings.databaseUrl,
    connect_args=_buildConnectArgs(settings.databaseUrl),
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def initDatabase() -> None:
    """创建全部数据表并对已有 SQLite 表执行增量缺列平滑迁移"""
    from app.models import entities  # noqa: F401

    Base.metadata.create_all(bind=engine)
    if settings.databaseUrl.startswith("sqlite"):
        with engine.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(distribution_jobs)")).fetchall()}
            migrations = [
                ("executeAt", "DATETIME"),
                ("idempotencyKey", "VARCHAR(120) NOT NULL DEFAULT ''"),
                ("retryCount", "INTEGER NOT NULL DEFAULT 0"),
                ("maxRetries", "INTEGER NOT NULL DEFAULT 3"),
            ]
            for colName, colDef in migrations:
                if colName not in cols:
                    conn.execute(text(f"ALTER TABLE distribution_jobs ADD COLUMN {colName} {colDef}"))

            # 平滑迁移 tts_provider_configs 新增 isActive 列（保留用户已配置的小米 MiMo Key 并自动激活）
            ttsCols = {row[1] for row in conn.execute(text("PRAGMA table_info(tts_provider_configs)")).fetchall()}
            if ttsCols and "isActive" not in ttsCols:
                conn.execute(text("ALTER TABLE tts_provider_configs ADD COLUMN isActive INTEGER NOT NULL DEFAULT 0"))
                conn.execute(text("UPDATE tts_provider_configs SET isActive = 1 WHERE apiKey != ''"))

            # 平滑迁移 video_variants 新增 V3 Harness 质检与自愈追踪列
            variantCols = {row[1] for row in conn.execute(text("PRAGMA table_info(video_variants)")).fetchall()}
            if variantCols:
                variantMigrations = [
                    ("harnessStatus", "VARCHAR(24) NOT NULL DEFAULT 'pending'"),
                    ("harnessScore", "FLOAT NOT NULL DEFAULT 0.0"),
                    ("repairAttempts", "INTEGER NOT NULL DEFAULT 0"),
                    ("harnessTrace", "JSON NOT NULL DEFAULT '[]'"),
                ]
                for colName, colDef in variantMigrations:
                    if colName not in variantCols:
                        conn.execute(text(f"ALTER TABLE video_variants ADD COLUMN {colName} {colDef}"))


def getDb() -> Generator[Session, None, None]:
    """FastAPI 依赖注入：提供数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
