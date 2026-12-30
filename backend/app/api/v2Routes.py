"""MerchFlow V2.0 运营级 API 路由

涵盖：今日作战台、账号矩阵、5 槽位分桶镜头库与长原片自动切镜、
矩阵去重混剪、爆款一键追裂、高速审片、错峰排期日历导出与单视频真实归因对账。
"""

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import AccountProfile, BgmTrack, ClipBucketAsset, PublicationRecord, ScheduleSlot, VideoPerformance, VideoVariant
from app.models.v2Schemas import (
    AccountCreateRequest,
    AccountProfileResponse,
    AttributionSummaryMetricsResponse,
    AutoSplitResponse,
    BgmTrackResponse,
    ClipBucketAssetResponse,
    ClipBucketUpdateRequest,
    CsvReconcileResponse,
    DemoStartResponse,
    ExperimentCreateRequest,
    ExperimentGroupResponse,
    ExperimentPreviewRequest,
    ExperimentPreviewResponse,
    ExperimentReportResponse,
    ForkWinnerRequest,
    ImportBatchCommitRequest,
    ImportBatchCommitResponse,
    ImportBatchPreviewResponse,
    ImportBatchSummaryItem,
    ImportBatchUndoResponse,
    MatrixBatchGenerateRequest,
    OpsCockpitResponse,
    PublicationConfirmRequest,
    PublicationRecordResponse,
    ScheduleAutoFillRequest,
    ScheduleExportResponse,
    ScheduleManualAssignRequest,
    ScheduleSlotResponse,
    VariantTweakRerenderRequest,
    VideoPerformanceCreateRequest,
    VideoPerformanceResponse,
    VideoReviewRequest,
    VideoVariantResponse,
)
from app.providers.asrProvider import breakdownReferenceVideoWithAsr, getAsrProviderStatus
from app.providers.searchProvider import (
    clearSearchProviderConfig,
    listSearchProviders,
    saveSearchProviderConfig,
)
from app.services.accountMatrix import (
    createAccount,
    deleteAccount,
    listAccounts,
    toggleAccount,
    updateAccount,
    uploadAccountAvatar,
)
from app.services.attributionService import (
    commitImportBatch,
    computeAttributionSummary,
    confirmPublication,
    listImportBatches,
    listPublications,
    previewCsvImport,
    undoImportBatch,
)
from app.services.bgmLibrary import (
    deleteBgmTrack,
    listBgmTracks,
    setDefaultBgmTrack,
    uploadBgmTrack,
)
from app.services.bucketStudio import (
    BUCKET_LABELS,
    autoSplitLongVideoToBuckets,
    deleteBucketClip,
    forkWinnerVariant,
    generateMatrixVariants,
    listBucketClips,
    tweakAndRerenderVariant,
    updateClipBucket,
    uploadClipToBucket,
)
from app.services.experimentAndDemo import (
    createHookExperiment,
    getExperimentReport,
    listExperimentGroups,
    previewHookExperiment,
    startOfflineDemoWorkspace,
)
from app.services.renderEngineV2 import V2_TEMPLATES
from app.services.reviewAndSchedule import (
    assignScheduleSlot,
    autoFillScheduleSlots,
    buildScheduleZipBytes,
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
from app.services.trendDiscovery import (
    adoptDiscoveredCandidateToProduct,
    listTrendDiscoveryRuns,
    runTrendDiscovery,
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


@router.post("/accounts/{accountId}/avatar", response_model=AccountProfileResponse)
async def uploadAccountAvatarEndpoint(
    accountId: str,
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> AccountProfile:
    """P2：上传账号专属主播参考形象图，供视频角色替换与口播对口型复刻使用"""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="形象图文件不能为空")
    try:
        return uploadAccountAvatar(
            db=db,
            accountId=accountId,
            originalFilename=file.filename or "avatar.png",
            contentBytes=raw,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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


@router.post("/variants/{variantId}/tweakAndRerender", response_model=VideoVariantResponse)
async def tweakVariantAndRerender(
    variantId: str,
    req: VariantTweakRerenderRequest,
    db: Session = Depends(getDb),
) -> VideoVariant:
    """P1/V3.1：审片室单条成片局部微调重渲（草稿清空审核；已排期/已发布自动派生新版本与独立短码；过期编辑返回 409）"""
    try:
        return await tweakAndRerenderVariant(db, variantId, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        if str(exc).startswith("VERSION_CONFLICT"):
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ===================== P1 真实带货 BGM 曲库管理 =====================


@router.get("/bgm", response_model=list[BgmTrackResponse])
def getBgmLibrary(db: Session = Depends(getDb)) -> list[BgmTrack]:
    return listBgmTracks(db)


@router.post("/bgm/upload", response_model=BgmTrackResponse)
async def uploadBgmEndpoint(
    file: UploadFile = File(...),
    name: str = Form(default=""),
    category: str = Form(default="upbeat"),
    setAsDefault: bool = Form(default=True),
    db: Session = Depends(getDb),
) -> BgmTrack:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="音频文件不能为空")
    try:
        return uploadBgmTrack(
            db=db,
            originalFilename=file.filename or "bgm.mp3",
            contentBytes=raw,
            name=name,
            category=category,
            setAsDefault=setAsDefault,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/bgm/{trackId}/default", response_model=BgmTrackResponse)
def makeDefaultBgmEndpoint(trackId: str, db: Session = Depends(getDb)) -> BgmTrack:
    row = setDefaultBgmTrack(db, trackId)
    if not row:
        raise HTTPException(status_code=404, detail="BGM 曲目不存在")
    return row


@router.delete("/bgm/{trackId}")
def removeBgmEndpoint(trackId: str, db: Session = Depends(getDb)) -> dict:
    if not deleteBgmTrack(db, trackId):
        raise HTTPException(status_code=404, detail="BGM 曲目不存在")
    return {"deleted": True, "trackId": trackId}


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


@router.get("/schedule/exportZip")
def downloadScheduleZip(
    publishDate: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> Response:
    """P1：浏览器一键下载按「日期/账号/时段_对账码」排好目录的 ZIP 发布包"""
    zipBytes, fileName, exportedCount = buildScheduleZipBytes(db, publishDate=publishDate)
    if exportedCount == 0:
        raise HTTPException(status_code=400, detail="当前没有可导出的已排期视频，请先完成审片并智能排期")
    return Response(
        content=zipBytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{fileName}"'},
    )


# ===================== 单视频真实归因复盘与原样报表自动对账 =====================


@router.get("/attribution", response_model=list[VideoPerformanceResponse])
def getAttributionRecords(
    includeDemo: bool = Query(default=False),
    db: Session = Depends(getDb),
) -> list[VideoPerformance]:
    return listVideoPerformances(db, includeDemo=includeDemo)


@router.get("/attribution/summary", response_model=AttributionSummaryMetricsResponse)
def getAttributionSummaryEndpoint(
    includeDemo: bool = Query(default=False),
    db: Session = Depends(getDb),
) -> AttributionSummaryMetricsResponse:
    """V3.1 严谨经营汇总：总有效付费 GMV ÷ 总有效消耗，隔离演示与无投放"""
    return computeAttributionSummary(db, includeDemo=includeDemo)


@router.post("/attribution", response_model=VideoPerformanceResponse)
def addAttributionRecord(
    req: VideoPerformanceCreateRequest,
    db: Session = Depends(getDb),
) -> VideoPerformance:
    try:
        return recordVideoPerformance(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/attribution/genes")
def getAttributionWinningGenes(
    productId: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> dict:
    """升级 ④/V3.1：聚合正式单视频归因，返回最优版式、音色、账号与高停留 Hook 胜率基因"""
    return computeV2WinningGeneInsights(db, productId=productId)


@router.post("/attribution/importCsv", response_model=CsvReconcileResponse)
async def importAttributionCsv(
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> CsvReconcileResponse:
    """过渡兼容接口：走 V3.1 严格校验（单日明细、唯一短码/作品 ID、防重复入账）"""
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gbk", errors="ignore")
    try:
        return reconcilePlatformPerformanceCsv(db, text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/attribution/imports/preview", response_model=ImportBatchPreviewResponse)
async def previewAttributionCsvImport(
    file: UploadFile | None = File(default=None),
    csvText: str = Form(default=""),
    platform: str = Form(default="douyin"),
    accountId: str = Form(default=""),
    sourceLabel: str = Form(default="CSV日明细导入"),
    isDemo: bool = Form(default=False),
    db: Session = Depends(getDb),
) -> ImportBatchPreviewResponse:
    """V3.1 D3：预览单日 CSV 对账结果（展示新增/修订差额/重复/冲突待核对/非法行，不写入正式表）"""
    text = csvText
    if file is not None:
        raw = await file.read()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("gbk", errors="ignore")
    try:
        return previewCsvImport(
            db,
            text,
            platform=platform,
            accountId=accountId,
            sourceLabel=sourceLabel,
            isDemo=isDemo,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/attribution/imports/{batchId}/commit", response_model=ImportBatchCommitResponse)
def commitAttributionCsvImport(
    batchId: str,
    req: ImportBatchCommitRequest,
    db: Session = Depends(getDb),
) -> ImportBatchCommitResponse:
    """V3.1 D3–D4：幂等确认提交预览批次（支持人工解决冲突行，重复提交只生效一次）"""
    try:
        return commitImportBatch(db, batchId, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/attribution/imports/{batchId}/undo", response_model=ImportBatchUndoResponse)
def undoAttributionCsvImport(
    batchId: str,
    db: Session = Depends(getDb),
) -> ImportBatchUndoResponse:
    """V3.1 D4：安全撤销已提交批次，恢复旧快照并保护后续更新不被覆盖"""
    try:
        return undoImportBatch(db, batchId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/attribution/imports", response_model=list[ImportBatchSummaryItem])
def getAttributionImportBatches(
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(getDb),
) -> list[ImportBatchSummaryItem]:
    """查询历史 CSV 导入批次及状态"""
    return listImportBatches(db, limit=limit)


# ===================== V3.1 人工/渠道确认发布登记 =====================


@router.get("/publications", response_model=list[PublicationRecordResponse])
def getPublicationsEndpoint(
    videoVariantId: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> list[PublicationRecord]:
    return listPublications(db, videoVariantId=videoVariantId)


@router.post("/publications/confirm", response_model=PublicationRecordResponse)
def confirmPublicationEndpoint(
    req: PublicationConfirmRequest,
    db: Session = Depends(getDb),
) -> PublicationRecord:
    """人工发布或渠道回执后登记平台作品 ID（平台+账号+远端 ID 唯一防重）"""
    try:
        return confirmPublication(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ===================== V3.1 离线 180 秒首片演示 & 只换前 3 秒单变量对照实验 =====================


@router.post("/demo/start", response_model=DemoStartResponse)
def startOfflineDemoEndpoint(db: Session = Depends(getDb)) -> DemoStartResponse:
    """D6–D7：免 API Key 一键启动离线保温杯演示空间（独立 isDemo 隔离，零外网请求）"""
    return startOfflineDemoWorkspace(db)


@router.post("/experiments/preview", response_model=ExperimentPreviewResponse)
def previewExperimentEndpoint(
    req: ExperimentPreviewRequest,
    db: Session = Depends(getDb),
) -> ExperimentPreviewResponse:
    """D8：预览「只换前 3 秒」单变量对照计划（锁定项、素材缺口与预计费用）"""
    try:
        return previewHookExperiment(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/experiments", response_model=ExperimentGroupResponse)
async def createExperimentEndpoint(
    req: ExperimentCreateRequest,
    db: Session = Depends(getDb),
) -> ExperimentGroupResponse:
    """D8：按锁定计划渲染 A/B/C 单变量对照实验组并记录成片 SHA256 摘要"""
    try:
        return await createHookExperiment(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/experiments", response_model=list[ExperimentGroupResponse])
def getExperimentGroupsEndpoint(db: Session = Depends(getDb)) -> list[ExperimentGroupResponse]:
    return listExperimentGroups(db)


@router.get("/experiments/{experimentId}/report", response_model=ExperimentReportResponse)
def getExperimentReportEndpoint(
    experimentId: str,
    minImpressions: int = Query(default=500, ge=10, le=100000),
    db: Session = Depends(getDb),
) -> ExperimentReportResponse:
    """D9：获取对照实验观察报告（展示样本量差异与限制说明，样本不足时禁用自动推荐）"""
    try:
        return getExperimentReport(db, experimentId, minImpressions=minImpressions)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ===================== P3 AI 联网搜索爆品与痛点交叉统计 =====================


class SearchProviderSaveReq(BaseModel):
    providerId: str = Field(..., min_length=1, max_length=48)
    apiKey: str = Field(default="", max_length=500)
    apiBase: str | None = Field(default=None, max_length=300)
    activate: bool = True


class TrendDiscoveryReq(BaseModel):
    category: str = Field(default="居家百货", max_length=80)
    keyword: str = Field(..., min_length=1, max_length=160)
    priceMin: float = Field(default=15.0, ge=1.0, le=5000.0)
    priceMax: float = Field(default=99.0, ge=1.0, le=10000.0)
    manualCorpus: str = Field(default="", max_length=12000)
    providerId: str | None = None


class AdoptDiscoveredReq(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    category: str = Field(default="居家百货", max_length=80)
    price: float = Field(default=39.9, ge=1.0)
    commissionRate: float = Field(default=25.0, ge=1.0, le=80.0)
    sellingPoints: list[str] = Field(default_factory=list)
    corePainPoint: str = Field(default="", max_length=200)
    hookSample: str = Field(default="", max_length=300)


@router.get("/discovery/providers")
def getSearchProvidersEndpoint(db: Session = Depends(getDb)) -> dict:
    """列出全部合规联网搜索引擎状态（博查 Bocha / Tavily / Serper / 自定义）"""
    return listSearchProviders(db)


@router.put("/discovery/config")
def saveSearchProviderEndpoint(req: SearchProviderSaveReq, db: Session = Depends(getDb)) -> dict:
    """保存并启用联网搜索引擎 API Key"""
    try:
        return saveSearchProviderConfig(
            db=db,
            providerId=req.providerId,
            apiKey=req.apiKey,
            apiBase=req.apiBase,
            activate=req.activate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/discovery/config/{providerId}")
def deleteSearchProviderEndpoint(providerId: str, db: Session = Depends(getDb)) -> dict:
    return clearSearchProviderConfig(db, providerId)


@router.get("/discovery/runs")
def listDiscoveryRunsEndpoint(limit: int = Query(default=15, ge=1, le=50), db: Session = Depends(getDb)) -> list[dict]:
    rows = listTrendDiscoveryRuns(db, limit=limit)
    return [
        {
            "id": r.id,
            "category": r.category,
            "keyword": r.keyword,
            "priceRange": r.priceRange,
            "searchEngineUsed": r.searchEngineUsed,
            "queriesExecuted": r.queriesExecuted,
            "sourceCount": r.sourceCount,
            "sources": r.sources,
            "candidates": r.candidates,
            "painPointStats": r.painPointStats,
            "titlePatterns": r.titlePatterns,
            "summary": r.summary,
            "createdAt": r.createdAt.isoformat() if r.createdAt else "",
        }
        for r in rows
    ]


@router.post("/discovery/run")
async def runTrendDiscoveryEndpoint(req: TrendDiscoveryReq, db: Session = Depends(getDb)) -> dict:
    """启动 AI 联网搜索爆品与消费者痛点交叉统计调研"""
    try:
        r = await runTrendDiscovery(
            db=db,
            category=req.category,
            keyword=req.keyword,
            priceMin=req.priceMin,
            priceMax=req.priceMax,
            manualCorpus=req.manualCorpus,
            providerId=req.providerId,
        )
        return {
            "id": r.id,
            "category": r.category,
            "keyword": r.keyword,
            "priceRange": r.priceRange,
            "searchEngineUsed": r.searchEngineUsed,
            "queriesExecuted": r.queriesExecuted,
            "sourceCount": r.sourceCount,
            "sources": r.sources,
            "candidates": r.candidates,
            "painPointStats": r.painPointStats,
            "titlePatterns": r.titlePatterns,
            "summary": r.summary,
            "createdAt": r.createdAt.isoformat() if r.createdAt else "",
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/discovery/adopt")
def adoptCandidateEndpoint(req: AdoptDiscoveredReq, db: Session = Depends(getDb)) -> dict:
    """将调研命中的候选爆品一键导入单品项目池并写入痛点参考结构"""
    return adoptDiscoveredCandidateToProduct(
        db=db,
        title=req.title,
        category=req.category,
        price=req.price,
        commissionRate=req.commissionRate,
        sellingPoints=req.sellingPoints,
        corePainPoint=req.corePainPoint,
        hookSample=req.hookSample,
    )
