"""MerchFlow V3.0 Agent Harness Pydantic 协议模型

覆盖：
- 模块 A：6 维确定性 Verifier 报告与 Generate → Verify → Repair 自愈闭环
- 模块 B：标准 MCP Server 工具清单与 JSON-RPC 协议响应
- 模块 C：多模型端到端自动化评测对比（Eval Harness）
"""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


# ===================== 模块 A：确定性 Verifier 与自愈闭环 =====================


class VerifierCheckItem(BaseModel):
    """单项确定性工程质检明细"""

    checkId: str
    name: str
    weight: float
    score: float
    passed: bool
    blocking: bool = False
    detail: str
    metrics: dict = Field(default_factory=dict)
    suggestions: list[str] = Field(default_factory=list)


class VerificationReportResponse(BaseModel):
    """单条成片的 6 维确定性质检报告"""

    videoVariantId: str
    passed: bool
    totalScore: float
    passScoreThreshold: float
    blockingFailures: list[str] = Field(default_factory=list)
    warningIssues: list[str] = Field(default_factory=list)
    checks: list[VerifierCheckItem] = Field(default_factory=list)
    checkedAt: str


class HarnessRepairRequest(BaseModel):
    """触发自动质检与失败自愈重渲闭环请求（支持携带运营人工审片打回批注定向自愈）"""

    maxRepairRounds: int = Field(default=2, ge=0, le=5)
    passScoreThreshold: float = Field(default=80.0, ge=40.0, le=100.0)
    fastPreview: bool = True
    bgmTone: Literal["upbeat", "warm", "minimal"] = "upbeat"
    forceRerenderFirst: bool = False
    humanFeedback: str = Field(default="", max_length=300)


class HarnessRunResponse(BaseModel):
    """Harness 自动闭环执行追踪记录"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    videoVariantId: str
    triggerSource: str
    maxRepairRounds: int
    passScoreThreshold: float
    finalStatus: str
    initialScore: float
    finalScore: float
    attemptCount: int
    repaired: int
    totalDurationMs: int
    trace: list[dict]
    summary: str
    createdAt: datetime


class HarnessOverviewResponse(BaseModel):
    """Harness 监控总览指标"""

    totalCheckedVariants: int
    passedFirstTryCount: int
    repairedCount: int
    needsAttentionCount: int
    passAt1Rate: float
    finalPassRate: float
    avgHarnessScore: float
    totalHarnessRuns: int
    totalEvalRuns: int
    mcpToolCount: int
    recentRuns: list[HarnessRunResponse]


# ===================== 模块 C：多模型 Eval Harness 自动化评测 =====================


class EvalCandidateSpec(BaseModel):
    """单个评测候选组合（文本模型 + 语音引擎 + V2 版式）"""

    label: str = Field(..., min_length=2, max_length=120)
    llmProviderId: str = Field(default="local", max_length=48)  # local / active / deepseek / qwen / ...
    llmModel: str | None = Field(default=None, max_length=120)
    ttsProviderId: str = Field(default="edgeTts", max_length=48)  # active / mimo / edgeTts / local / ...
    ttsModel: str | None = Field(default=None, max_length=120)
    ttsVoice: str | None = Field(default=None, max_length=120)
    templateId: Literal["hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"] = "hookTopBarV2"


class EvalRunRequest(BaseModel):
    """启动单商品多模型对比评测请求"""

    name: str = Field(default="", max_length=160)
    productId: str | None = None
    accountId: str | None = None
    includeRepairLoop: bool = True
    maxRepairRounds: int = Field(default=1, ge=0, le=3)
    passScoreThreshold: float = Field(default=80.0, ge=50.0, le=100.0)
    fastPreview: bool = True
    candidates: list[EvalCandidateSpec] = Field(default_factory=list, max_length=8)


class EvalSuiteRequest(BaseModel):
    """升级 ②：多商品批量 Eval 基准集评测请求（聚合统计跨商品 Pass@1 / P50 / P95 / 方差 / 总成本）"""

    name: str = Field(default="", max_length=160)
    productIds: list[str] = Field(default_factory=list, max_length=6)
    maxProducts: int = Field(default=3, ge=1, le=6)
    accountId: str | None = None
    includeRepairLoop: bool = True
    maxRepairRounds: int = Field(default=1, ge=0, le=3)
    passScoreThreshold: float = Field(default=80.0, ge=50.0, le=100.0)
    fastPreview: bool = True
    candidates: list[EvalCandidateSpec] = Field(default_factory=list, max_length=6)


class EvalCandidateResult(BaseModel):
    """单个候选组合的端到端真实评测结果"""

    rank: int = 0
    label: str
    llmProviderId: str
    llmUsedLabel: str
    ttsProviderId: str
    ttsUsedLabel: str
    templateId: str
    status: Literal["passed", "repaired", "failed", "skipped"]
    passAt1: bool
    passFinal: bool
    initialScore: float
    finalScore: float
    repairAttempts: int
    scriptLatencyMs: int
    renderLatencyMs: int
    verifyLatencyMs: int
    totalLatencyMs: int
    estimatedCostCny: float
    costBasis: str
    complianceIssuesFound: int
    outputDurationSec: float
    fileSizeKb: float
    sampleVideoUrl: str | None = None
    sampleCoverUrl: str | None = None
    variantId: str | None = None
    checksSummary: list[dict] = Field(default_factory=list)
    note: str = ""


class EvalBenchmarkRunResponse(BaseModel):
    """多模型自动化评测对比完整报告"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    productId: str
    productTitle: str
    accountId: str
    status: str
    includeRepairLoop: int
    passScoreThreshold: float
    candidateCount: int
    winnerLabel: str
    results: list[dict]
    markdownReport: str
    totalDurationMs: int
    createdAt: datetime
