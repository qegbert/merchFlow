"""V2 核心服务：5 槽位分桶镜头库、长原片自动切镜拆条、矩阵去重混剪与爆款一键追裂"""

import asyncio
from datetime import datetime
import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile
import uuid

from PIL import Image
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import AccountProfile, ClipBucketAsset, Product, VideoVariant
from app.models.v2Schemas import (
    ForkWinnerRequest,
    MatrixBatchGenerateRequest,
    VariantTweakRerenderRequest,
)
from app.harness.repairLoop import runHarnessClosedLoop
from app.providers.llmProvider import llmRouter
from app.services.assetLibrary import ALLOWED_IMAGE_EXTS, ALLOWED_VIDEO_EXTS, _extractVideoThumb, _probeVideoMeta
from app.services.attributionService import isVariantLockedByScheduleOrPublication
from app.services.bgmLibrary import resolveBgmTrackPath
from app.services.renderEngineV2 import compileV2MatrixVideo, executeV2RenderPlan
from app.services.reviewAndSchedule import computeV2WinningGeneInsights
from app.services.viralLab import sanitizeComplianceText


BUCKET_ORDER = ["hook", "painPoint", "demo", "detail", "cta"]
BUCKET_LABELS = {
    "hook": "01 黄金3秒开场",
    "painPoint": "02 痛点场景",
    "demo": "03 核心实测",
    "detail": "04 细节特写",
    "cta": "05 转化收尾",
}

TRANSITION_POOL = ["fade", "wipeleft", "slideup", "smoothleft"]
ACCENT_POOL = ["#EA580C", "#D97706", "#0284C7", "#15803D"]


# ===================== 5 槽位分桶镜头库管理 =====================


def listBucketClips(db: Session, productId: str) -> list[ClipBucketAsset]:
    """查询指定商品的 5 槽位分桶镜头"""
    return list(
        db.scalars(
            select(ClipBucketAsset)
            .where(ClipBucketAsset.productId == productId)
            .order_by(desc(ClipBucketAsset.createdAt))
        ).all()
    )


def uploadClipToBucket(
    db: Session,
    productId: str,
    bucketType: str,
    originalFilename: str,
    contentBytes: bytes,
    sourceType: str = "upload",
) -> ClipBucketAsset:
    """上传单段实拍视频或商品高清图到指定分桶"""
    if bucketType not in BUCKET_ORDER:
        raise ValueError(f"非法分桶类型: {bucketType}")
    product = db.get(Product, productId)
    if not product:
        raise ValueError(f"商品不存在: {productId}")

    ext = Path(originalFilename).suffix.lower()
    if ext in ALLOWED_VIDEO_EXTS:
        assetType = "video"
    elif ext in ALLOWED_IMAGE_EXTS:
        assetType = "image"
    else:
        raise ValueError("仅支持 MP4/MOV/WEBM 视频或 JPG/PNG/WEBP 图片")

    settings.ensureDirectories()
    clipsDir = settings.mediaDir / "clips"
    coversDir = settings.mediaDir / "covers"
    clipsDir.mkdir(parents=True, exist_ok=True)
    coversDir.mkdir(parents=True, exist_ok=True)

    storedName = f"{productId}_{bucketType}_{uuid.uuid4().hex[:8]}{ext}"
    targetPath = clipsDir / storedName
    targetPath.write_bytes(contentBytes)

    durationSec = 3.0
    resolution = ""
    thumbUrl: str | None = None

    if assetType == "video":
        dur, res = _probeVideoMeta(targetPath)
        durationSec = dur if dur > 0.2 else 3.0
        resolution = res
        thumbName = f"clp_{targetPath.stem}.jpg"
        thumbPath = coversDir / thumbName
        if _extractVideoThumb(targetPath, thumbPath):
            thumbUrl = f"/media/covers/{thumbName}"
    else:
        try:
            with Image.open(targetPath) as im:
                resolution = f"{im.width}x{im.height}"
        except Exception:
            resolution = "unknown"
        thumbUrl = f"/media/clips/{storedName}"

    clip = ClipBucketAsset(
        productId=productId,
        bucketType=bucketType,
        assetType=assetType,
        fileName=originalFilename,
        filePath=str(targetPath),
        mediaUrl=f"/media/clips/{storedName}",
        thumbUrl=thumbUrl,
        durationSec=round(durationSec, 2),
        resolution=resolution,
        sourceType=sourceType,
    )
    db.add(clip)
    db.commit()
    db.refresh(clip)
    return clip


def updateClipBucket(db: Session, clipId: str, bucketType: str) -> ClipBucketAsset | None:
    """将镜头移动到另一分桶"""
    clip = db.get(ClipBucketAsset, clipId)
    if not clip:
        return None
    clip.bucketType = bucketType
    db.commit()
    db.refresh(clip)
    return clip


def deleteBucketClip(db: Session, clipId: str) -> bool:
    """删除镜头及对应磁盘文件"""
    clip = db.get(ClipBucketAsset, clipId)
    if not clip:
        return False
    p = Path(clip.filePath)
    if p.exists():
        p.unlink(missing_ok=True)
    db.delete(clip)
    db.commit()
    return True


def autoSplitLongVideoToBuckets(
    db: Session,
    productId: str,
    originalFilename: str,
    videoBytes: bytes,
    maxClips: int = 8,
) -> list[ClipBucketAsset]:
    """上传长实拍原视频，使用 FFmpeg 自动检测镜头切点（或均分）物理拆条并自动分配入 5 个分桶"""
    product = db.get(Product, productId)
    if not product:
        raise ValueError(f"商品不存在: {productId}")

    with tempfile.TemporaryDirectory(prefix="merchflow_split_") as tmpDir:
        tmpPath = Path(tmpDir)
        ext = Path(originalFilename).suffix.lower() or ".mp4"
        srcPath = tmpPath / f"raw{ext}"
        srcPath.write_bytes(videoBytes)

        totalDur, _ = _probeVideoMeta(srcPath)
        if totalDur <= 0.8:
            raise ValueError("无法读取视频有效时长，请确认上传了标准 MP4/MOV 视频")

        # 探测真实镜头切点
        cuts: list[float] = [0.0]
        try:
            proc = subprocess.run(
                [
                    settings.ffmpegBin,
                    "-hide_banner",
                    "-i",
                    str(srcPath),
                    "-vf",
                    "select='gt(scene,0.22)',showinfo",
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            for m in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr):
                ts = round(float(m.group(1)), 2)
                if ts - cuts[-1] >= 1.4 and ts < totalDur - 0.6:
                    cuts.append(ts)
                if len(cuts) >= maxClips:
                    break
        except Exception:
            pass

        # 若长视频为一镜到底无明显硬切，自动按 2.8~3.5 秒均分切条
        if len(cuts) < 3 and totalDur >= 4.0:
            segCount = min(maxClips, max(3, int(totalDur // 2.8)))
            step = totalDur / segCount
            cuts = [round(i * step, 2) for i in range(segCount)]

        boundaries = cuts + [round(totalDur, 2)]
        created: list[ClipBucketAsset] = []

        for idx in range(min(len(boundaries) - 1, maxClips)):
            tStart = boundaries[idx]
            tEnd = boundaries[idx + 1]
            span = round(min(max(tEnd - tStart, 1.2), 5.0), 2)
            segOut = tmpPath / f"seg_{idx}.mp4"
            cutProc = subprocess.run(
                [
                    settings.ffmpegBin,
                    "-y",
                    "-ss",
                    f"{tStart:.2f}",
                    "-i",
                    str(srcPath),
                    "-t",
                    f"{span:.2f}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "23",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    str(segOut),
                ],
                capture_output=True,
                text=True,
                timeout=25,
            )
            if cutProc.returncode != 0 or not segOut.exists() or segOut.stat().st_size < 1024:
                continue

            # 按出现顺序智能映射进 5 槽位分桶（首段 -> hook，末段 -> cta，中段依次分配）
            if idx == 0:
                bucket = "hook"
            elif idx == min(len(boundaries) - 1, maxClips) - 1:
                bucket = "cta"
            else:
                bucket = BUCKET_ORDER[1 + ((idx - 1) % 3)]

            clip = uploadClipToBucket(
                db=db,
                productId=productId,
                bucketType=bucket,
                originalFilename=f"{Path(originalFilename).stem}_镜头{idx + 1:02d}.mp4",
                contentBytes=segOut.read_bytes(),
                sourceType="autoSplit",
            )
            created.append(clip)

        return created


# ===================== 矩阵去重混剪生成与并发渲染调度 =====================


def _newTrackingCode() -> str:
    """生成用于平台后台导出报表自动对账的短码（如 MF-A49E）"""
    return f"MF-{uuid.uuid4().hex[:4].upper()}"


async def _buildPersonaScenesForAccount(
    product: Product,
    account: AccountProfile,
    variantIndex: int,
    lockedHookNarration: str | None = None,
    winningGeneHint: str | None = None,
) -> tuple[list[dict], str, list[str]]:
    """按账号人设口吻生成 4 段去重口播脚本 + 标题与话题标签（支持爆款基因自动注入）"""
    points = product.sellingPoints or ["高性价比", "实测好用", "省心省力"]
    p1 = points[0]
    p2 = points[1] if len(points) > 1 else points[0]
    p3 = points[2] if len(points) > 2 else f"只需¥{product.price:.1f}"
    shortName = product.title[:14]

    # 优先调用用户已接入的 10 大主流大模型
    if llmRouter.isConfigured():
        hookConstraint = (
            f"\n【爆款追裂锁定】首段 hook 口播必须紧密延续这句已验证高停留钩子的结构与冲击力：{lockedHookNarration}"
            if lockedHookNarration
            else ""
        )
        geneConstraint = f"\n【单视频历史高转化基因参考】{winningGeneHint}" if winningGeneHint else ""
        llmRes = await llmRouter.generateJson(
            systemPrompt=(
                "你是顶级抖音带货矩阵编剧。请严格输出 JSON："
                "{\"caption\": \"25字内高点击发布标题\", \"hashtags\": [\"3-5个无#话题\"], "
                "\"scenes\": [4个分镜对象，role 依次为 hook, painPoint, demo, cta，"
                "每个包含 headline(<=14字顶部吸睛条), badgeText(<=8字轻角标), narration(18-40字口播)]}。"
            ),
            userPrompt=(
                f"目标账号：{account.name}（垂类：{account.niche}）\n"
                f"账号人设口吻：{account.personaPrompt}\n"
                f"带货商品：{product.title}（¥{product.price:.1f}，卖点：{', '.join(points)}）\n"
                f"请生成第 {variantIndex + 1} 条差异化带货脚本。{hookConstraint}{geneConstraint}"
            ),
        )
        if llmRes and isinstance(llmRes.get("scenes"), list) and len(llmRes["scenes"]) >= 2:
            cleanedScenes: list[dict] = []
            for s in llmRes["scenes"][:4]:
                nar, _ = sanitizeComplianceText(str(s.get("narration", "")).strip())
                hl, _ = sanitizeComplianceText(str(s.get("headline", "")).strip())
                cleanedScenes.append(
                    {
                        "role": s.get("role", "demo"),
                        "headline": hl or shortName,
                        "badgeText": str(s.get("badgeText", "")).strip()[:10],
                        "narration": nar or f"实测这款{shortName}，{p1}",
                        "durationSec": 3.2,
                    }
                )
            cap, _ = sanitizeComplianceText(str(llmRes.get("caption") or f"{shortName}实测分享"))
            tags = [str(t).replace("#", "").strip() for t in llmRes.get("hashtags", [])[:5] if str(t).strip()]
            return cleanedScenes, cap, tags or [product.category, "好物推荐"]

    # 未配置外部大模型时，按账号人设与序号生成差异化口播
    hookOpeners = [
        f"别再乱花冤枉钱买贵的{shortName}了！看看这个真香替代！",
        f"同样是{product.category}，为什么这款¥{product.price:.1f}的能卖爆全网？",
        f"用了整整两周，今天说句大实话：这款{shortName}早买早省心！",
        f"刷到别划走！家里缺{product.category}的先看这个实测！",
    ]
    hookText = lockedHookNarration or hookOpeners[variantIndex % len(hookOpeners)]
    nichePrefix = account.name[:6]
    scenes = [
        {
            "role": "hook",
            "headline": f"别再踩坑！{shortName}真实实测",
            "badgeText": f"{nichePrefix}推荐",
            "narration": hookText,
            "durationSec": 3.2,
        },
        {
            "role": "painPoint",
            "headline": f"痛点直击：{p1[:12]}",
            "badgeText": "省心升级",
            "narration": f"以前买的笨重老款天天吃灰，这款直接把{p1}做到位，省下大把折腾时间。",
            "durationSec": 3.3,
        },
        {
            "role": "demo",
            "headline": p2[:14],
            "badgeText": "实拍亮点",
            "narration": f"细节更抗打，不仅支持{p2}，而且{p3}，难怪回购口碑高达{product.shopRating:.2f}分。",
            "durationSec": 3.4,
        },
        {
            "role": "cta",
            "headline": f"限时福利 ¥{product.price:.1f} 直接冲",
            "badgeText": "左下角同款",
            "narration": f"今天限时福利价只要¥{product.price:.1f}，点左下角同款链接趁库存还在赶紧拍！",
            "durationSec": 3.0,
        },
    ]
    for s in scenes:
        s["narration"], _ = sanitizeComplianceText(s["narration"])
        s["headline"], _ = sanitizeComplianceText(s["headline"])
    caption = f"【{account.name}】{shortName}真实实测：{p1}，限时¥{product.price:.1f}"
    hashtags = [product.category, "好物推荐", "高性价比", account.niche.split("/")[0].strip()]
    return scenes, caption, hashtags


def _pickUniqueBucketClips(
    clipsByBucket: dict[str, list[ClipBucketAsset]],
    usedHashes: set[str],
    accountId: str,
    variantIdx: int,
    lockedHookClipId: str | None = None,
) -> tuple[list[ClipBucketAsset | None], str]:
    """从 5 桶镜头中抽样不重复组合并生成去重指纹 Hash"""
    roles = ["hook", "painPoint", "demo", "cta"]
    allFallback = [c for bucket in BUCKET_ORDER for c in clipsByBucket.get(bucket, [])]
    rng = random.Random(f"{accountId}:{variantIdx}:{len(usedHashes)}")

    bestSelection: list[ClipBucketAsset | None] = [None] * len(roles)
    bestHash = ""

    for attempt in range(12):
        picked: list[ClipBucketAsset | None] = []
        for rIdx, role in enumerate(roles):
            if rIdx == 0 and lockedHookClipId:
                locked = next((c for c in allFallback if c.id == lockedHookClipId), None)
                if locked:
                    picked.append(locked)
                    continue
            pool = clipsByBucket.get(role) or (clipsByBucket.get("detail") if role == "demo" else []) or allFallback
            if pool:
                # 优先选择复用次数少的镜头，提升矩阵素材新鲜度
                sortedPool = sorted(pool, key=lambda x: (x.usedCount, rng.random()))
                picked.append(sortedPool[attempt % len(sortedPool)])
            else:
                picked.append(None)

        sigRaw = f"{accountId}|{'-'.join(c.id if c else f'gen{i}' for i, c in enumerate(picked))}|{variantIdx}"
        comboHash = hashlib.sha256(sigRaw.encode("utf-8")).hexdigest()[:16]
        bestSelection, bestHash = picked, comboHash
        if comboHash not in usedHashes:
            break

    usedHashes.add(bestHash)
    return bestSelection, bestHash


class V2MatrixRenderRunner:
    """V2 矩阵批量渲染异步并发执行器"""

    def __init__(self) -> None:
        self._semaphore: asyncio.Semaphore | None = None

    def _getSem(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(settings.maxRenderConcurrency)
        return self._semaphore

    def enqueue(self, variantId: str, bgmTone: str = "upbeat", fastPreview: bool = True) -> None:
        asyncio.create_task(self._runVariant(variantId, bgmTone, fastPreview))

    def _update(self, variantId: str, **fields) -> None:
        logMsg = fields.pop("_log", None)
        with SessionLocal() as db:
            row = db.get(VideoVariant, variantId)
            if not row:
                return
            for k, v in fields.items():
                setattr(row, k, v)
            if logMsg:
                ts = datetime.now().strftime("%H:%M:%S")
                logs = list(row.logs or [])
                logs.append(f"[{ts}] {logMsg}")
                row.logs = logs
            db.commit()

    async def _runVariant(self, variantId: str, bgmTone: str, fastPreview: bool) -> None:
        async with self._getSem():
            workDir = settings.mediaDir / "temp" / variantId
            try:
                with SessionLocal() as db:
                    variant = db.get(VideoVariant, variantId)
                    if not variant:
                        return
                    product = db.get(Product, variant.productId)
                    account = db.get(AccountProfile, variant.accountId)
                    if not product or not account:
                        raise ValueError("关联商品或账号不存在")

                    scenes = list((variant.scenesDsl or {}).get("scenes", []))
                    # 补齐分桶镜头磁盘路径
                    clipMap = {
                        c.id: c
                        for c in db.scalars(
                            select(ClipBucketAsset).where(ClipBucketAsset.productId == variant.productId)
                        ).all()
                    }
                    allProductClips = list(clipMap.values())
                    for sIdx, scene in enumerate(scenes):
                        cid = scene.get("clipId")
                        clipObj = clipMap.get(cid) if cid else None
                        if clipObj:
                            scene["clipFilePath"] = clipObj.filePath
                            scene["clipAssetType"] = clipObj.assetType
                        if variant.templateId == "beforeAfterSplitV2" and len(allProductClips) > 1:
                            sec = allProductClips[(sIdx + 1) % len(allProductClips)]
                            scene["secondaryClipFilePath"] = sec.filePath
                            scene["secondaryClipAssetType"] = sec.assetType

                    prodTitle = product.title
                    priceLabel = f"¥{product.price:.1f}"
                    templateId = variant.templateId
                    ttsProviderId = account.ttsProviderId
                    ttsModel = account.ttsModel
                    ttsVoice = account.ttsVoice
                    ttsDesign = account.ttsDesignPrompt
                    perturb = dict(variant.perturbConfig or {})
                    bgmTrackPath, bgmTrackLabel = resolveBgmTrackPath(db, perturb.get("bgmTrackId"))
                    effBgmTone = str(perturb.get("bgmTone") or bgmTone)

                self._update(
                    variantId,
                    renderStatus="compiling",
                    progress=25,
                    currentStep=f"调用 {ttsProviderId} 语音合成并编译 V2 无遮挡滤镜图",
                    _log=f"启动账号「{account.name}」专属人设渲染（语音:{ttsProviderId}/{ttsVoice}，BGM:{bgmTrackLabel}，版式:{templateId}）",
                )

                outMp4 = settings.mediaDir / "renders" / f"{variantId}.mp4"
                outCover = settings.mediaDir / "covers" / f"{variantId}.jpg"

                plan = await asyncio.to_thread(
                    compileV2MatrixVideo,
                    scenes,
                    prodTitle,
                    priceLabel,
                    templateId,
                    workDir,
                    outMp4,
                    outCover,
                    ttsProviderId,
                    ttsModel,
                    ttsVoice,
                    ttsDesign,
                    effBgmTone,
                    bgmTrackPath,
                    bgmTrackLabel,
                    perturb,
                    fastPreview,
                )

                self._update(
                    variantId,
                    renderStatus="rendering",
                    progress=65,
                    currentStep="执行 FFmpeg 去重混剪与响度标准化",
                    ffmpegCommand=plan.commandDisplay,
                    _log=f"语音({plan.voiceProviderUsed})对齐完成，总时长 {plan.totalDurationSec}s，开始编码...",
                )

                elapsedMs, qc = await asyncio.to_thread(executeV2RenderPlan, plan)
                digest = (
                    hashlib.sha256(outMp4.read_bytes()).hexdigest()[:32]
                    if outMp4.exists()
                    else ""
                )

                self._update(
                    variantId,
                    renderStatus="completed",
                    progress=85,
                    currentStep="首轮渲染完成，启动 Harness 7 维质检与自动自愈",
                    durationMs=elapsedMs,
                    videoUrl=f"/media/renders/{outMp4.name}",
                    coverUrl=f"/media/covers/{outCover.name}" if outCover.exists() else None,
                    contentDigest=digest,
                    qcReport=qc,
                    errorMessage=None,
                    _log=f"V2 首轮渲染完成（耗时 {elapsedMs / 1000:.2f}s，体积 {qc.get('fileSizeKb', 0)} KB），进入 Harness 质检闭环...",
                )

                with SessionLocal() as harnessDb:
                    from app.services.toolSettingsService import getSystemToolSettings

                    sysCfg = getSystemToolSettings(harnessDb)
                    await runHarnessClosedLoop(
                        db=harnessDb,
                        variantId=variantId,
                        maxRepairRounds=sysCfg.maxRepairRounds if sysCfg.enableAutoRepair else 0,
                        passScoreThreshold=sysCfg.defaultPassScore,
                        fastPreview=fastPreview,
                        bgmTone=bgmTone,
                        triggerSource="autoRender",
                        forceRerenderFirst=False,
                    )
            except Exception as exc:
                self._update(
                    variantId,
                    renderStatus="failed",
                    progress=100,
                    currentStep="渲染异常",
                    errorMessage=str(exc),
                    _log=f"渲染失败: {exc}",
                )
            finally:
                if workDir.exists():
                    shutil.rmtree(workDir, ignore_errors=True)


v2RenderRunner = V2MatrixRenderRunner()


async def generateMatrixVariants(
    db: Session,
    req: MatrixBatchGenerateRequest,
    parentWinnerId: str | None = None,
    lockedHookClipId: str | None = None,
    lockedHookNarration: str | None = None,
    waitForCompletion: bool = False,
) -> list[VideoVariant]:
    """按选中账号矩阵批量生成去重混剪成片，并自动入队进入审片流"""
    product = db.get(Product, req.productId)
    if not product:
        raise ValueError(f"商品不存在: {req.productId}")

    clips = listBucketClips(db, req.productId)
    clipsByBucket: dict[str, list[ClipBucketAsset]] = {b: [] for b in BUCKET_ORDER}
    for c in clips:
        clipsByBucket.setdefault(c.bucketType, []).append(c)

    existingHashes = {
        h for h in db.scalars(select(VideoVariant.combinationHash)).all() if h
    }

    # 升级 ④：读取单视频真实归因沉淀的高转化基因，反哺版式与高停留 Hook
    geneInsights: dict | None = None
    geneHintText: str | None = None
    geneRecommendedTpl: str | None = None
    geneBestHook: str | None = None
    if req.useWinningGene:
        geneInsights = computeV2WinningGeneInsights(db, productId=product.id)
        if geneInsights["totalAttributedSamples"] == 0:
            geneInsights = computeV2WinningGeneInsights(db)
        if geneInsights["totalAttributedSamples"] > 0:
            geneHintText = geneInsights["promptInjectionSummary"]
            recTpl = geneInsights.get("recommendedTemplate")
            if recTpl in {"hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"}:
                geneRecommendedTpl = recTpl
            geneBestHook = geneInsights.get("bestHookSample")

    created: list[VideoVariant] = []
    for accId in req.accountIds:
        account = db.get(AccountProfile, accId)
        if not account:
            continue
        if req.templateOverride == "accountDefault":
            tpl = geneRecommendedTpl or account.defaultTemplate
        else:
            tpl = req.templateOverride

        for idx in range(req.countPerAccount):
            # 第 0 条若无显式锁定 Hook 但存在实测高停留基因 Hook，则自动参考其开场钩子结构
            effectiveHook = lockedHookNarration or (geneBestHook if (idx == 0 and geneBestHook) else None)
            scenes, caption, hashtags = await _buildPersonaScenesForAccount(
                product=product,
                account=account,
                variantIndex=idx,
                lockedHookNarration=effectiveHook,
                winningGeneHint=geneHintText,
            )
            pickedClips, comboHash = _pickUniqueBucketClips(
                clipsByBucket=clipsByBucket,
                usedHashes=existingHashes,
                accountId=account.id,
                variantIdx=idx,
                lockedHookClipId=lockedHookClipId,
            )

            clipIds: list[str] = []
            for sIdx, scene in enumerate(scenes):
                cObj = pickedClips[sIdx] if sIdx < len(pickedClips) else None
                scene["clipId"] = cObj.id if cObj else None
                scene["transitionOut"] = TRANSITION_POOL[(idx + sIdx) % len(TRANSITION_POOL)]
                if cObj:
                    clipIds.append(cObj.id)
                    cObj.usedCount += 1

            # 防撞片轻度视觉扰动参数
            rng = random.Random(comboHash)
            perturb = (
                {
                    "speedFactor": round(rng.uniform(1.01, 1.07), 3),
                    "zoomFactor": round(rng.uniform(1.02, 1.07), 3),
                    "brightness": round(rng.uniform(-0.02, 0.03), 3),
                    "saturation": round(rng.uniform(1.00, 1.09), 2),
                    "accentColor": ACCENT_POOL[(idx + len(created)) % len(ACCENT_POOL)],
                }
                if req.enableAntiDupPerturb
                else {"speedFactor": 1.0, "zoomFactor": 1.02, "brightness": 0.0, "saturation": 1.0, "accentColor": "#EA580C"}
            )
            perturb["bgmTrackId"] = req.bgmTrackId or "auto"
            perturb["bgmTone"] = req.bgmTone

            existingCodes = {c.upper() for c in db.scalars(select(VideoVariant.trackingCode)).all() if c}
            trackCode = _newTrackingCode()
            while trackCode.upper() in existingCodes:
                trackCode = _newTrackingCode()
            forkPrefix = "追裂·" if parentWinnerId else ""
            variant = VideoVariant(
                trackingCode=trackCode,
                productId=product.id,
                accountId=account.id,
                parentWinnerId=parentWinnerId,
                title=f"{forkPrefix}{product.title[:12]} · {account.name[:6]} #{idx + 1}",
                styleTag=account.niche.split("/")[0].strip(),
                templateId=tpl,
                combinationHash=comboHash,
                clipIds=clipIds,
                perturbConfig=perturb,
                scenesDsl={"scenes": scenes},
                publishCaption=f"{caption} [{trackCode}]",
                publishHashtags=hashtags,
                renderStatus="queued",
                progress=5,
                currentStep="已加入 V2 矩阵去重渲染队列",
                logs=[
                    f"[矩阵] 分配唯一指纹 {comboHash[:8]} · 对账码 {trackCode}"
                    + (f" · 已注入高转化基因({geneRecommendedTpl or tpl})" if geneHintText else "")
                ],
                reviewStatus="pending",
                isDemo=1 if (product.isDemo == 1 or account.isDemo == 1) else 0,
            )
            db.add(variant)
            created.append(variant)

    db.commit()
    for item in created:
        db.refresh(item)
        if waitForCompletion:
            await v2RenderRunner._runVariant(item.id, bgmTone=req.bgmTone, fastPreview=req.fastPreview)
            db.refresh(item)
        else:
            v2RenderRunner.enqueue(item.id, bgmTone=req.bgmTone, fastPreview=req.fastPreview)
    return created


async def forkWinnerVariant(
    db: Session,
    winnerVideoId: str,
    req: ForkWinnerRequest,
) -> list[VideoVariant]:
    """爆款单视频一键追裂：锁定原爆款首镜头与高停留 Hook 话术结构，批量产出衍生去重版"""
    winner = db.get(VideoVariant, winnerVideoId)
    if not winner:
        raise ValueError(f"爆款视频不存在: {winnerVideoId}")

    winnerScenes = (winner.scenesDsl or {}).get("scenes", [])
    lockedHookNarration = str(winnerScenes[0].get("narration", "")) if winnerScenes else None
    lockedHookClipId = (
        winner.clipIds[0] if (req.lockHookClip and winner.clipIds) else None
    )
    targetAccounts = req.accountIds or [winner.accountId]

    batchReq = MatrixBatchGenerateRequest(
        productId=winner.productId,
        accountIds=targetAccounts,
        countPerAccount=req.count,
        templateOverride=winner.templateId if winner.templateId in {"hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"} else "hookTopBarV2",
        enableAntiDupPerturb=True,
        fastPreview=req.fastPreview,
    )
    return await generateMatrixVariants(
        db=db,
        req=batchReq,
        parentWinnerId=winner.id,
        lockedHookClipId=lockedHookClipId,
        lockedHookNarration=lockedHookNarration,
    )


async def tweakAndRerenderVariant(
    db: Session,
    variantId: str,
    req: VariantTweakRerenderRequest,
) -> VideoVariant:
    """P1/V3.1 审片室局部微调重渲（含乐观锁版本保护、草稿清空审核、已排期/已发布强制另存新版本与独立短码）"""
    source = db.get(VideoVariant, variantId)
    if not source:
        raise ValueError(f"视频变体不存在: {variantId}")

    # 1. 乐观版本号检查（过期编辑返回 409）
    if req.expectedVersion is not None and source.versionNumber != req.expectedVersion:
        raise RuntimeError(
            f"VERSION_CONFLICT: 当前版本已更新至 v{source.versionNumber}（提交基于 v{req.expectedVersion}），请刷新后再编辑"
        )

    # 2. 检查是否已排期或已确认发布：锁定态绝不原地覆盖，必须派生新版本与全新追踪短码
    isLocked, lockReason = isVariantLockedByScheduleOrPublication(db, source.id)
    mustBranch = isLocked or req.saveAsNewVersion

    if mustBranch:
        existingCodes = {c.upper() for c in db.scalars(select(VideoVariant.trackingCode)).all() if c}
        newCode = _newTrackingCode()
        while newCode.upper() in existingCodes:
            newCode = _newTrackingCode()

        nextVer = (source.versionNumber or 1) + 1
        oldCaption = re.sub(r"\s*\[MF-[A-Z0-9]{4,8}\]", "", source.publishCaption or "").strip()
        target = VideoVariant(
            trackingCode=newCode,
            productId=source.productId,
            accountId=source.accountId,
            parentWinnerId=source.parentWinnerId,
            parentVariantId=source.id,
            versionNumber=nextVer,
            experimentGroupId=source.experimentGroupId,
            experimentLabel=(
                f"{source.experimentLabel} · v{nextVer}" if source.experimentLabel else f"修订版 v{nextVer}"
            ),
            experimentVariable=source.experimentVariable,
            lockedSpec=dict(source.lockedSpec or {}),
            title=f"{source.title} (v{nextVer})",
            styleTag=source.styleTag,
            templateId=source.templateId,
            combinationHash=hashlib.sha256(
                f"branch:{source.id}:{newCode}:{uuid.uuid4().hex[:6]}".encode("utf-8")
            ).hexdigest()[:16],
            clipIds=list(source.clipIds or []),
            perturbConfig=dict(source.perturbConfig or {}),
            scenesDsl=json.loads(json.dumps(source.scenesDsl or {})),
            publishCaption=f"{oldCaption} [{newCode}]" if oldCaption else f"{source.title} [{newCode}]",
            publishHashtags=list(source.publishHashtags or []),
            renderStatus="queued",
            progress=5,
            currentStep=f"由 {source.id} 派生新版本 v{nextVer} 准备重渲",
            logs=[
                f"[{datetime.now().strftime('%H:%M:%S')}] [版本保护] 原版本 {source.id}({lockReason or '主动另存'}) 已锁定保留，派生新版本 {newCode} (v{nextVer})"
            ],
            reviewStatus="pending",
            reviewNote=f"由已锁定版本 {source.trackingCode} 另存派生（不继承原片归因数据）",
            isDemo=source.isDemo,
        )
        db.add(target)
        db.flush()
    else:
        target = source
        target.versionNumber = (source.versionNumber or 1) + 1

    if req.publishCaption is not None and req.publishCaption.strip():
        cap, _ = sanitizeComplianceText(req.publishCaption.strip())
        cap = re.sub(r"\s*\[MF-[A-Z0-9]{4,8}\]", "", cap).strip()
        if target.trackingCode:
            cap = f"{cap} [{target.trackingCode}]"
        target.publishCaption = cap

    if req.publishHashtags is not None:
        target.publishHashtags = [str(t).replace("#", "").strip() for t in req.publishHashtags if str(t).strip()]

    if req.templateId is not None:
        target.templateId = req.templateId

    perturb = dict(target.perturbConfig or {})
    if req.bgmTrackId is not None:
        perturb["bgmTrackId"] = req.bgmTrackId
    if req.bgmTone is not None:
        perturb["bgmTone"] = req.bgmTone
    target.perturbConfig = perturb

    if req.scenes is not None and len(req.scenes) > 0:
        oldScenes = list((target.scenesDsl or {}).get("scenes", []))
        newScenes: list[dict] = []
        newClipIds: list[str] = []
        for idx, item in enumerate(req.scenes):
            oldTrans = oldScenes[idx].get("transitionOut") if idx < len(oldScenes) else TRANSITION_POOL[idx % len(TRANSITION_POOL)]
            hl, _ = sanitizeComplianceText(item.headline.strip())
            nar, _ = sanitizeComplianceText(item.narration.strip())
            badge, _ = sanitizeComplianceText(item.badgeText.strip())
            newScenes.append(
                {
                    "role": item.role,
                    "headline": hl,
                    "badgeText": badge[:12],
                    "narration": nar,
                    "clipId": item.clipId,
                    "durationSec": item.durationSec,
                    "transitionOut": oldTrans,
                }
            )
            if item.clipId:
                newClipIds.append(item.clipId)
        target.scenesDsl = {"scenes": newScenes}
        target.clipIds = newClipIds
        target.combinationHash = hashlib.sha256(
            f"tweak:{target.id}:{'-'.join(newClipIds)}:{uuid.uuid4().hex[:6]}".encode("utf-8")
        ).hexdigest()[:16]

    # 草稿或新版本重渲后一律清空审核状态回到 pending，必须重新审核才能导出
    target.reviewStatus = "pending"
    if not mustBranch:
        target.reviewNote = f"草稿已局部微调重渲至 v{target.versionNumber}（原审核状态已清空需重审）"
    logs = list(target.logs or [])
    logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [局部微调] 更新分镜/镜头/BGM 参数并触发精准重渲 (v{target.versionNumber})")
    target.logs = logs
    db.commit()

    await runHarnessClosedLoop(
        db=db,
        variantId=target.id,
        maxRepairRounds=1,
        passScoreThreshold=80.0,
        fastPreview=req.fastPreview,
        bgmTone=str(perturb.get("bgmTone") or "upbeat"),
        triggerSource="manualTweak",
        forceRerenderFirst=True,
    )
    db.refresh(target)
    if target.videoUrl:
        mp4File = settings.mediaDir / "renders" / Path(target.videoUrl).name
        if mp4File.exists():
            target.contentDigest = hashlib.sha256(mp4File.read_bytes()).hexdigest()[:32]
            db.commit()
            db.refresh(target)
    return target
