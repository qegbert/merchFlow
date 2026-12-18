"""数据库 ORM 实体定义

覆盖 V1 核心业务闭环：商品池、爆款拆解记录、脚本变体、渲染任务、成片资产与分发任务。
"""

from datetime import datetime, timezone
import uuid
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utcNow() -> datetime:
    """获取当前 UTC 时间"""
    return datetime.now(timezone.utc)


def _newId(prefix: str) -> str:
    """生成带业务前缀的短唯一标识"""
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Product(Base):
    """选品池商品实体"""

    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("prd"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="居家百货")
    price: Mapped[float] = mapped_column(Float, nullable=False)
    commissionRate: Mapped[float] = mapped_column(Float, nullable=False)
    shopRating: Mapped[float] = mapped_column(Float, nullable=False, default=4.8)
    returnRate: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    supplyScore: Mapped[float] = mapped_column(Float, nullable=False, default=85.0)
    hasViralMaterial: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    aiScore: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sellingPoints: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="candidate")
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class ReferenceBreakdown(Base):
    """爆款参考素材拆解记录"""

    __tablename__ = "reference_breakdowns"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("ref"))
    productId: Mapped[str] = mapped_column(String(32), ForeignKey("products.id", ondelete="CASCADE"))
    sourceLabel: Mapped[str] = mapped_column(String(160), nullable=False)
    rawTranscript: Mapped[str] = mapped_column(Text, nullable=False)
    storyboardAnalysis: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class ScriptVariant(Base):
    """AI 裂变生成的结构化带货脚本与分镜 DSL"""

    __tablename__ = "script_variants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("scr"))
    productId: Mapped[str] = mapped_column(String(32), ForeignKey("products.id", ondelete="CASCADE"))
    breakdownId: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    styleTag: Mapped[str] = mapped_column(String(64), nullable=False)
    estimatedDurationSec: Mapped[float] = mapped_column(Float, nullable=False, default=16.0)
    scenesDsl: Mapped[dict] = mapped_column(JSON, nullable=False)
    complianceStatus: Mapped[str] = mapped_column(String(32), nullable=False, default="passed")
    complianceFixes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class RenderTask(Base):
    """FFmpeg 批量渲染任务记录"""

    __tablename__ = "render_tasks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("rnd"))
    productId: Mapped[str] = mapped_column(String(32), ForeignKey("products.id", ondelete="CASCADE"))
    scriptId: Mapped[str] = mapped_column(String(32), ForeignKey("script_variants.id", ondelete="CASCADE"))
    templateId: Mapped[str] = mapped_column(String(64), nullable=False, default="commerceHighlightV1")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currentStep: Mapped[str] = mapped_column(String(120), nullable=False, default="等待队列调度")
    ffmpegCommand: Mapped[str] = mapped_column(Text, nullable=False, default="")
    logs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    errorMessage: Mapped[str | None] = mapped_column(Text, nullable=True)
    durationMs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    videoUrl: Mapped[str | None] = mapped_column(String(300), nullable=True)
    coverUrl: Mapped[str | None] = mapped_column(String(300), nullable=True)
    qcReport: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow, onupdate=_utcNow)


class DistributionJob(Base):
    """基于插件协议的分发/归档调度任务"""

    __tablename__ = "distribution_jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("pub"))
    renderTaskId: Mapped[str] = mapped_column(String(32), ForeignKey("render_tasks.id", ondelete="CASCADE"))
    adapterName: Mapped[str] = mapped_column(String(64), nullable=False)
    accountRef: Mapped[str] = mapped_column(String(120), nullable=False)
    caption: Mapped[str] = mapped_column(String(300), nullable=False)
    hashtags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    scheduledAt: Mapped[str] = mapped_column(String(64), nullable=False)
    executeAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotencyKey: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    retryCount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    maxRetries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="scheduled")
    externalPostId: Mapped[str | None] = mapped_column(String(120), nullable=True)
    resultDetail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class MediaAsset(Base):
    """商品实拍视频或图片素材资产实体"""

    __tablename__ = "media_assets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("ast"))
    productId: Mapped[str] = mapped_column(String(32), ForeignKey("products.id", ondelete="CASCADE"))
    fileName: Mapped[str] = mapped_column(String(200), nullable=False)
    assetType: Mapped[str] = mapped_column(String(16), nullable=False)  # video / image
    filePath: Mapped[str] = mapped_column(String(360), nullable=False)
    mediaUrl: Mapped[str] = mapped_column(String(300), nullable=False)
    thumbUrl: Mapped[str | None] = mapped_column(String(300), nullable=True)
    durationSec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    resolution: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    fileSizeKb: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class StrategyRule(Base):
    """投流自动化 IF-THEN 策略规则实体"""

    __tablename__ = "strategy_rules"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("rul"))
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    ruleType: Mapped[str] = mapped_column(String(32), nullable=False)  # stopLoss / scaleUp / budgetCap
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    minSpend: Mapped[float] = mapped_column(Float, nullable=False, default=200.0)
    roiThreshold: Mapped[float] = mapped_column(Float, nullable=False, default=2.2)
    minOrders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    budgetAdjustPercent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    description: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class LlmProviderConfig(Base):
    """主流大模型厂商 API Key 与激活状态持久化实体"""

    __tablename__ = "llm_provider_configs"

    providerId: Mapped[str] = mapped_column(String(48), primary_key=True)
    apiKey: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    apiBase: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    isActive: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow, onupdate=_utcNow)


class TtsProviderConfig(Base):
    """多厂商语音合成（TTS Hub）配置持久化实体（每厂商独立配置，支持一键切换激活）"""

    __tablename__ = "tts_provider_configs"

    providerId: Mapped[str] = mapped_column(String(48), primary_key=True, default="mimo")
    apiKey: Mapped[str] = mapped_column(Text, nullable=False, default="")
    apiBase: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    voice: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    voiceDesignPrompt: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="热情有感染力的年轻女性电商带货主播，语速轻快、情绪饱满、咬字清晰",
    )
    voiceCloneSamplePath: Mapped[str] = mapped_column(String(360), nullable=False, default="")
    voiceCloneSampleName: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    optimizeTextPreview: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    audioFormat: Mapped[str] = mapped_column(String(16), nullable=False, default="wav")
    isActive: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow, onupdate=_utcNow)


class VideoProviderConfig(Base):
    """多厂商视频生成大模型配置持久化实体（豆包 Seedance / 通义万相 / 智谱 / MiniMax / 可灵 / 硅基流动 / 自定义）"""

    __tablename__ = "video_provider_configs"

    providerId: Mapped[str] = mapped_column(String(48), primary_key=True)
    apiKey: Mapped[str] = mapped_column(Text, nullable=False, default="")
    apiBase: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(140), nullable=False, default="")
    aspectRatio: Mapped[str] = mapped_column(String(16), nullable=False, default="9:16")
    durationSec: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    resolution: Mapped[str] = mapped_column(String(24), nullable=False, default="720p")
    isActive: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow, onupdate=_utcNow)


class AccountProfile(Base):
    """V2 核心实体：带货账号矩阵与专属人设/语音/错峰时段资产"""

    __tablename__ = "account_profiles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("acc"))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    niche: Mapped[str] = mapped_column(String(80), nullable=False, default="居家百货")
    personaPrompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ttsProviderId: Mapped[str] = mapped_column(String(48), nullable=False, default="mimo")
    ttsModel: Mapped[str] = mapped_column(String(120), nullable=False, default="mimo-v2.5-tts")
    ttsVoice: Mapped[str] = mapped_column(String(120), nullable=False, default="冰糖")
    ttsDesignPrompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    defaultTemplate: Mapped[str] = mapped_column(String(64), nullable=False, default="hookTopBarV2")
    dailyTarget: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    timeSlots: Mapped[list] = mapped_column(JSON, nullable=False, default=lambda: ["11:30", "18:00", "21:00"])
    cooldownHours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class ClipBucketAsset(Base):
    """V2 核心实体：单品 5 槽位分桶实拍镜头库（hook / painPoint / demo / detail / cta）"""

    __tablename__ = "clip_bucket_assets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("clp"))
    productId: Mapped[str] = mapped_column(String(32), ForeignKey("products.id", ondelete="CASCADE"))
    bucketType: Mapped[str] = mapped_column(String(32), nullable=False, default="demo")
    assetType: Mapped[str] = mapped_column(String(16), nullable=False, default="video")
    fileName: Mapped[str] = mapped_column(String(200), nullable=False)
    filePath: Mapped[str] = mapped_column(String(360), nullable=False)
    mediaUrl: Mapped[str] = mapped_column(String(300), nullable=False)
    thumbUrl: Mapped[str | None] = mapped_column(String(300), nullable=True)
    durationSec: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)
    resolution: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    sourceType: Mapped[str] = mapped_column(String(24), nullable=False, default="upload")
    usedCount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class VideoVariant(Base):
    """V2 核心实体：矩阵去重混剪成片、高速审片状态与爆款追裂血缘"""

    __tablename__ = "video_variants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("vid"))
    trackingCode: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    productId: Mapped[str] = mapped_column(String(32), ForeignKey("products.id", ondelete="CASCADE"))
    accountId: Mapped[str] = mapped_column(String(32), ForeignKey("account_profiles.id", ondelete="CASCADE"))
    parentWinnerId: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    styleTag: Mapped[str] = mapped_column(String(64), nullable=False, default="痛点反转")
    templateId: Mapped[str] = mapped_column(String(64), nullable=False, default="hookTopBarV2")
    combinationHash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    clipIds: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    perturbConfig: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    scenesDsl: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    publishCaption: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    publishHashtags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    renderStatus: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currentStep: Mapped[str] = mapped_column(String(140), nullable=False, default="等待矩阵渲染")
    ffmpegCommand: Mapped[str] = mapped_column(Text, nullable=False, default="")
    logs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    errorMessage: Mapped[str | None] = mapped_column(Text, nullable=True)
    durationMs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    videoUrl: Mapped[str | None] = mapped_column(String(300), nullable=True)
    coverUrl: Mapped[str | None] = mapped_column(String(300), nullable=True)
    qcReport: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    harnessStatus: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    harnessScore: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    repairAttempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    harnessTrace: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reviewStatus: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    reviewNote: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow, onupdate=_utcNow)


class ScheduleSlot(Base):
    """V2 核心实体：账号 × 日期 × 黄金时段错峰排期槽位"""

    __tablename__ = "schedule_slots"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("slt"))
    accountId: Mapped[str] = mapped_column(String(32), ForeignKey("account_profiles.id", ondelete="CASCADE"))
    videoVariantId: Mapped[str] = mapped_column(String(32), ForeignKey("video_variants.id", ondelete="CASCADE"))
    publishDate: Mapped[str] = mapped_column(String(16), nullable=False)  # YYYY-MM-DD
    timeSlot: Mapped[str] = mapped_column(String(16), nullable=False)  # HH:MM
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="scheduled")
    exportPath: Mapped[str] = mapped_column(String(360), nullable=False, default="")
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class VideoPerformance(Base):
    """V2 核心实体：强绑定具体 VideoVariant 的单视频真实归因复盘数据"""

    __tablename__ = "video_performances"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("vpf"))
    videoVariantId: Mapped[str] = mapped_column(String(32), ForeignKey("video_variants.id", ondelete="CASCADE"))
    recordedDate: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    impressions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hookRetention3s: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    completionRate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gmv: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    adSpend: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    roi: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sourceLabel: Mapped[str] = mapped_column(String(80), nullable=False, default="手动回填")
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class WorkflowTemplate(Base):
    """可一键复用的全自动带货工作流模板"""

    __tablename__ = "workflow_templates"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("wfl"))
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    minAiScore: Mapped[float] = mapped_column(Float, nullable=False, default=80.0)
    topProductLimit: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    scriptCountPerProduct: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    styles: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    templateId: Mapped[str] = mapped_column(String(64), nullable=False, default="commerceHighlightV1")
    voiceProvider: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    autoDistributeAdapter: Mapped[str] = mapped_column(String(64), nullable=False, default="localBundleAdapter")
    scheduleDelayMinutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    useWinningGene: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    runCount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class PerformanceRecord(Base):
    """真实或导入的投放效果回流记录（用于反哺选品与脚本权重）"""

    __tablename__ = "performance_records"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("prf"))
    productTitle: Mapped[str] = mapped_column(String(200), nullable=False)
    styleTag: Mapped[str] = mapped_column(String(64), nullable=False)
    templateId: Mapped[str] = mapped_column(String(64), nullable=False, default="commerceHighlightV1")
    hookSample: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    impressions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gmv: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    adSpend: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    roi: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class HarnessRun(Base):
    """V3 Agent Harness 核心实体：单条成片的 Generate → Verify → Repair 自愈闭环追踪记录"""

    __tablename__ = "harness_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("hrn"))
    videoVariantId: Mapped[str] = mapped_column(String(32), ForeignKey("video_variants.id", ondelete="CASCADE"))
    triggerSource: Mapped[str] = mapped_column(String(32), nullable=False, default="autoRender")
    maxRepairRounds: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    passScoreThreshold: Mapped[float] = mapped_column(Float, nullable=False, default=80.0)
    finalStatus: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    initialScore: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    finalScore: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    attemptCount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    repaired: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    totalDurationMs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trace: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    summary: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)


class EvalBenchmarkRun(Base):
    """V3 Agent Harness 核心实体：多模型组合自动化评测对比任务与结构化报告"""

    __tablename__ = "eval_benchmark_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: _newId("evl"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    productId: Mapped[str] = mapped_column(String(32), nullable=False)
    productTitle: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    accountId: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    includeRepairLoop: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    passScoreThreshold: Mapped[float] = mapped_column(Float, nullable=False, default=80.0)
    candidateCount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    winnerLabel: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    results: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    markdownReport: Mapped[str] = mapped_column(Text, nullable=False, default="")
    totalDurationMs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcNow)
