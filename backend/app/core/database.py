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

            # 平滑迁移 account_profiles 新增 P2 账号专属主播形象图与 V3.1 演示隔离列
            accCols = {row[1] for row in conn.execute(text("PRAGMA table_info(account_profiles)")).fetchall()}
            if accCols:
                for colName, colDef in [
                    ("avatarPath", "VARCHAR(360) NOT NULL DEFAULT ''"),
                    ("avatarUrl", "VARCHAR(300) NOT NULL DEFAULT ''"),
                    ("isDemo", "INTEGER NOT NULL DEFAULT 0"),
                ]:
                    if colName not in accCols:
                        conn.execute(text(f"ALTER TABLE account_profiles ADD COLUMN {colName} {colDef}"))

            # 平滑迁移 products 新增 V3.1 演示隔离列
            prodCols = {row[1] for row in conn.execute(text("PRAGMA table_info(products)")).fetchall()}
            if prodCols and "isDemo" not in prodCols:
                conn.execute(text("ALTER TABLE products ADD COLUMN isDemo INTEGER NOT NULL DEFAULT 0"))

            # 平滑迁移 video_variants 新增 V3.1 版本保护、实验分组与摘要列
            variantCols2 = {row[1] for row in conn.execute(text("PRAGMA table_info(video_variants)")).fetchall()}
            if variantCols2:
                for colName, colDef in [
                    ("parentVariantId", "VARCHAR(32)"),
                    ("versionNumber", "INTEGER NOT NULL DEFAULT 1"),
                    ("experimentGroupId", "VARCHAR(32)"),
                    ("experimentLabel", "VARCHAR(80) NOT NULL DEFAULT ''"),
                    ("experimentVariable", "VARCHAR(64) NOT NULL DEFAULT ''"),
                    ("lockedSpec", "JSON NOT NULL DEFAULT '{}'"),
                    ("contentDigest", "VARCHAR(64) NOT NULL DEFAULT ''"),
                    ("isDemo", "INTEGER NOT NULL DEFAULT 0"),
                ]:
                    if colName not in variantCols2:
                        conn.execute(text(f"ALTER TABLE video_variants ADD COLUMN {colName} {colDef}"))

            # 平滑迁移 video_performances 新增 V3.1 严谨 ROAS、单日对账与演示隔离列
            perfCols = {row[1] for row in conn.execute(text("PRAGMA table_info(video_performances)")).fetchall()}
            if perfCols:
                needBackfillRoas = "roas" not in perfCols
                for colName, colDef in [
                    ("platform", "VARCHAR(32) NOT NULL DEFAULT 'douyin'"),
                    ("accountId", "VARCHAR(32) NOT NULL DEFAULT ''"),
                    ("platformPostId", "VARCHAR(120) NOT NULL DEFAULT ''"),
                    ("spendMissing", "INTEGER NOT NULL DEFAULT 0"),
                    ("roas", "FLOAT"),
                    ("roasReason", "VARCHAR(48) NOT NULL DEFAULT ''"),
                    ("importBatchId", "VARCHAR(32)"),
                    ("rowFingerprint", "VARCHAR(64) NOT NULL DEFAULT ''"),
                    ("matchEvidence", "VARCHAR(240) NOT NULL DEFAULT ''"),
                    ("isDemo", "INTEGER NOT NULL DEFAULT 0"),
                    ("isLegacy", "INTEGER NOT NULL DEFAULT 0"),
                    ("updatedAt", "DATETIME"),
                ]:
                    if colName not in perfCols:
                        conn.execute(text(f"ALTER TABLE video_performances ADD COLUMN {colName} {colDef}"))
                if needBackfillRoas:
                    # 历史记录迁移：保留原值，仅明确纠正 0 消耗的虚构 ROI 标记，绝不删除历史行
                    conn.execute(
                        text(
                            "UPDATE video_performances "
                            "SET roas = ROUND(gmv * 1.0 / adSpend, 2), roasReason = '有效投放', isLegacy = 1 "
                            "WHERE adSpend > 0"
                        )
                    )
                    conn.execute(
                        text(
                            "UPDATE video_performances "
                            "SET roas = NULL, roasReason = '无投放', roi = 0.0, isLegacy = 1 "
                            "WHERE adSpend <= 0"
                        )
                    )

            # 为发布记录建立唯一防重索引（仅针对非空远端作品 ID）
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_publication_platform_acc_post "
                    "ON publication_records(platform, accountId, remotePostId) "
                    "WHERE remotePostId != ''"
                )
            )
            # 为非历史遗留的单日明细建立（平台 + 账号 + 视频 + 统计日）唯一约束索引
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_perf_daily_key "
                    "ON video_performances(platform, accountId, videoVariantId, recordedDate) "
                    "WHERE isLegacy = 0 AND recordedDate != ''"
                )
            )


def getDb() -> Generator[Session, None, None]:
    """FastAPI 依赖注入：提供数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
