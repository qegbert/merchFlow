"""MerchFlow V2.0 运营级 API 路由

涵盖：今日作战台、账号矩阵、5 槽位分桶镜头库与长原片自动切镜、
矩阵去重混剪、爆款一键追裂、高速审片、错峰排期日历导出与单视频真实归因对账。
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import AccountProfile, ClipBucketAsset, ScheduleSlot, VideoPerformance, VideoVariant
from app.models.v2Schemas import (
    AccountCreateRequest,
    AccountProfileResponse,
    AutoSplitResponse,
    ClipBucketAssetResponse,
    ClipBucketUpdateRequest,
    CsvReconcileResponse,
    ForkWinnerRequest,
    MatrixBatchGenerateRequest,
    OpsCockpitResponse,
    ScheduleAutoFillRequest,
    ScheduleExportResponse,
    ScheduleManualAssignRequest,
    ScheduleSlotResponse,
    VideoPerformanceCreateRequest,
    VideoPerformanceResponse,
    VideoReviewRequest,
    VideoVariantResponse,
)
from app.providers.asrProvider import breakdownReferenceVideoWithAsr, getAsrProviderStatus
from app.services.accountMatrix import (
    createAccount,
    deleteAccount,
    listAccounts,
    toggleAccount,
    updateAccount,
)
from app.services.bucketStudio import (
    BUCKET_LABELS,
    autoSplitLongVideoToBuckets,
    deleteBucketClip,
    forkWinnerVariant,
    generateMatrixVariants,
    listBucketClips,
    updateClipBucket,
    uploadClipToBucket,
)
from app.services.renderEngineV2 import V2_TEMPLATES
from app.services.reviewAndSchedule import (
    assignScheduleSlot,
    autoFillScheduleSlots,
    computeV2WinningGeneInsights,
    deleteScheduleSlot,
    exportScheduleBundles,
    getOpsCockpitOverview,
    listScheduleSlots,
    listVideoPerformances,
    listVideoVariants,
    reconcilePlatformPerformanceCsv,
    recordVideoPerformance,
    reviewVideoVariant,
)

router = APIRouter(prefix="/v2", tags=["V2 真实运营作战台"])


# ===================== 今日作战台 & 元数据 =====================


@router.get("/cockpit", response_model=OpsCockpitResponse)
def getCockpit(db: Session = Depends(getDb)) -> OpsCockpitResponse:
    """获取今日作战台实时指标（待审片、账号排期缺口、爆款追裂榜）"""
    return getOpsCockpitOverview(db)


@router.get("/meta")
def getV2Meta() -> dict:
    """返回 V2 无遮挡成片版式与 5 槽位分桶定义"""
    return {
        "templates": V2_TEMPLATES,
        "buckets": [{"id": k, "label": v} for k, v in BUCKET_LABELS.items()],
    }


# ===================== 账号矩阵 =====================


@router.get("/accounts", response_model=list[AccountProfileResponse])
def getAccounts(db: Session = Depends(getDb)) -> list[AccountProfile]:
    return listAccounts(db)


@router.post("/accounts", response_model=AccountProfileResponse)
def addAccount(req: AccountCreateRequest, db: Session = Depends(getDb)) -> AccountProfile:
    return createAccount(db, req)


@router.put("/accounts/{accountId}", response_model=AccountProfileResponse)
def editAccount(
    accountId: str,
    req: AccountCreateRequest,
    db: Session = Depends(getDb),
) -> AccountProfile:
    acc = updateAccount(db, accountId, req)
    if not acc:
        raise HTTPException(status_code=404, detail="账号不存在")
    return acc


@router.post("/accounts/{accountId}/toggle", response_model=AccountProfileResponse)
def switchAccount(accountId: str, db: Session = Depends(getDb)) -> AccountProfile:
    acc = toggleAccount(db, accountId)
    if not acc:
        raise HTTPException(status_code=404, detail="账号不存在")
    return acc


@router.delete("/accounts/{accountId}")
def removeAccount(accountId: str, db: Session = Depends(getDb)) -> dict:
    if not deleteAccount(db, accountId):
        raise HTTPException(status_code=404, detail="账号不存在")
    return {"deleted": True, "accountId": accountId}


# ===================== 5 槽位分桶镜头库 & 长原片自动切镜 =====================


@router.get("/campaigns/{productId}/clips", response_model=list[ClipBucketAssetResponse])
def getCampaignClips(productId: str, db: Session = Depends(getDb)) -> list[ClipBucketAsset]:
    return listBucketClips(db, productId)


@router.post("/campaigns/{productId}/clips/upload", response_model=ClipBucketAssetResponse)
async def uploadCampaignClip(
    productId: str,
    bucketType: str = Form(default="demo"),
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> ClipBucketAsset:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="上传文件不能为空")
    try:
        return uploadClipToBucket(
            db=db,
            productId=productId,
            bucketType=bucketType,
            originalFilename=file.filename or "clip.mp4",
            contentBytes=raw,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/campaigns/{productId}/clips/autoSplit", response_model=AutoSplitResponse)
async def autoSplitLongVideo(
    productId: str,
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> AutoSplitResponse:
    """上传长实拍原视频，FFmpeg 自动按场景切镜拆条并自动分发进 5 槽位分桶"""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="视频文件不能为空")
    try:
        clips = autoSplitLongVideoToBuckets(
            db=db,
            productId=productId,
            originalFilename=file.filename or "rawLongVideo.mp4",
            videoBytes=raw,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return AutoSplitResponse(
        createdCount=len(clips),
        clips=[ClipBucketAssetResponse.model_validate(c) for c in clips],
    )


@router.get("/asr/providers")
def getAsrStatus(db: Session = Depends(getDb)) -> dict:
    """升级 ③：查询当前自动复用的多厂商 ASR 语音转写引擎状态"""
    return getAsrProviderStatus(db)


@router.post("/campaigns/{productId}/breakdownVideo")
async def breakdownCampaignReferenceVideo(
    productId: str,
    file: UploadFile = File(...),
    fallbackTranscript: str = Form(default=""),
    alsoSplitToBuckets: bool = Form(default=True),
    db: Session = Depends(getDb),
) -> dict:
    """升级 ③：上传参考爆款 MP4/MOV/音频 → FFmpeg 抽音轨 → ASR 语音转文字 → 4 段结构拆解（可选同步切镜入 5 桶）"""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="上传文件不能为空")
    try:
        return await breakdownReferenceVideoWithAsr(
            db=db,
            productId=productId,
            originalFilename=file.filename or "referenceViral.mp4",
            mediaBytes=raw,
            fallbackTranscript=fallbackTranscript,
            alsoSplitToBuckets=alsoSplitToBuckets,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/clips/{clipId}", response_model=ClipBucketAssetResponse)
def moveClipBucket(
    clipId: str,
    req: ClipBucketUpdateRequest,
    db: Session = Depends(getDb),
) -> ClipBucketAsset:
    clip = updateClipBucket(db, clipId, req.bucketType)
    if not clip:
        raise HTTPException(status_code=404, detail="镜头不存在")
    return clip


@router.delete("/clips/{clipId}")
def removeClip(clipId: str, db: Session = Depends(getDb)) -> dict:
    if not deleteBucketClip(db, clipId):
        raise HTTPException(status_code=404, detail="镜头不存在")
    return {"deleted": True, "clipId": clipId}


# ===================== 矩阵去重批量混剪、爆款追裂与高速审片 =====================


@router.get("/variants", response_model=list[VideoVariantResponse])
def getVariants(
    reviewStatus: str | None = Query(default=None),
    productId: str | None = Query(default=None),
    accountId: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> list[VideoVariant]:
    return listVideoVariants(db, reviewStatus=reviewStatus, productId=productId, accountId=accountId)


@router.post("/variants/batchGenerate", response_model=list[VideoVariantResponse])
async def batchGenerateMatrix(
    req: MatrixBatchGenerateRequest,
    db: Session = Depends(getDb),
) -> list[VideoVariant]:
    """一键按多账号人设、专属语音与 5 桶镜头去重组合批量渲染成片"""
    try:
        return await generateMatrixVariants(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/variants/{variantId}/forkWinner", response_model=list[VideoVariantResponse])
async def forkWinner(
    variantId: str,
    req: ForkWinnerRequest,
    db: Session = Depends(getDb),
) -> list[VideoVariant]:
    """锁定爆款单视频的首镜头与高停留钩子，一键追裂多条去重衍生追投版"""
    try:
        return await forkWinnerVariant(db, variantId, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/variants/{variantId}/review", response_model=VideoVariantResponse)
def submitVideoReview(
    variantId: str,
    req: VideoReviewRequest,
    db: Session = Depends(getDb),
) -> VideoVariant:
    row = reviewVideoVariant(db, variantId, req)
    if not row:
        raise HTTPException(status_code=404, detail="视频不存在")
    return row


# ===================== 错峰排期日历与结构化打包导出 =====================


@router.get("/schedule", response_model=list[ScheduleSlotResponse])
def getSchedule(
    startDate: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> list[ScheduleSlot]:
    return listScheduleSlots(db, startDate=startDate)


@router.post("/schedule/autoFill", response_model=list[ScheduleSlotResponse])
def autoFillSchedule(
    req: ScheduleAutoFillRequest,
    db: Session = Depends(getDb),
) -> list[ScheduleSlot]:
    """一键将全部已过审视频按账号黄金时段与 24h 防撞车规则自动错峰填槽"""
    return autoFillScheduleSlots(db, req)


@router.post("/schedule/assign", response_model=ScheduleSlotResponse)
def manualAssignSchedule(
    req: ScheduleManualAssignRequest,
    db: Session = Depends(getDb),
) -> ScheduleSlot:
    try:
        return assignScheduleSlot(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/schedule/{slotId}")
def removeSchedule(slotId: str, db: Session = Depends(getDb)) -> dict:
    if not deleteScheduleSlot(db, slotId):
        raise HTTPException(status_code=404, detail="排期槽位不存在")
    return {"deleted": True, "slotId": slotId}


@router.post("/schedule/export", response_model=ScheduleExportResponse)
def exportSchedule(
    publishDate: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> ScheduleExportResponse:
    """按「日期 / 账号名 / 时段_对账码」打包导出待发布 MP4、封面与发布文案 TXT"""
    return exportScheduleBundles(db, publishDate=publishDate)


# ===================== 单视频真实归因复盘与原样报表自动对账 =====================


@router.get("/attribution", response_model=list[VideoPerformanceResponse])
def getAttributionRecords(db: Session = Depends(getDb)) -> list[VideoPerformance]:
    return listVideoPerformances(db)


@router.post("/attribution", response_model=VideoPerformanceResponse)
def addAttributionRecord(
    req: VideoPerformanceCreateRequest,
    db: Session = Depends(getDb),
) -> VideoPerformance:
    try:
        return recordVideoPerformance(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/attribution/genes")
def getAttributionWinningGenes(
    productId: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> dict:
    """升级 ④：聚合单视频真实归因，返回最优版式、音色、账号与高停留 Hook 胜率基因"""
    return computeV2WinningGeneInsights(db, productId=productId)


@router.post("/attribution/importCsv", response_model=CsvReconcileResponse)
async def importAttributionCsv(
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> CsvReconcileResponse:
    """原样导入百应/千川/创作者中心 CSV，自动通过短码 MF-XXXX 或标题模糊匹配归因到具体 Video ID"""
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gbk", errors="ignore")
    return reconcilePlatformPerformanceCsv(db, text)
