"""MerchFlow V3.0 Agent Harness API 路由

统一暴露三大 Harness 能力：
- 模块 A：6 维确定性 Verifier 质检 & Generate → Verify → Repair 失败自愈闭环
- 模块 B：标准 MCP Server 工具清单、客户端配置模板 & HTTP JSON-RPC 2.0 端点
- 模块 C：多模型端到端自动化评测对比（Eval Harness）与 Markdown 报告
"""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.harness.evalHarness import (
    getEvalPresets,
    listEvalBenchmarkRuns,
    runEvalBenchmark,
    runEvalSuite,
)
from app.harness.mcpServer import (
    MCP_RESOURCES,
    MCP_TOOLS,
    getMcpClientConfigTemplates,
    handleMcpJsonRpc,
)
from app.harness.repairLoop import (
    getHarnessOverview,
    listHarnessRuns,
    runHarnessClosedLoop,
    runHarnessVerifyOnly,
)
from app.models.entities import EvalBenchmarkRun, HarnessRun
from app.models.harnessSchemas import (
    EvalBenchmarkRunResponse,
    EvalRunRequest,
    EvalSuiteRequest,
    HarnessOverviewResponse,
    HarnessRepairRequest,
    HarnessRunResponse,
    VerificationReportResponse,
)

router = APIRouter(prefix="/harness", tags=["V3 Agent Harness 质检与评测基座"])


# ===================== 模块 A：自动质检与自愈闭环 =====================


@router.get("/overview", response_model=HarnessOverviewResponse)
def getOverview(db: Session = Depends(getDb)) -> dict:
    """获取 Harness 全站 Pass@1 率、自愈挽救率、均分与近期闭环追踪"""
    return getHarnessOverview(db, mcpToolCount=len(MCP_TOOLS))


@router.get("/runs", response_model=list[HarnessRunResponse])
def getRuns(
    videoVariantId: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(getDb),
) -> list[HarnessRun]:
    """查询 Harness 自动闭环执行追踪历史"""
    return listHarnessRuns(db, videoVariantId=videoVariantId, limit=limit)


@router.post("/verify/{variantId}", response_model=VerificationReportResponse)
async def verifyVariantEndpoint(
    variantId: str,
    passScoreThreshold: float = Query(default=80.0, ge=40.0, le=100.0),
    db: Session = Depends(getDb),
) -> dict:
    """对单条成片执行 6 维确定性工程 Verifier 质检"""
    try:
        return await runHarnessVerifyOnly(db, variantId, passScoreThreshold=passScoreThreshold)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/repair/{variantId}", response_model=HarnessRunResponse)
async def repairVariantEndpoint(
    variantId: str,
    req: HarnessRepairRequest,
    db: Session = Depends(getDb),
) -> HarnessRun:
    """对单条成片执行 Generate/Verify → Diagnose → Repair → Re-render 自动自愈闭环"""
    try:
        return await runHarnessClosedLoop(
            db=db,
            variantId=variantId,
            maxRepairRounds=req.maxRepairRounds,
            passScoreThreshold=req.passScoreThreshold,
            fastPreview=req.fastPreview,
            bgmTone=req.bgmTone,
            triggerSource="humanDirected" if req.humanFeedback.strip() else "manualRepair",
            forceRerenderFirst=req.forceRerenderFirst,
            humanFeedback=req.humanFeedback,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ===================== 模块 C：多模型 Eval Harness =====================


@router.get("/eval/presets")
def getEvalPresetsEndpoint(db: Session = Depends(getDb)) -> dict:
    """获取当前已配置的厂商模型清单与推荐多模型对比评测组合"""
    return getEvalPresets(db)


@router.get("/eval/runs", response_model=list[EvalBenchmarkRunResponse])
def listEvalRunsEndpoint(
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(getDb),
) -> list[EvalBenchmarkRun]:
    """查询历史多模型自动化评测对比报告"""
    return listEvalBenchmarkRuns(db, limit=limit)


@router.get("/eval/runs/{runId}", response_model=EvalBenchmarkRunResponse)
def getEvalRunDetailEndpoint(runId: str, db: Session = Depends(getDb)) -> EvalBenchmarkRun:
    row = db.get(EvalBenchmarkRun, runId)
    if not row:
        raise HTTPException(status_code=404, detail="评测记录不存在")
    return row


@router.post("/eval/run", response_model=EvalBenchmarkRunResponse)
async def runEvalEndpoint(
    req: EvalRunRequest,
    db: Session = Depends(getDb),
) -> EvalBenchmarkRun:
    """启动一次端到端多模型自动化对比评测并持久化结构化报告"""
    try:
        return await runEvalBenchmark(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/eval/suite", response_model=EvalBenchmarkRunResponse)
async def runEvalSuiteEndpoint(
    req: EvalSuiteRequest,
    db: Session = Depends(getDb),
) -> EvalBenchmarkRun:
    """升级 ②：启动多商品批量 Eval 基准集评测，输出跨商品 Pass@1 / P50 / P95 / 方差汇总报告"""
    try:
        return await runEvalSuite(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ===================== 模块 B：标准 MCP Server 发现与 HTTP JSON-RPC =====================


@router.get("/mcp/tools")
def getMcpToolsMeta() -> dict:
    """列出全部标准 MCP 工具、Resources 以及 Claude Code / Cursor 一键接入配置模板"""
    return {
        "tools": MCP_TOOLS,
        "resources": MCP_RESOURCES,
        "clientConfig": getMcpClientConfigTemplates(),
    }


@router.post("/mcp")
async def mcpJsonRpcEndpoint(payload: dict[str, Any]) -> dict[str, Any]:
    """标准 MCP JSON-RPC 2.0 HTTP 端点（支持 initialize / tools/list / tools/call / resources/read）"""
    resp = await handleMcpJsonRpc(payload)
    if resp is None:
        return {"jsonrpc": "2.0", "result": {"accepted": True}}
    return resp
