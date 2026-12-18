"""主流大模型厂商配置、切换与连通性测试 API 路由"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import LlmProviderConfig
from app.models.schemas import (
    LlmProviderSaveRequest,
    LlmProviderStatusItem,
    LlmProvidersOverviewResponse,
    LlmTestRequest,
    LlmTestResponse,
)
from app.providers.llmProvider import (
    LLM_PROVIDER_PRESETS,
    ResolvedLlmConfig,
    getPresetOrRaise,
    llmRouter,
    maskApiKey,
    resolveActiveLlmConfig,
)

router = APIRouter(prefix="/llm", tags=["大模型接入"])


def _buildOverview(db: Session) -> LlmProvidersOverviewResponse:
    """汇总所有主流大模型厂商预设与已保存配置（脱敏后返回）"""
    rows = list(db.scalars(select(LlmProviderConfig)).all())
    rowMap = {row.providerId: row for row in rows}
    activeCfg = resolveActiveLlmConfig(db)

    items: list[LlmProviderStatusItem] = []
    for preset in LLM_PROVIDER_PRESETS:
        pid = preset["providerId"]
        row = rowMap.get(pid)
        savedKey = row.apiKey.strip() if row else ""
        items.append(
            LlmProviderStatusItem(
                providerId=pid,
                displayName=preset["displayName"],
                region=preset["region"],
                protocol=preset["protocol"],
                defaultBaseUrl=preset["defaultBaseUrl"],
                defaultModel=preset["defaultModel"],
                models=preset["models"],
                keyPlaceholder=preset["keyPlaceholder"],
                docHint=preset["docHint"],
                hasApiKey=bool(savedKey),
                maskedApiKey=maskApiKey(savedKey),
                configuredModel=(row.model if row and row.model else preset["defaultModel"]),
                configuredBaseUrl=(row.apiBase if row and row.apiBase else preset["defaultBaseUrl"]),
                isActive=bool(activeCfg and activeCfg.providerId == pid),
            )
        )

    return LlmProvidersOverviewResponse(
        activeProviderId=activeCfg.providerId if activeCfg else "builtin",
        activeDisplayName=activeCfg.displayName if activeCfg else "内置本地结构化引擎（免 Key）",
        activeModel=activeCfg.model if activeCfg else "local-template-v1",
        usingExternalLlm=activeCfg is not None,
        providers=items,
    )


@router.get("/providers", response_model=LlmProvidersOverviewResponse)
def listLlmProviders(db: Session = Depends(getDb)) -> LlmProvidersOverviewResponse:
    """获取所有内置主流大模型厂商列表及当前生效状态"""
    return _buildOverview(db)


@router.put("/config", response_model=LlmProvidersOverviewResponse)
def saveLlmConfig(
    req: LlmProviderSaveRequest,
    db: Session = Depends(getDb),
) -> LlmProvidersOverviewResponse:
    """保存指定大模型厂商的 API Key 并即时启用（主流厂商无需填写 Base URL 与模型名）"""
    try:
        preset = getPresetOrRaise(req.providerId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = db.get(LlmProviderConfig, req.providerId)
    incomingKey = req.apiKey.strip()
    finalKey = incomingKey if incomingKey else (row.apiKey.strip() if row else "")
    if not finalKey:
        raise HTTPException(status_code=400, detail="请先填写该厂商的 API Key")

    finalModel = (req.model or "").strip() or (row.model if row and row.model else preset["defaultModel"])
    finalBase = (req.apiBase or "").strip() or (row.apiBase if row and row.apiBase else preset["defaultBaseUrl"])

    if req.activate:
        db.execute(update(LlmProviderConfig).values(isActive=0))

    if row is None:
        row = LlmProviderConfig(
            providerId=req.providerId,
            apiKey=finalKey,
            model=finalModel,
            apiBase=finalBase,
            isActive=1 if req.activate else 0,
        )
        db.add(row)
    else:
        row.apiKey = finalKey
        row.model = finalModel
        row.apiBase = finalBase
        if req.activate:
            row.isActive = 1

    db.commit()
    return _buildOverview(db)


@router.post("/activate/{providerId}", response_model=LlmProvidersOverviewResponse)
def activateLlmProvider(providerId: str, db: Session = Depends(getDb)) -> LlmProvidersOverviewResponse:
    """一键切换当前激活的大模型厂商，传入 builtin 则切回内置免 Key 引擎"""
    if providerId == "builtin":
        db.execute(update(LlmProviderConfig).values(isActive=0))
        db.commit()
        return _buildOverview(db)

    try:
        getPresetOrRaise(providerId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = db.get(LlmProviderConfig, providerId)
    if not row or not row.apiKey.strip():
        raise HTTPException(status_code=400, detail="请先为该厂商填写 API Key 后再启用")

    db.execute(update(LlmProviderConfig).values(isActive=0))
    row.isActive = 1
    db.commit()
    return _buildOverview(db)


@router.delete("/config/{providerId}", response_model=LlmProvidersOverviewResponse)
def clearLlmProviderConfig(providerId: str, db: Session = Depends(getDb)) -> LlmProvidersOverviewResponse:
    """清除指定厂商已保存的 API Key"""
    row = db.get(LlmProviderConfig, providerId)
    if row:
        db.delete(row)
        db.commit()
    return _buildOverview(db)


@router.post("/test", response_model=LlmTestResponse)
async def testLlmProvider(
    req: LlmTestRequest,
    db: Session = Depends(getDb),
) -> LlmTestResponse:
    """对输入或已保存的 API Key 发起最小开销连通性测试"""
    try:
        preset = getPresetOrRaise(req.providerId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = db.get(LlmProviderConfig, req.providerId)
    apiKey = req.apiKey.strip() or (row.apiKey.strip() if row else "")
    if not apiKey:
        raise HTTPException(status_code=400, detail="请输入 API Key 后再测试连通性")

    model = (req.model or "").strip() or (row.model if row and row.model else preset["defaultModel"])
    apiBase = (req.apiBase or "").strip() or (row.apiBase if row and row.apiBase else preset["defaultBaseUrl"])

    cfg = ResolvedLlmConfig(
        providerId=req.providerId,
        displayName=preset["displayName"],
        protocol=preset["protocol"],
        apiBase=apiBase,
        apiKey=apiKey,
        model=model,
    )
    ok, latencyMs, message = await llmRouter.testConnection(cfg)
    return LlmTestResponse(
        ok=ok,
        providerId=req.providerId,
        model=model,
        latencyMs=latencyMs,
        message=message,
    )
