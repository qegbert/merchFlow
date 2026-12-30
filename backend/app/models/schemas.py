"""API 请求响应模型与声明式分镜 DSL Schema"""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


# ===================== 选品池相关模型 =====================


class ScoringWeights(BaseModel):
    """多因子选品打分权重配置"""

    commissionWeight: float = Field(default=0.35, ge=0.0, le=1.0)
    ratingWeight: float = Field(default=0.25, ge=0.0, le=1.0)
    returnPenaltyWeight: float = Field(default=0.20, ge=0.0, le=1.0)
    supplyWeight: float = Field(default=0.20, ge=0.0, le=1.0)


class ProductCreateRequest(BaseModel):
    """新增单个商品请求"""

    title: str = Field(..., min_length=2, max_length=200)
    category: str = Field(default="居家百货", min_length=1, max_length=80)
    price: float = Field(..., gt=0)
    commissionRate: float = Field(..., ge=0, le=90)
    shopRating: float = Field(default=4.85, ge=1.0, le=5.0)
    returnRate: float = Field(default=4.5, ge=0.0, le=100.0)
    supplyScore: float = Field(default=88.0, ge=0.0, le=100.0)
    hasViralMaterial: bool = True
    sellingPoints: list[str] = Field(default_factory=list)


class ProductResponse(BaseModel):
    """商品返回结构"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    category: str
    price: float
    commissionRate: float
    shopRating: float
    returnRate: float
    supplyScore: float
    hasViralMaterial: int
    aiScore: float
    sellingPoints: list[str]
    status: str
    isDemo: int = 0
    createdAt: datetime


class CsvImportResponse(BaseModel):
    """CSV 导入结果"""

    importedCount: int
    products: list[ProductResponse]


# ===================== 声明式分镜 DSL 模型 =====================


class VideoResolution(BaseModel):
    """目标成片分辨率与帧率"""

    width: int = Field(default=1080, ge=360, le=2160)
    height: int = Field(default=1920, ge=360, le=3840)
    fps: int = Field(default=30, ge=15, le=60)


class AudioConfig(BaseModel):
    """音轨与闪避混音参数"""

    voiceStyle: str = "energetic_female"
    speechRate: float = Field(default=1.1, ge=0.7, le=1.6)
    bgmTone: Literal["upbeat", "warm", "minimal"] = "upbeat"
    bgmDuckingDb: float = Field(default=-14.0, ge=-30.0, le=-3.0)


class SceneOverlay(BaseModel):
    """分镜视觉贴片与字幕配置"""

    badgeText: str = ""
    headline: str = ""
    accentColor: str = "#EA580C"
    subtitleStyle: Literal["boldHighlight", "cleanBar", "priceBanner"] = "boldHighlight"


class SceneItem(BaseModel):
    """单个结构化分镜节点"""

    sceneId: str
    role: Literal["hook", "painPoint", "demo", "cta"]
    durationSec: float = Field(default=3.2, ge=1.5, le=12.0)
    narration: str = Field(..., min_length=2, max_length=260)
    visualQuery: str = ""
    bgPalette: list[str] = Field(default_factory=lambda: ["#18181B", "#27272A"])
    overlay: SceneOverlay = Field(default_factory=SceneOverlay)
    transitionOut: Literal["fade", "wipeleft", "slideup", "smoothleft"] = "fade"


class StoryboardDsl(BaseModel):
    """MerchFlow 声明式分镜渲染 DSL（v1.0）"""

    dslVersion: str = "1.0"
    templateId: Literal["commerceHighlightV1", "comparisonSplitV1", "minimalReviewV1"] = "commerceHighlightV1"
    productTitle: str
    priceLabel: str
    resolution: VideoResolution = Field(default_factory=VideoResolution)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    scenes: list[SceneItem] = Field(..., min_length=1, max_length=12)


# ===================== 爆款拆解与脚本裂变模型 =====================


class BreakdownRequest(BaseModel):
    """参考爆款素材拆解请求"""

    productId: str
    sourceLabel: str = Field(default="参考爆款样本", min_length=1, max_length=160)
    rawTranscript: str = Field(..., min_length=10, max_length=4000)


class BreakdownResponse(BaseModel):
    """参考爆款拆解响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    productId: str
    sourceLabel: str
    rawTranscript: str
    storyboardAnalysis: dict
    createdAt: datetime


class ScriptGenerateRequest(BaseModel):
    """批量脚本裂变请求"""

    productId: str
    breakdownId: str | None = None
    count: int = Field(default=3, ge=1, le=10)
    styles: list[str] = Field(default_factory=lambda: ["痛点反转", "实测对比", "场景安利"])
    templateId: Literal["commerceHighlightV1", "comparisonSplitV1", "minimalReviewV1"] = "commerceHighlightV1"
    enableComplianceFilter: bool = True
    useWinningGene: bool = True


class ScriptUpdateRequest(BaseModel):
    """手工微调脚本与分镜 DSL 请求"""

    title: str | None = None
    scenesDsl: StoryboardDsl


class ScriptVariantResponse(BaseModel):
    """脚本变体返回结构"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    productId: str
    breakdownId: str | None
    title: str
    styleTag: str
    estimatedDurationSec: float
    scenesDsl: dict
    complianceStatus: str
    complianceFixes: list[dict]
    createdAt: datetime


# ===================== 视频批量渲染与一键流水线模型 =====================


class BatchRenderRequest(BaseModel):
    """批量提交 FFmpeg 渲染任务请求"""

    scriptIds: list[str] = Field(..., min_length=1, max_length=20)
    templateId: Literal["commerceHighlightV1", "comparisonSplitV1", "minimalReviewV1"] = "commerceHighlightV1"
    bgmTone: Literal["upbeat", "warm", "minimal"] = "upbeat"
    voiceProvider: Literal["auto", "mimoTts", "edgeTts", "offlineSynth"] = "auto"
    voiceName: str = "冰糖"
    mimoModel: Literal["mimo-v2.5-tts", "mimo-v2.5-tts-voicedesign", "mimo-v2.5-tts-voiceclone"] = "mimo-v2.5-tts"
    voiceDesignPrompt: str | None = None
    useProductAssets: bool = True
    useFastPreviewResolution: bool = False


class QuickLaunchRequest(BaseModel):
    """总览工作台一键启动全流程流水线请求"""

    productId: str
    referenceTranscript: str = Field(
        default="别再花几百块买占地方的大机器了！每次用完清洗都要半小时。看看这个巴掌大的便携好物，单手就能操作，40秒搞定，关键今天一杯奶茶钱直接带走，点击下方链接看看！",
        min_length=10,
    )
    scriptCount: int = Field(default=2, ge=1, le=6)
    templateId: Literal["commerceHighlightV1", "comparisonSplitV1", "minimalReviewV1"] = "commerceHighlightV1"
    autoRender: bool = True


class RenderTaskResponse(BaseModel):
    """渲染任务状态与成片信息响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    productId: str
    scriptId: str
    templateId: str
    status: str
    progress: int
    currentStep: str
    ffmpegCommand: str
    logs: list[str]
    errorMessage: str | None
    durationMs: int
    videoUrl: str | None
    coverUrl: str | None
    qcReport: dict | None
    createdAt: datetime
    updatedAt: datetime


class QuickLaunchResponse(BaseModel):
    """一键流水线提交结果"""

    breakdown: BreakdownResponse
    scripts: list[ScriptVariantResponse]
    renderTasks: list[RenderTaskResponse]


# ===================== 分发插件与总览统计模型 =====================


class DistributionCreateRequest(BaseModel):
    """创建分发/归档任务请求（支持立即执行或延迟 N 分钟后台定时触发）"""

    renderTaskId: str
    adapterName: str = "localBundleAdapter"
    accountRef: str = Field(default="default-workspace", min_length=1, max_length=120)
    caption: str = Field(..., min_length=2, max_length=300)
    hashtags: list[str] = Field(default_factory=list)
    scheduledAt: str = Field(default="立即执行")
    delayMinutes: int = Field(default=0, ge=0, le=10080)


class DistributionJobResponse(BaseModel):
    """分发任务响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    renderTaskId: str
    adapterName: str
    accountRef: str
    caption: str
    hashtags: list[str]
    scheduledAt: str
    executeAt: datetime | None = None
    idempotencyKey: str = ""
    retryCount: int = 0
    maxRetries: int = 3
    status: str
    externalPostId: str | None
    resultDetail: dict
    createdAt: datetime


class PublishKitResponse(BaseModel):
    """AI 为成片自动生成的发布标题、话题与挂品摘要包"""

    renderTaskId: str
    productTitle: str
    recommendedTitles: list[str]
    recommendedHashtags: list[str]
    productAnchorSummary: str


class DashboardOverviewResponse(BaseModel):
    """总览工作台聚合指标"""

    totalProducts: int
    highPotentialProducts: int
    totalScripts: int
    completedVideos: int
    activeRenderTasks: int
    scheduledDistributions: int
    totalMediaAssets: int = 0
    avgRenderSeconds: float
    ffmpegCapabilities: dict
    recentRenders: list[RenderTaskResponse]


# ===================== 商品实拍素材资产与投流策略回测模型 =====================


class MediaAssetResponse(BaseModel):
    """商品实拍素材资产响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    productId: str
    fileName: str
    assetType: str
    mediaUrl: str
    thumbUrl: str | None
    durationSec: float
    resolution: str
    fileSizeKb: float
    createdAt: datetime


class StrategyRuleCreateRequest(BaseModel):
    """新建投流自动化策略规则请求"""

    name: str = Field(..., min_length=2, max_length=140)
    ruleType: Literal["stopLoss", "scaleUp", "budgetCap"] = "stopLoss"
    enabled: bool = True
    minSpend: float = Field(default=250.0, ge=0.0)
    roiThreshold: float = Field(default=2.2, ge=0.1, le=30.0)
    minOrders: int = Field(default=0, ge=0)
    budgetAdjustPercent: float = Field(default=-100.0, ge=-100.0, le=200.0)
    description: str = ""


class StrategyRuleResponse(BaseModel):
    """投流策略规则响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    ruleType: str
    enabled: int
    minSpend: float
    roiThreshold: float
    minOrders: int
    budgetAdjustPercent: float
    description: str
    createdAt: datetime


class StrategySimulateRequest(BaseModel):
    """投流策略与多臂老虎机（MAB）离线回测请求"""

    dailyBudget: float = Field(default=2000.0, ge=200.0, le=100000.0)
    days: int = Field(default=14, ge=3, le=30)
    targetRoi: float = Field(default=3.5, ge=1.0, le=15.0)
    enableMabAllocation: bool = True
    seed: int = Field(default=42, ge=1, le=99999)


class StrategyDailyPoint(BaseModel):
    """回测逐日指标点"""

    day: int
    baselineSpend: float
    baselineGmv: float
    baselineRoi: float
    strategySpend: float
    strategyGmv: float
    strategyRoi: float


class CreativeAllocationItem(BaseModel):
    """各脚本风格/模板的 MAB 预算倾斜结果"""

    creativeId: str
    styleTag: str
    templateId: str
    baselineSpend: float
    strategySpend: float
    strategyRoi: float
    orders: int
    status: str


class StrategySimulateResponse(BaseModel):
    """离线回测沙箱完整报告"""

    summary: dict
    dailySeries: list[StrategyDailyPoint]
    creativeBreakdown: list[CreativeAllocationItem]
    auditLogs: list[str]
    feedbackInsights: list[str]


# ===================== 主流大模型接入配置模型 =====================


class LlmProviderSaveRequest(BaseModel):
    """保存并启用主流大模型配置（主流厂商仅需传入 providerId 与 apiKey 即可）"""

    providerId: str = Field(..., min_length=1, max_length=48)
    apiKey: str = Field(default="", max_length=500)
    model: str | None = Field(default=None, max_length=120)
    apiBase: str | None = Field(default=None, max_length=300)
    activate: bool = True


class LlmTestRequest(BaseModel):
    """测试大模型 API Key 连通性请求"""

    providerId: str = Field(..., min_length=1, max_length=48)
    apiKey: str = Field(default="", max_length=500)
    model: str | None = Field(default=None, max_length=120)
    apiBase: str | None = Field(default=None, max_length=300)


class LlmProviderStatusItem(BaseModel):
    """单个主流大模型厂商状态（API Key 已脱敏）"""

    providerId: str
    displayName: str
    region: str
    protocol: str
    defaultBaseUrl: str
    defaultModel: str
    models: list[str]
    keyPlaceholder: str
    docHint: str
    hasApiKey: bool
    maskedApiKey: str
    configuredModel: str
    configuredBaseUrl: str
    isActive: bool


class LlmProvidersOverviewResponse(BaseModel):
    """大模型接入总览"""

    activeProviderId: str
    activeDisplayName: str
    activeModel: str
    usingExternalLlm: bool
    providers: list[LlmProviderStatusItem]


class LlmTestResponse(BaseModel):
    """连通性检测回执"""

    ok: bool
    providerId: str
    model: str
    latencyMs: int
    message: str


# ===================== 全自动工作流模板 & 投放效果回流基因模型 =====================


class WorkflowTemplateCreateRequest(BaseModel):
    """新建可复用全自动带货工作流模板"""

    name: str = Field(..., min_length=2, max_length=140)
    description: str = ""
    minAiScore: float = Field(default=80.0, ge=0.0, le=100.0)
    topProductLimit: int = Field(default=1, ge=1, le=5)
    scriptCountPerProduct: int = Field(default=2, ge=1, le=6)
    styles: list[str] = Field(default_factory=lambda: ["痛点反转", "实测对比"])
    templateId: Literal["commerceHighlightV1", "comparisonSplitV1", "minimalReviewV1"] = "commerceHighlightV1"
    voiceProvider: Literal["auto", "mimoTts", "edgeTts", "offlineSynth"] = "auto"
    autoDistributeAdapter: str = "localBundleAdapter"
    scheduleDelayMinutes: int = Field(default=0, ge=0, le=1440)
    useWinningGene: bool = True


class WorkflowTemplateResponse(BaseModel):
    """工作流模板响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    minAiScore: float
    topProductLimit: int
    scriptCountPerProduct: int
    styles: list[str]
    templateId: str
    voiceProvider: str
    autoDistributeAdapter: str
    scheduleDelayMinutes: int
    useWinningGene: int
    runCount: int
    createdAt: datetime


class WorkflowRunResponse(BaseModel):
    """一键运行工作流模板结果"""

    workflowId: str
    workflowName: str
    matchedProductIds: list[str]
    generatedScriptCount: int
    renderTaskIds: list[str]
    scheduledDistributionCount: int
    geneSummaryUsed: str


class PerformanceRecordCreateRequest(BaseModel):
    """手工录入单条实盘投放效果数据"""

    productTitle: str = Field(..., min_length=1, max_length=200)
    styleTag: str = Field(..., min_length=1, max_length=64)
    templateId: str = "commerceHighlightV1"
    hookSample: str = ""
    impressions: int = Field(default=10000, ge=0)
    clicks: int = Field(default=420, ge=0)
    orders: int = Field(default=18, ge=0)
    gmv: float = Field(default=720.0, ge=0.0)
    adSpend: float = Field(default=160.0, ge=0.0)


class PerformanceRecordResponse(BaseModel):
    """投放效果回流记录响应"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    productTitle: str
    styleTag: str
    templateId: str
    hookSample: str
    impressions: int
    clicks: int
    orders: int
    gmv: float
    adSpend: float
    roi: float
    createdAt: datetime


class WinningGeneProfileResponse(BaseModel):
    """基于回流效果聚合出的高转化内容基因画像"""

    totalRecords: int
    overallRoi: float
    topStyleTag: str
    topTemplateId: str
    styleRanking: list[dict]
    winningHooks: list[str]
    promptInjectionPreview: str


# ===================== 小米 MiMo-TTS 语音合成配置与试听模型 =====================


class TtsConfigSaveRequest(BaseModel):
    """保存 MiMo-TTS 配置请求"""

    apiKey: str = Field(default="", max_length=500)
    apiBase: str | None = Field(default=None, max_length=300)
    model: Literal["mimo-v2.5-tts", "mimo-v2.5-tts-voicedesign", "mimo-v2.5-tts-voiceclone"] = "mimo-v2.5-tts"
    voice: str = Field(default="冰糖", max_length=80)
    voiceDesignPrompt: str = Field(
        default="热情有感染力的年轻女性电商带货主播，语速轻快、情绪饱满、咬字清晰",
        max_length=500,
    )
    optimizeTextPreview: bool = False
    audioFormat: Literal["wav", "mp3"] = "wav"


class TtsConfigResponse(BaseModel):
    """MiMo-TTS 语音配置总览（密钥严格脱敏）"""

    providerId: str
    hasApiKey: bool
    maskedApiKey: str
    apiBase: str
    model: str
    voice: str
    voiceDesignPrompt: str
    voiceCloneSampleName: str
    hasVoiceCloneSample: bool
    optimizeTextPreview: bool
    audioFormat: str
    mimoModels: list[dict]
    mimoVoices: list[dict]
    edgeVoices: list[dict]


class TtsPreviewRequest(BaseModel):
    """实时试听 MiMo-TTS 音色请求"""

    text: str = Field(
        default="姐妹们看过来！这款迷你无线便携榨汁杯 40 秒就能喝上鲜果汁，今天限时只要三十九块九！",
        min_length=2,
        max_length=300,
    )
    model: Literal["mimo-v2.5-tts", "mimo-v2.5-tts-voicedesign", "mimo-v2.5-tts-voiceclone"] | None = None
    voice: str | None = None
    voiceDesignPrompt: str | None = None
    optimizeTextPreview: bool | None = None
    apiKey: str = Field(default="", max_length=500)


class TtsPreviewResponse(BaseModel):
    """实时试听结果"""

    ok: bool
    providerUsed: str
    modelUsed: str
    voiceLabel: str
    audioUrl: str | None = None
    durationSec: float = 0.0
    latencyMs: int = 0
    finalTextPreview: str | None = None
    message: str
