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
    enableAntiDupPerturb: bool = True
    useWinningGene: bool = True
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
    """单视频效果手动回填请求"""

    videoVariantId: str
    recordedDate: str = ""
    impressions: int = Field(default=0, ge=0)
    hookRetention3s: float = Field(default=0.0, ge=0.0, le=100.0)
    completionRate: float = Field(default=0.0, ge=0.0, le=100.0)
    clicks: int = Field(default=0, ge=0)
    orders: int = Field(default=0, ge=0)
    gmv: float = Field(default=0.0, ge=0.0)
    adSpend: float = Field(default=0.0, ge=0.0)
    sourceLabel: str = "手动回填"


class VideoPerformanceResponse(BaseModel):
    """单视频效果台账响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    videoVariantId: str
    recordedDate: str
    impressions: int
    hookRetention3s: float
    completionRate: float
    clicks: int
    orders: int
    gmv: float
    adSpend: float
    roi: float
    sourceLabel: str
    createdAt: datetime


class CsvReconcileResponse(BaseModel):
    """平台原样 CSV 自动对账回流结果"""

    totalRows: int
    matchedCount: int
    unmatchedSamples: list[str]
    records: list[VideoPerformanceResponse]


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
