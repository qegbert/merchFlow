"""多厂商视频生成大模型配置与 AI 镜头直接入桶 API 路由"""

from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import ClipBucketAsset, VideoProviderConfig
from app.models.v2Schemas import (
    ClipBucketAssetResponse,
    VideoGenerateClipRequest,
    VideoGenerateClipResponse,
    VideoHubOverviewResponse,
    VideoProviderSaveRequest,
    VideoProviderStatusItem,
)
from app.providers.characterSwapProvider import (
    generateCharacterSwapClip,
    listCharacterSwapProviders,
    saveCharacterSwapConfig,
)
from app.providers.llmProvider import maskApiKey
from app.providers.videoProvider import (
    VIDEO_PROVIDER_PRESETS,
    generateVideoClipBytes,
    getVideoPresetOrRaise,
    resolveActiveVideoProvider,
)
from app.services.bucketStudio import uploadClipToBucket

router = APIRouter(prefix="/videoModels", tags=["多厂商视频大模型 (Video Gen Hub)"])


def _buildOverview(db: Session) -> VideoHubOverviewResponse:
    """构造全部 7 大视频模型厂商状态与当前激活模型（密钥严格脱敏）"""
    rows = {r.providerId: r for r in db.scalars(select(VideoProviderConfig)).all()}
    activeCfg = resolveActiveVideoProvider(None, db=db)

    items: list[VideoProviderStatusItem] = []
    for preset in VIDEO_PROVIDER_PRESETS:
        pid = preset["providerId"]
        row = rows.get(pid)
        savedKey = row.apiKey.strip() if row else ""
        hasKey = (pid == "customVideo" and row is not None) or bool(savedKey)
        items.append(
            VideoProviderStatusItem(
                providerId=pid,
                displayName=preset["displayName"],
                region=preset["region"],
                protocol=preset["protocol"],
                supportsImageToVideo=preset["supportsImageToVideo"],
                defaultBaseUrl=preset["defaultBaseUrl"],
                defaultModel=preset["defaultModel"],
                models=preset["models"],
                keyPlaceholder=preset["keyPlaceholder"],
                docHint=preset["docHint"],
                hasApiKey=hasKey,
                maskedApiKey=maskApiKey(savedKey) if savedKey else ("已配置" if hasKey else ""),
                configuredBaseUrl=(row.apiBase if row and row.apiBase else preset["defaultBaseUrl"]),
                configuredModel=(row.model if row and row.model else preset["defaultModel"]),
                aspectRatio=(row.aspectRatio if row and row.aspectRatio else "9:16"),
                durationSec=(row.durationSec if row and row.durationSec else 5),
                resolution=(row.resolution if row and row.resolution else "720p"),
                isActive=bool(activeCfg and activeCfg.providerId == pid),
            )
        )

    return VideoHubOverviewResponse(
        activeProviderId=activeCfg.providerId if activeCfg else "none",
        activeDisplayName=activeCfg.displayName if activeCfg else "未配置（仅使用实拍素材）",
        activeModel=activeCfg.model if activeCfg else "",
        usingVideoModel=activeCfg is not None,
        providers=items,
    )


@router.get("/providers", response_model=VideoHubOverviewResponse)
def listVideoProviders(db: Session = Depends(getDb)) -> VideoHubOverviewResponse:
    """列出全部内置视频大模型厂商及当前配置状态"""
    return _buildOverview(db)


@router.put("/config", response_model=VideoHubOverviewResponse)
def saveVideoProvider(
    req: VideoProviderSaveRequest,
    db: Session = Depends(getDb),
) -> VideoHubOverviewResponse:
    """保存并启用指定视频生成大模型（主流厂商仅需填写 API Key）"""
    try:
        preset = getVideoPresetOrRaise(req.providerId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = db.get(VideoProviderConfig, req.providerId)
    incomingKey = req.apiKey.strip()
    finalKey = incomingKey if incomingKey else (row.apiKey.strip() if row else "")
    if req.providerId != "customVideo" and not finalKey:
        raise HTTPException(status_code=400, detail=f"请先填写 {preset['displayName']} 的 API Key")

    finalModel = (req.model or "").strip() or (row.model if row and row.model else preset["defaultModel"])
    finalBase = (req.apiBase or "").strip() or (row.apiBase if row and row.apiBase else preset["defaultBaseUrl"])

    if req.activate:
        db.execute(update(VideoProviderConfig).values(isActive=0))

    if row is None:
        row = VideoProviderConfig(
            providerId=req.providerId,
            apiKey=finalKey,
            apiBase=finalBase,
            model=finalModel,
            aspectRatio=req.aspectRatio,
            durationSec=req.durationSec,
            resolution=req.resolution,
            isActive=1 if req.activate else 0,
        )
        db.add(row)
    else:
        row.apiKey = finalKey
        row.apiBase = finalBase
        row.model = finalModel
        row.aspectRatio = req.aspectRatio
        row.durationSec = req.durationSec
        row.resolution = req.resolution
        if req.activate:
            row.isActive = 1

    db.commit()
    return _buildOverview(db)


@router.post("/activate/{providerId}", response_model=VideoHubOverviewResponse)
def activateVideoProvider(providerId: str, db: Session = Depends(getDb)) -> VideoHubOverviewResponse:
    """一键切换当前激活视频大模型，传 none 则停用仅用本地实拍"""
    if providerId == "none":
        db.execute(update(VideoProviderConfig).values(isActive=0))
        db.commit()
        return _buildOverview(db)

    try:
        getVideoPresetOrRaise(providerId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = db.get(VideoProviderConfig, providerId)
    if not row or (providerId != "customVideo" and not row.apiKey.strip()):
        raise HTTPException(status_code=400, detail="请先配置该视频厂商的 API Key 后再启用")

    db.execute(update(VideoProviderConfig).values(isActive=0))
    row.isActive = 1
    db.commit()
    return _buildOverview(db)


@router.delete("/config/{providerId}", response_model=VideoHubOverviewResponse)
def clearVideoProvider(providerId: str, db: Session = Depends(getDb)) -> VideoHubOverviewResponse:
    """清除指定视频大模型厂商已保存的 API Key"""
    row = db.get(VideoProviderConfig, providerId)
    if row:
        db.delete(row)
        db.commit()
    return _buildOverview(db)


@router.post("/generateClip", response_model=VideoGenerateClipResponse)
async def generateAiVideoClipToBucket(
    req: VideoGenerateClipRequest,
    db: Session = Depends(getDb),
) -> VideoGenerateClipResponse:
    """调用已配置的视频大模型生成动态镜头 MP4 并自动存入指定商品的 5 槽位分桶库"""
    cfg = resolveActiveVideoProvider(req.providerId, db=db)
    if not cfg:
        raise HTTPException(
            status_code=400,
            detail="尚未配置视频生成大模型 API Key，请先在右上角「AI 中心 -> 视频大模型」中配置",
        )

    refImagePath: Path | None = None
    if req.referenceClipId:
        refClip = db.get(ClipBucketAsset, req.referenceClipId)
        if refClip and refClip.assetType == "image" and Path(refClip.filePath).exists():
            refImagePath = Path(refClip.filePath)

    try:
        taskId, mp4Bytes = await generateVideoClipBytes(
            cfg=cfg,
            prompt=req.prompt,
            referenceImagePath=refImagePath,
            aspectRatio=req.aspectRatio,
            durationSec=req.durationSec,
        )
        clip = uploadClipToBucket(
            db=db,
            productId=req.productId,
            bucketType=req.bucketType,
            originalFilename=f"AI_{cfg.providerId}_{taskId[:8]}.mp4",
            contentBytes=mp4Bytes,
            sourceType="aiVideoGen",
        )
        return VideoGenerateClipResponse(
            ok=True,
            providerUsed=cfg.displayName,
            modelUsed=cfg.model,
            taskId=taskId,
            clip=ClipBucketAssetResponse.model_validate(clip),
            message=f"已由 {cfg.displayName} ({cfg.model}) 生成 {clip.durationSec}s 动态镜头并归入 {req.bucketType} 桶",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"视频生成失败：{exc}") from exc


# ===================== P2 视频角色替换 & 账号专属主播对口型复刻 =====================


class CharacterSwapConfigRequest(BaseModel):
    """保存并启用视频换人 / 对口型驱动引擎"""

    providerId: str = Field(..., min_length=1, max_length=48)
    apiKey: str = Field(default="", max_length=500)
    apiBase: str | None = Field(default=None, max_length=300)
    model: str | None = Field(default=None, max_length=140)
    activate: bool = True


class CharacterSwapGenerateRequest(BaseModel):
    """执行视频换人或账号专属主播对口型复刻并直接入桶"""

    productId: str
    accountId: str
    bucketType: str = "hook"
    mode: str = "lipSync"  # lipSync / characterSwap
    sourceClipId: str | None = None
    narration: str = Field(default="", max_length=300)
    prompt: str = Field(default="", max_length=500)
    providerId: str | None = None


@router.get("/characterSwap/providers")
def getCharacterSwapProviders(db: Session = Depends(getDb)) -> dict:
    """列出全部角色替换与对口型引擎（含 ComfyUI SAM2+Wan-VACE 锁商品工作流模板）"""
    return listCharacterSwapProviders(db)


@router.put("/characterSwap/config")
def putCharacterSwapConfig(
    req: CharacterSwapConfigRequest,
    db: Session = Depends(getDb),
) -> dict:
    """保存并激活视频换人/对口型引擎配置"""
    try:
        return saveCharacterSwapConfig(
            db=db,
            providerId=req.providerId,
            apiKey=req.apiKey,
            apiBase=req.apiBase,
            model=req.model,
            activate=req.activate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/characterSwap/generate")
async def generateCharacterSwapEndpoint(
    req: CharacterSwapGenerateRequest,
    db: Session = Depends(getDb),
) -> dict:
    """执行整段视频角色替换或账号主播对口型复刻，生成的 MP4 自动归入 5 桶镜头库"""
    try:
        res = await generateCharacterSwapClip(
            db=db,
            productId=req.productId,
            accountId=req.accountId,
            bucketType=req.bucketType,
            mode=req.mode,
            sourceClipId=req.sourceClipId,
            narration=req.narration,
            prompt=req.prompt,
            providerId=req.providerId,
        )
        return {
            "ok": res["ok"],
            "providerUsed": res["providerUsed"],
            "modelUsed": res["modelUsed"],
            "mode": res["mode"],
            "clip": ClipBucketAssetResponse.model_validate(res["clip"]).model_dump(),
            "message": res["message"],
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
