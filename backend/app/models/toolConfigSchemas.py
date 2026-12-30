"""统一配置与自由工具中心 Pydantic 协议模型"""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


# ===================== 1. 系统运行参数与功能开关 =====================


class FeatureFlagsModel(BaseModel):
    """前端功能模块与隐私运行模式自由开关"""

    enableDiscovery: bool = True
    enableCharacterSwap: bool = True
    enableHarnessLab: bool = True
    enableOfflineOnlyMode: bool = False


class SystemToolSettingResponse(BaseModel):
    """系统运行参数、媒体工具链与质检预算配置回执"""

    ffmpegBin: str = "ffmpeg"
    ffprobeBin: str = "ffprobe"
    whisperBin: str = "whisper"
    defaultResolution: Literal["540p", "1080p"] = "540p"
    defaultFps: int = 24
    maxRenderConcurrency: int = 2
    defaultExportDir: str = ""
    enableAutoRepair: bool = True
    defaultPassScore: float = 80.0
    maxRepairRounds: int = 2
    enableVlmVisualCheck: bool = True
    defaultBudgetCapCny: float = 10.0
    minExperimentImpressions: int = 500
    featureFlags: FeatureFlagsModel = Field(default_factory=FeatureFlagsModel)
    updatedAt: datetime | None = None


class SystemToolSettingUpdateRequest(BaseModel):
    """更新系统运行参数与模块开关"""

    ffmpegBin: str | None = Field(default=None, min_length=1, max_length=260)
    ffprobeBin: str | None = Field(default=None, min_length=1, max_length=260)
    whisperBin: str | None = Field(default=None, min_length=1, max_length=260)
    defaultResolution: Literal["540p", "1080p"] | None = None
    defaultFps: int | None = Field(default=None, ge=15, le=60)
    maxRenderConcurrency: int | None = Field(default=None, ge=1, le=8)
    defaultExportDir: str | None = Field(default=None, max_length=360)
    enableAutoRepair: bool | None = None
    defaultPassScore: float | None = Field(default=None, ge=50.0, le=98.0)
    maxRepairRounds: int | None = Field(default=None, ge=0, le=5)
    enableVlmVisualCheck: bool | None = None
    defaultBudgetCapCny: float | None = Field(default=None, ge=0.0, le=10000.0)
    minExperimentImpressions: int | None = Field(default=None, ge=10, le=100000)
    featureFlags: FeatureFlagsModel | None = None


# ===================== 2. 独立 ASR 语音转写工具配置 =====================


class AsrProviderStatusItem(BaseModel):
    """单个 ASR 语音转写引擎状态（密钥严格脱敏）"""

    providerId: str
    displayName: str
    region: str
    requiresApiKey: bool
    defaultBaseUrl: str
    defaultModel: str
    models: list[dict]
    keyPlaceholder: str
    docHint: str
    hasApiKey: bool
    maskedApiKey: str
    configuredBaseUrl: str
    configuredModel: str
    language: str
    isActive: bool


class AsrHubOverviewResponse(BaseModel):
    """ASR 语音转写工具中心总览"""

    activeProviderId: str
    activeDisplayName: str
    activeModel: str
    ready: bool
    localWhisperAvailable: bool
    providers: list[AsrProviderStatusItem]


class AsrProviderSaveRequest(BaseModel):
    """保存并启用任意 ASR 语音转写工具"""

    providerId: str = Field(..., min_length=1, max_length=48)
    apiKey: str = Field(default="", max_length=500)
    apiBase: str | None = Field(default=None, max_length=300)
    model: str | None = Field(default=None, max_length=140)
    language: str = Field(default="zh", max_length=24)
    activate: bool = True


# ===================== 3. 用户自由配置的自定义外部工具 =====================


CustomToolCategory = Literal["webhook", "notify", "httpApi", "workflow"]
CustomToolMethod = Literal["GET", "POST", "PUT"]
CustomToolEvent = Literal[
    "manual",
    "onVariantApproved",
    "onScheduleExported",
    "onWinnerDetected",
]


class CustomToolCreateRequest(BaseModel):
    """用户新建自定义外部工具请求"""

    name: str = Field(..., min_length=2, max_length=140)
    toolKey: str = Field(default="", max_length=80)
    category: CustomToolCategory = "webhook"
    description: str = Field(default="", max_length=360)
    method: CustomToolMethod = "POST"
    endpointUrl: str = Field(..., min_length=8, max_length=500)
    headersJson: dict[str, str] = Field(default_factory=dict)
    payloadTemplate: str = Field(default="", max_length=8000)
    triggerEvents: list[CustomToolEvent] = Field(default_factory=lambda: ["manual"])
    timeoutSec: int = Field(default=12, ge=2, le=60)
    exposeToMcp: bool = True
    enabled: bool = True


class CustomToolUpdateRequest(BaseModel):
    """用户更新自定义外部工具请求"""

    name: str | None = Field(default=None, min_length=2, max_length=140)
    category: CustomToolCategory | None = None
    description: str | None = Field(default=None, max_length=360)
    method: CustomToolMethod | None = None
    endpointUrl: str | None = Field(default=None, min_length=8, max_length=500)
    headersJson: dict[str, str] | None = None
    payloadTemplate: str | None = Field(default=None, max_length=8000)
    triggerEvents: list[CustomToolEvent] | None = None
    timeoutSec: int | None = Field(default=None, ge=2, le=60)
    exposeToMcp: bool | None = None
    enabled: bool | None = None


class CustomToolResponse(BaseModel):
    """自定义外部工具回执（敏感请求头自动脱敏）"""

    id: str
    toolKey: str
    name: str
    category: str
    description: str
    method: str
    endpointUrl: str
    maskedHeaders: dict[str, str]
    headerKeys: list[str]
    payloadTemplate: str
    triggerEvents: list[str]
    timeoutSec: int
    exposeToMcp: bool
    enabled: bool
    lastTestStatus: str
    lastTestMessage: str
    lastTestedAt: datetime | None = None
    createdAt: datetime | None = None


class CustomToolInvokeRequest(BaseModel):
    """手动测试或按上下文变量触发自定义工具"""

    variables: dict[str, str | int | float | bool] = Field(default_factory=dict)
    dryRun: bool = False


class CustomToolInvokeResponse(BaseModel):
    """自定义工具执行回执"""

    ok: bool
    toolId: str
    toolKey: str
    toolName: str
    dryRun: bool = False
    httpStatus: int | None = None
    latencyMs: int = 0
    renderedPayload: str = ""
    responsePreview: str = ""
    message: str


class CustomToolTemplateItem(BaseModel):
    """开箱即用的自定义工具快速模板"""

    templateId: str
    name: str
    category: CustomToolCategory
    description: str
    method: CustomToolMethod
    endpointPlaceholder: str
    headersTemplate: dict[str, str]
    payloadTemplate: str
    triggerEvents: list[CustomToolEvent]


# ===================== 4. 环境诊断与配置导入导出 =====================


class DiagnosticCheckItem(BaseModel):
    """单条运行环境或工具诊断项"""

    checkId: str
    name: str
    status: Literal["ok", "warn", "error"]
    detail: str
    fixHint: str = ""


class ToolStackStatusItem(BaseModel):
    """内置与扩展工具栈状态摘要"""

    toolType: str
    label: str
    activeEngine: str
    ready: bool
    modeHint: str


class EnvironmentDiagnosticsResponse(BaseModel):
    """一键环境与全工具链健康诊断结果"""

    overallStatus: Literal["healthy", "degraded", "actionRequired"]
    offlineOnlyMode: bool
    checkedAt: str
    checks: list[DiagnosticCheckItem]
    toolStack: list[ToolStackStatusItem]
    diskFreeGb: float
    customToolsEnabledCount: int


class ConfigExportBundle(BaseModel):
    """安全脱敏配置导出清单（绝不含任何明文 API Key 或 Authorization Token）"""

    schemaVersion: str = "merchflow.config.v1"
    exportedAt: str
    securityNotice: str = "已自动剥离全部 API Key 与敏感请求头，可安全分享或跨机导入；导入后仅需重新填写密钥即可。"
    systemSettings: SystemToolSettingResponse
    activeProviders: dict[str, dict]
    customTools: list[dict]


class ConfigImportRequest(BaseModel):
    """从脱敏配置 JSON 导入系统参数与自定义工具模板"""

    bundle: dict
    overwriteExistingTools: bool = False


class ConfigImportResponse(BaseModel):
    """配置导入回执"""

    ok: bool
    updatedSystemSettings: bool
    importedCustomTools: int
    skippedCustomTools: int
    notes: list[str]
