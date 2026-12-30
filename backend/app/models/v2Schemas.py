"""MerchFlow V2.0 运营级重构 Pydantic 协议模型

覆盖：多厂商语音合成中心（TTS Hub）、账号矩阵、5 槽位分桶镜头库、
矩阵去重混剪、高速审片、错峰排期日历与单视频归因追裂。
"""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


# ===================== 多厂商语音合成中心（TTS Hub）模型 =====================


class TtsHubProviderSaveRequest(BaseModel):
    """保存任意语音合成厂商配置（选厂商填 API Key 即可）"""

    providerId: str = Field(..., min_length=1, max_length=48)
    apiKey: str = Field(default="", max_length=500)
    apiBase: str | None = Field(default=None, max_length=300)
    model: str | None = Field(default=None, max_length=120)
    voice: str | None = Field(default=None, max_length=120)
    voiceDesignPrompt: str | None = Field(default=None, max_length=500)
    optimizeTextPreview: bool = False
    audioFormat: Literal["wav", "mp3"] = "wav"
    activate: bool = True


class TtsHubPreviewRequest(BaseModel):
    """多厂商实时试听请求"""

    providerId: str = Field(..., min_length=1, max_length=48)
    text: str = Field(
        default="姐妹们看过来！这款迷你无线便携榨汁杯 40 秒就能喝上鲜果汁，今天限时只要三十九块九！",
        min_length=2,
        max_length=300,
    )
    apiKey: str = Field(default="", max_length=500)
    apiBase: str | None = Field(default=None, max_length=300)
    model: str | None = None
    voice: str | None = None
    voiceDesignPrompt: str | None = None
    optimizeTextPreview: bool = False


class TtsHubProviderItem(BaseModel):
    """单个语音合成厂商状态（密钥严格脱敏）"""

    providerId: str
    displayName: str
    region: str
    protocol: str
    requiresApiKey: bool
    supportsVoiceDesign: bool
    supportsVoiceClone: bool
    defaultBaseUrl: str
    defaultModel: str
    models: list[dict]
    defaultVoice: str
    voices: list[dict]
    keyPlaceholder: str
    docHint: str
    hasApiKey: bool
    maskedApiKey: str
    configuredBaseUrl: str
    configuredModel: str
    configuredVoice: str
    voiceDesignPrompt: str
    voiceCloneSampleName: str
    hasVoiceCloneSample: bool
    optimizeTextPreview: bool
    audioFormat: str
    isActive: bool


class TtsHubOverviewResponse(BaseModel):
    """多厂商语音合成中心总览"""

    activeProviderId: str
    activeDisplayName: str
    activeModel: str
    activeVoice: str
    providers: list[TtsHubProviderItem]


# ===================== 账号矩阵模型 =====================


class AccountCreateRequest(BaseModel):
    """创建或更新带货账号请求"""

    name: str = Field(..., min_length=2, max_length=120)
    niche: str = Field(default="居家百货", max_length=80)
    personaPrompt: str = Field(..., min_length=4, max_length=1000)
    ttsProviderId: str = Field(default="mimo", max_length=48)
    ttsModel: str = Field(default="mimo-v2.5-tts", max_length=120)
    ttsVoice: str = Field(default="冰糖", max_length=120)
    ttsDesignPrompt: str = Field(default="", max_length=500)
    defaultTemplate: Literal["hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"] = "hookTopBarV2"
    dailyTarget: int = Field(default=3, ge=1, le=20)
    timeSlots: list[str] = Field(default_factory=lambda: ["11:30", "18:00", "21:00"])
    cooldownHours: int = Field(default=24, ge=0, le=168)


class AccountProfileResponse(BaseModel):
    """账号矩阵响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    niche: str
    personaPrompt: str
    ttsProviderId: str
    ttsModel: str
    ttsVoice: str
    ttsDesignPrompt: str
    defaultTemplate: str
    dailyTarget: int
    timeSlots: list[str]
    cooldownHours: int
    avatarUrl: str = ""
    isDemo: int = 0
    enabled: int
    createdAt: datetime


# ===================== 5 槽位分桶镜头库模型 =====================


BucketType = Literal["hook", "painPoint", "demo", "detail", "cta"]


class ClipBucketAssetResponse(BaseModel):
    """单个分桶镜头响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    productId: str
    bucketType: str
    assetType: str
    fileName: str
    mediaUrl: str
    thumbUrl: str | None
    durationSec: float
    resolution: str
    sourceType: str
    usedCount: int
    createdAt: datetime


class ClipBucketUpdateRequest(BaseModel):
    """调整镜头所属分桶请求"""

    bucketType: BucketType


class AutoSplitResponse(BaseModel):
    """长视频自动切镜拆条结果"""

    createdCount: int
    clips: list[ClipBucketAssetResponse]


# ===================== 矩阵去重混剪、高速审片与排期模型 =====================


class MatrixBatchGenerateRequest(BaseModel):
    """单品矩阵去重批量混剪请求"""

    productId: str
    accountIds: list[str] = Field(..., min_length=1, max_length=10)
    countPerAccount: int = Field(default=2, ge=1, le=10)
    templateOverride: Literal["accountDefault", "hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"] = "accountDefault"
    bgmTone: Literal["upbeat", "warm", "minimal"] = "upbeat"
    bgmTrackId: str = Field(default="auto", max_length=48)
    enableAntiDupPerturb: bool = True
    useWinningGene: bool = True
    fastPreview: bool = True


class BgmTrackResponse(BaseModel):
    """P1 真实带货 BGM 音频曲目响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    category: str
    fileName: str
    mediaUrl: str
    durationSec: float
    fileSizeKb: float
    isDefault: int
    createdAt: datetime


class SceneTweakItem(BaseModel):
    """单分镜局部微调项（改标题 / 改口播 / 改角标 / 换单幕镜头）"""

    role: str = "demo"
    headline: str = Field(..., min_length=1, max_length=60)
    badgeText: str = Field(default="", max_length=20)
    narration: str = Field(..., min_length=2, max_length=200)
    clipId: str | None = None
    durationSec: float = Field(default=3.2, ge=1.5, le=10.0)


class VariantTweakRerenderRequest(BaseModel):
    """P1/V3.1 审片室单条成片局部微调重渲请求（带乐观版本保护与已锁版本强制派生）"""

    publishCaption: str | None = Field(default=None, max_length=300)
    publishHashtags: list[str] | None = None
    templateId: Literal["hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"] | None = None
    bgmTrackId: str | None = Field(default=None, max_length=48)
    bgmTone: Literal["upbeat", "warm", "minimal"] | None = None
    scenes: list[SceneTweakItem] | None = None
    expectedVersion: int | None = Field(default=None, ge=1)
    saveAsNewVersion: bool = False
    fastPreview: bool = True


class ForkWinnerRequest(BaseModel):
    """爆款单视频一键追裂请求"""

    count: int = Field(default=3, ge=1, le=10)
    accountIds: list[str] | None = None
    lockHookClip: bool = True
    fastPreview: bool = True


class VideoReviewRequest(BaseModel):
    """高速审片决策请求"""

    reviewStatus: Literal["pending", "approved", "rejected", "discarded"]
    reviewNote: str = Field(default="", max_length=300)


class VideoVariantResponse(BaseModel):
    """V2 成片与审片完整信息"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    trackingCode: str
    productId: str
    accountId: str
    parentWinnerId: str | None
    title: str
    styleTag: str
    templateId: str
    combinationHash: str
    clipIds: list[str]
    perturbConfig: dict
    scenesDsl: dict
    publishCaption: str
    publishHashtags: list[str]
    renderStatus: str
    progress: int
    currentStep: str
    ffmpegCommand: str
    logs: list[str]
    errorMessage: str | None
    durationMs: int
    videoUrl: str | None
    coverUrl: str | None
    qcReport: dict | None
    harnessStatus: str = "pending"
    harnessScore: float = 0.0
    repairAttempts: int = 0
    harnessTrace: list[dict] = Field(default_factory=list)
    reviewStatus: str
    reviewNote: str
    parentVariantId: str | None = None
    versionNumber: int = 1
    experimentGroupId: str | None = None
    experimentLabel: str = ""
    experimentVariable: str = ""
    lockedSpec: dict = Field(default_factory=dict)
    contentDigest: str = ""
    isDemo: int = 0
    createdAt: datetime
    updatedAt: datetime


class ScheduleAutoFillRequest(BaseModel):
    """一键智能错峰填槽请求"""

    startDate: str = Field(default="", max_length=16)  # YYYY-MM-DD，空则默认今日
    days: int = Field(default=7, ge=1, le=14)


class ScheduleManualAssignRequest(BaseModel):
    """手工将过审视频排入指定账号时段槽位"""

    accountId: str
    videoVariantId: str
    publishDate: str = Field(..., min_length=10, max_length=16)
    timeSlot: str = Field(..., min_length=4, max_length=16)


class ScheduleSlotResponse(BaseModel):
    """排期槽位响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    accountId: str
    videoVariantId: str
    publishDate: str
    timeSlot: str
    status: str
    exportPath: str
    createdAt: datetime


class ScheduleExportResponse(BaseModel):
    """按日期/账号结构化导出发布包回执"""

    exportedCount: int
    exportRootDir: str
    items: list[dict]


# ===================== 单视频真实归因复盘 & 今日作战台模型 =====================


class VideoPerformanceCreateRequest(BaseModel):
    """单视频效果手动回填请求（V3.1 支持明确区分无投放与缺消耗）"""

    videoVariantId: str
    recordedDate: str = ""
    platform: str = Field(default="douyin", max_length=32)
    accountId: str = Field(default="", max_length=32)
    platformPostId: str = Field(default="", max_length=120)
    impressions: int = Field(default=0, ge=0)
    hookRetention3s: float = Field(default=0.0, ge=0.0, le=100.0)
    completionRate: float = Field(default=0.0, ge=0.0, le=100.0)
    clicks: int = Field(default=0, ge=0)
    orders: int = Field(default=0, ge=0)
    gmv: float = Field(default=0.0, ge=0.0)
    adSpend: float | None = Field(default=0.0, ge=0.0)
    spendMissing: bool = False
    sourceLabel: str = "手动回填"


class VideoPerformanceResponse(BaseModel):
    """单视频效果台账响应（V3.1 新增严谨 roas 与原因标注）"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    videoVariantId: str
    platform: str = "douyin"
    accountId: str = ""
    platformPostId: str = ""
    recordedDate: str
    impressions: int
    hookRetention3s: float
    completionRate: float
    clicks: int
    orders: int
    gmv: float
    adSpend: float
    spendMissing: int = 0
    roas: float | None = None
    roasReason: str = ""
    roi: float = 0.0
    sourceLabel: str
    importBatchId: str | None = None
    matchEvidence: str = ""
    isDemo: int = 0
    isLegacy: int = 0
    createdAt: datetime


class CsvReconcileResponse(BaseModel):
    """平台原样 CSV 自动对账回流结果（V3.1 严格模式兼顾旧接口兼容）"""

    totalRows: int
    matchedCount: int
    duplicateCount: int = 0
    manualRequiredCount: int = 0
    invalidCount: int = 0
    batchId: str | None = None
    unmatchedSamples: list[str]
    records: list[VideoPerformanceResponse]


# ===================== V3.1 严谨 CSV 导入预览 / 确认 / 撤销模型 =====================


class ImportRowPreviewItem(BaseModel):
    """单行 CSV 预览解析详情"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    rowNumber: int
    rawValues: dict
    recordedDate: str
    matchedVariantId: str | None
    matchMethod: str
    matchReason: str
    candidateVariantIds: list[str]
    rowStatus: str
    parsedMetrics: dict
    diffSummary: dict
    errorDetail: str


class ImportBatchPreviewResponse(BaseModel):
    """CSV 导入预览回执（不改写任何经营数据）"""

    batchId: str
    status: str
    platform: str
    accountId: str
    sourceLabel: str
    isDemo: bool = False
    totalRows: int
    newCount: int
    updateCount: int
    duplicateCount: int
    manualCount: int
    invalidCount: int
    summary: dict
    rows: list[ImportRowPreviewItem]


class ImportRowResolutionItem(BaseModel):
    """人工对单条待核对或更新行的确认指令"""

    rowId: str
    action: Literal["commit", "skip"] = "commit"
    selectedVariantId: str | None = None


class ImportBatchCommitRequest(BaseModel):
    """确认将预览批次写入正式经营台账"""

    idempotencyKey: str = Field(default="", max_length=120)
    allowUpdates: bool = True
    resolutions: list[ImportRowResolutionItem] = Field(default_factory=list)


class ImportBatchCommitResponse(BaseModel):
    """批次确认写入审计回执"""

    batchId: str
    status: str
    alreadyCommitted: bool = False
    insertedCount: int
    updatedCount: int
    skippedCount: int
    conflictBlockedCount: int
    invalidBlockedCount: int
    records: list[VideoPerformanceResponse]


class ImportBatchUndoResponse(BaseModel):
    """批次撤销回滚回执"""

    batchId: str
    status: str
    deletedCount: int
    restoredCount: int
    conflictRows: list[dict]


class ImportBatchSummaryItem(BaseModel):
    """历史 CSV 导入批次摘要"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    platform: str
    accountId: str
    sourceLabel: str
    status: str
    totalRows: int
    newCount: int
    updateCount: int
    duplicateCount: int
    manualCount: int
    invalidCount: int
    summaryJson: dict
    isDemo: int
    createdAt: datetime
    committedAt: datetime | None
    undoneAt: datetime | None


class AttributionSummaryMetricsResponse(BaseModel):
    """V3.1 严谨经营聚合指标（总有效 GMV / 总有效消耗，隔离演示与无投放）"""

    totalRecords: int
    paidRecords: int
    organicRecords: int
    missingSpendRecords: int
    totalGmv: float
    paidGmv: float
    totalAdSpend: float
    aggregateRoas: float | None
    aggregateRoasReason: str
    totalOrders: int
    totalImpressions: int
    avgHook3s: float | None
    demoRecordCount: int


# ===================== V3.1 人工确认发布登记模型 =====================


class PublicationConfirmRequest(BaseModel):
    """人工或渠道发布后登记远端作品 ID"""

    videoVariantId: str
    accountId: str | None = None
    platform: str = Field(default="douyin", max_length=32)
    remotePostId: str = Field(default="", max_length=120)
    publishedAt: str = Field(default="", max_length=32)
    receiptNote: str = Field(default="", max_length=300)


class PublicationRecordResponse(BaseModel):
    """已确认发布作品台账"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    videoVariantId: str
    accountId: str
    platform: str
    remotePostId: str
    status: str
    publishedAt: str
    receiptNote: str
    isDemo: int
    createdAt: datetime


# ===================== V3.1 离线演示会话 & 只换前 3 秒单变量实验模型 =====================


class DemoStartResponse(BaseModel):
    """离线 180 秒首片演示空间初始化结果"""

    demoProductId: str
    demoProductTitle: str
    demoAccountId: str
    demoAccountName: str
    clipIds: list[str]
    hookClipIds: list[str]
    sampleCsvText: str
    licenseNotice: str
    isDemo: bool = True


class ExperimentPreviewRequest(BaseModel):
    """单变量对照实验预览请求（默认：只换前 3 秒开场镜头 A/B/C）"""

    productId: str
    accountId: str
    name: str = Field(default="前3秒开场对照实验", max_length=160)
    variableType: Literal["hookClipOnly"] = "hookClipOnly"
    hookClipIds: list[str] = Field(default_factory=list)
    templateId: Literal["hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"] = "hookTopBarV2"
    bgmTrackId: str | None = None
    bgmTone: Literal["upbeat", "warm", "minimal"] = "upbeat"
    voiceProvider: str = "offlineSynth"
    seed: int = Field(default=2026, ge=1, le=999999)
    fastPreview: bool = True


class ExperimentPreviewResponse(BaseModel):
    """单变量对照实验预览计划（生成前校验锁死项、素材缺口与费用）"""

    productId: str
    productTitle: str
    accountId: str
    accountName: str
    variableType: str
    plannedVariantCount: int
    seed: int
    estimatedCostCny: float
    costBasis: str
    missingHints: list[str]
    lockedSpec: dict
    variantsPlan: list[dict]
    canProceed: bool


class ExperimentCreateRequest(ExperimentPreviewRequest):
    """确认生成单变量对照实验组"""

    budgetCapCny: float = Field(default=5.0, ge=0.0, le=500.0)


class ExperimentGroupResponse(BaseModel):
    """单变量对照实验组生成结果"""

    id: str
    name: str
    productId: str
    accountId: str
    variableType: str
    seed: int
    lockedSpec: dict
    isDemo: int
    variants: list[VideoVariantResponse]
    createdAt: datetime


class ExperimentReportResponse(BaseModel):
    """单变量对照实验复盘观察报告"""

    experimentId: str
    name: str
    variableType: str
    windowLabel: str
    isDemo: bool
    caveats: list[str]
    autoRecommendationEnabled: bool
    variants: list[dict]


class OpsCockpitResponse(BaseModel):
    """V2 今日作战台聚合指标"""

    pendingReviewCount: int
    approvedReadyCount: int
    todayScheduledCount: int
    todayTargetTotal: int
    shortageAccountCount: int
    winnerVideoCount: int
    activeRenderingCount: int
    accountProgress: list[dict]
    topWinners: list[dict]
    ffmpegCapabilities: dict


# ===================== 多厂商视频生成大模型中心（Video Gen Hub）模型 =====================


class VideoProviderSaveRequest(BaseModel):
    """保存并启用视频生成大模型配置（主流厂商仅需传 providerId 与 apiKey 即可）"""

    providerId: str = Field(..., min_length=1, max_length=48)
    apiKey: str = Field(default="", max_length=500)
    apiBase: str | None = Field(default=None, max_length=300)
    model: str | None = Field(default=None, max_length=140)
    aspectRatio: Literal["9:16", "16:9", "1:1"] = "9:16"
    durationSec: int = Field(default=5, ge=3, le=10)
    resolution: Literal["480p", "720p", "1080p"] = "720p"
    activate: bool = True


class VideoProviderStatusItem(BaseModel):
    """单个视频大模型厂商状态（API Key 严格脱敏）"""

    providerId: str
    displayName: str
    region: str
    protocol: str
    supportsImageToVideo: bool
    defaultBaseUrl: str
    defaultModel: str
    models: list[dict]
    keyPlaceholder: str
    docHint: str
    hasApiKey: bool
    maskedApiKey: str
    configuredBaseUrl: str
    configuredModel: str
    aspectRatio: str
    durationSec: int
    resolution: str
    isActive: bool


class VideoHubOverviewResponse(BaseModel):
    """多厂商视频生成大模型总览"""

    activeProviderId: str
    activeDisplayName: str
    activeModel: str
    usingVideoModel: bool
    providers: list[VideoProviderStatusItem]


class VideoGenerateClipRequest(BaseModel):
    """调用当前激活视频大模型生成动态实拍感镜头并直接归入商品指定分桶"""

    productId: str
    bucketType: BucketType = "hook"
    prompt: str = Field(..., min_length=4, max_length=800)
    referenceClipId: str | None = None
    providerId: str | None = None
    aspectRatio: Literal["9:16", "16:9", "1:1"] | None = None
    durationSec: int | None = Field(default=None, ge=3, le=10)


class VideoGenerateClipResponse(BaseModel):
    """AI 视频生成入桶回执"""

    ok: bool
    providerUsed: str
    modelUsed: str
    taskId: str
    clip: ClipBucketAssetResponse | None = None
    message: str
