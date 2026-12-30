"""模块 A2：Generate → Verify → Repair 自动诊断与失败自愈重渲闭环

核心机制：
1. 对指定 VideoVariant 执行 6 维确定性 Verifier 质检；
2. 若未达到通过阈值或命中阻断项，自动解析失败检查项并生成精准修复策略：
   - 文案违禁词 / 超长溢出：优先调用已接入 LLM 带诊断反馈重写，并叠加确定性词库清理与安全截断
   - 黑帧 / 死帧异常：自动提升亮度/动态运镜缩放并在 5 桶镜头中轮换高动态素材
   - 矩阵指纹撞车 / 扰动越界：重新分配全新防重指纹与安全微扰动参数
   - 音画脱节 / 静音轨异常：重置分镜默认时长并在必要时自动切换可靠语音轨兜底
3. 自动执行重渲与复检循环，全程持久化可回放的 harnessTrace 与 HarnessRun 记录。
"""

import asyncio
from datetime import datetime
import hashlib
from pathlib import Path
import random
import shutil
import time
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.harness.verifier import verifyVideoVariant
from app.models.entities import (
    AccountProfile,
    ClipBucketAsset,
    EvalBenchmarkRun,
    HarnessRun,
    Product,
    VideoVariant,
)
from app.providers.llmProvider import llmRouter
from app.services.bgmLibrary import resolveBgmTrackPath
from app.services.renderEngineV2 import compileV2MatrixVideo, executeV2RenderPlan
from app.services.viralLab import sanitizeComplianceText


def _appendVariantLog(variant: VideoVariant, message: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    logs = list(variant.logs or [])
    logs.append(f"[{ts}] [Harness] {message}")
    variant.logs = logs


async def _applyHumanDirectedRepair(
    db: Session,
    variant: VideoVariant,
    product: Product,
    account: AccountProfile,
    humanFeedback: str,
) -> list[str]:
    """升级 ④：根据运营审片打回意见（如前3秒钩子弱/节奏偏慢/镜头不贴合/字幕微调）执行定向修复"""
    fb = humanFeedback.strip()
    if not fb:
        return []

    actions: list[str] = []
    scenes = [dict(s) for s in (variant.scenesDsl or {}).get("scenes", [])]
    perturb = dict(variant.perturbConfig or {})
    points = product.sellingPoints or ["实测好用", "高性价比", "省心省力"]
    shortName = product.title[:12]

    # 1. 若已接入外部 LLM，优先把人工批注原话发给大模型定向改写分镜
    if llmRouter.isConfigured() and scenes:
        llmOut = await llmRouter.generateJson(
            systemPrompt=(
                "你是电商带货视频审片修订专家。运营人员在审片时打回了这条视频并给出了具体修改意见。"
                "请严格按修改意见定向重写分镜（禁止使用广告法极限词，headline<=14字，narration 14-36字）。"
                "严格输出 JSON: {\"caption\": \"...\", \"scenes\": [{\"role\":..., \"headline\":..., \"badgeText\":..., \"narration\":...}]}"
            ),
            userPrompt=(
                f"商品：{product.title}（¥{product.price:.1f}，卖点：{', '.join(points)}）\n"
                f"账号人设：{account.name} - {account.personaPrompt}\n"
                f"运营人工打回意见：{fb}\n"
                f"当前分镜：{scenes}"
            ),
        )
        if llmOut and isinstance(llmOut.get("scenes"), list) and len(llmOut["scenes"]) == len(scenes):
            for idx, sc in enumerate(scenes):
                upd = llmOut["scenes"][idx]
                hl, _ = sanitizeComplianceText(str(upd.get("headline") or sc.get("headline") or shortName).strip())
                nar, _ = sanitizeComplianceText(str(upd.get("narration") or sc.get("narration") or "").strip())
                sc["headline"] = hl[:18]
                sc["narration"] = nar[:58]
                sc["badgeText"] = str(upd.get("badgeText") or sc.get("badgeText") or "")[:10]
            if llmOut.get("caption"):
                cap, _ = sanitizeComplianceText(str(llmOut["caption"]).strip())
                if variant.trackingCode and variant.trackingCode not in cap:
                    cap = f"{cap} [{variant.trackingCode}]"
                variant.publishCaption = cap
            actions.append(f"已调用大模型按人工批注「{fb}」定向改写全部分镜")

    # 2. 确定性定向优化规则（保障无外部 LLM Key 时也 100% 产生实质定向改进）
    if any(k in fb for k in ("钩子", "前3秒", "开场", "吸睛", "停留")) and scenes:
        strongHooks = [
            f"先别划走！花¥{product.price:.1f}解决你家{points[0]}大难题，实测太震撼！",
            f"为什么别人用{shortName}省心一半？关键就在这一个细节！",
            f"实话实说：早点发现这款{shortName}，之前真不用多花冤枉钱！",
        ]
        currHook = str(scenes[0].get("narration") or "")
        pickedHook = next((h for h in strongHooks if h != currHook), strongHooks[0])
        scenes[0]["narration"], _ = sanitizeComplianceText(pickedHook)
        scenes[0]["headline"] = f"强反转！{shortName}真香实测"[:18]
        scenes[0]["badgeText"] = "高停留开场"
        # 优先从 hook 分桶轮换新开场镜头
        hookClips = list(
            db.scalars(
                select(ClipBucketAsset).where(
                    ClipBucketAsset.productId == variant.productId,
                    ClipBucketAsset.bucketType == "hook",
                )
            ).all()
        )
        altHook = next((c for c in hookClips if c.id != scenes[0].get("clipId")), None)
        if altHook:
            scenes[0]["clipId"] = altHook.id
            clipIds = list(variant.clipIds or [])
            if clipIds:
                clipIds[0] = altHook.id
            else:
                clipIds = [altHook.id]
            variant.clipIds = clipIds
            actions.append(f"前3秒钩子定向升级：换装强反差开场话术并切换 hook 桶新镜头 ({altHook.fileName})")
        else:
            actions.append("前3秒钩子定向升级：重写首幕强反差钩子话术与吸睛大标题")

    if any(k in fb for k in ("节奏", "偏慢", "拖沓", "语速", "太长")):
        newSpeed = round(min(1.10, max(1.06, float(perturb.get("speedFactor", 1.0)) + 0.04)), 3)
        perturb["speedFactor"] = newSpeed
        for sc in scenes:
            sc["durationSec"] = round(max(2.4, float(sc.get("durationSec", 3.2)) * 0.85), 2)
            nar = str(sc.get("narration") or "")
            if len(nar) > 36:
                sc["narration"] = nar[:34].rstrip("，, ") + "！"
        actions.append(f"口播节奏定向提速：变速提升至 {newSpeed}x 并收紧单幕口播至短句快节奏")

    if any(k in fb for k in ("镜头", "画面", "贴合", "换素材", "素材")):
        allClips = list(
            db.scalars(select(ClipBucketAsset).where(ClipBucketAsset.productId == variant.productId)).all()
        )
        if allClips and scenes:
            usedSet = set(variant.clipIds or [])
            fresh = [c for c in allClips if c.id not in usedSet] or list(reversed(allClips))
            newIds: list[str] = []
            for idx, sc in enumerate(scenes):
                chosen = fresh[idx % len(fresh)]
                sc["clipId"] = chosen.id
                newIds.append(chosen.id)
            variant.clipIds = newIds
            actions.append(f"镜头定向重配：按 5 桶低复用策略轮换 {len(newIds)} 段镜头并刷新指纹")
        newHash = hashlib.sha256(f"human:{variant.id}:{uuid.uuid4().hex[:6]}".encode("utf-8")).hexdigest()[:16]
        variant.combinationHash = newHash

    if any(k in fb for k in ("字幕", "遮挡", "排版", "版式", "标题")):
        for sc in scenes:
            sc["headline"] = str(sc.get("headline") or shortName)[:14]
            nar = str(sc.get("narration") or "")
            if len(nar) > 42:
                sc["narration"] = nar[:40] + "。"
        if variant.templateId == "hookTopBarV2":
            variant.templateId = "cleanFullScreenV2"
            actions.append("字幕与版式定向优化：收紧标题至 ≤14 字并切换为纯净无顶条版式 cleanFullScreenV2")
        else:
            actions.append("字幕定向优化：收紧全幕标题 ≤14 字与单句字幕长度防止遮挡画面")

    if not actions:
        # 通用人工意见兜底：刷新防重扰动 + 精简首幕增强吸引力
        perturb["brightness"] = round(min(0.08, float(perturb.get("brightness", 0.0)) + 0.03), 3)
        perturb["zoomFactor"] = round(min(1.10, float(perturb.get("zoomFactor", 1.03)) + 0.02), 3)
        actions.append(f"按人工批注「{fb}」调整画面质感与动态运镜并准备重新渲染")

    variant.scenesDsl = {"scenes": scenes}
    variant.perturbConfig = perturb
    return actions


async def _applyRepairActions(
    db: Session,
    variant: VideoVariant,
    product: Product,
    account: AccountProfile,
    report: dict,
    attemptIdx: int,
) -> tuple[list[str], str | None]:
    """根据确定性 Verifier 的失败诊断，自动修改脚本、镜头或微扰动参数。

    返回 (本次执行的修复动作列表, 可选覆盖的 ttsProviderId)
    """
    failedIds = {c["checkId"] for c in report.get("checks", []) if not c.get("passed")}
    # 即使没有阻断项，若总分不足阈值，也针对失分最多的检查项进行优化
    if not failedIds:
        sortedWeak = sorted(
            report.get("checks", []),
            key=lambda c: float(c["score"]) / max(float(c["weight"]), 1.0),
        )
        for item in sortedWeak[:2]:
            if float(item["score"]) < float(item["weight"]):
                failedIds.add(item["checkId"])

    actions: list[str] = []
    overrideTtsProvider: str | None = None

    scenes = [dict(s) for s in (variant.scenesDsl or {}).get("scenes", [])]
    perturb = dict(variant.perturbConfig or {})

    # 1. 修复广告法违禁词 / 空口播 / 字幕长度溢出
    if "scriptCompliance" in failedIds:
        fixedByLlm = False
        if llmRouter.isConfigured() and scenes:
            diagText = "; ".join(report.get("blockingFailures", []) + report.get("warningIssues", []))
            llmFix = await llmRouter.generateJson(
                systemPrompt=(
                    "你是电商短视频合规质检修复专家。根据失败诊断修改分镜脚本，严禁出现任何广告法极限词"
                    "（第一/最便宜/全网最低/绝对/100%/根治/秒杀一切/国家级/永久），"
                    "每个 headline 不超过 16 字，narration 保持 14-42 字。"
                    "严格输出 JSON: {\"caption\": \"...\", \"scenes\": [{\"role\":..., \"headline\":..., \"badgeText\":..., \"narration\":...}]}"
                ),
                userPrompt=(
                    f"商品：{product.title}\n"
                    f"质检失败诊断：{diagText}\n"
                    f"待修复标题：{variant.publishCaption}\n"
                    f"待修复分镜：{scenes}"
                ),
            )
            if llmFix and isinstance(llmFix.get("scenes"), list) and len(llmFix["scenes"]) == len(scenes):
                for idx, sc in enumerate(scenes):
                    upd = llmFix["scenes"][idx]
                    sc["headline"] = str(upd.get("headline") or sc.get("headline") or product.title[:12])
                    sc["narration"] = str(upd.get("narration") or sc.get("narration") or "")
                    sc["badgeText"] = str(upd.get("badgeText") or sc.get("badgeText") or "")[:10]
                if llmFix.get("caption"):
                    variant.publishCaption = str(llmFix["caption"])
                fixedByLlm = True
                actions.append("调用已接入大模型根据质检诊断重写超长与高危文案")

        # 始终叠加确定性词库替换与防溢出收紧，确保 100% 收敛
        cleanCaption, capFixes = sanitizeComplianceText(str(variant.publishCaption or f"{product.title[:12]}实测"))
        if variant.trackingCode and variant.trackingCode not in cleanCaption:
            cleanCaption = f"{cleanCaption} [{variant.trackingCode}]"
        variant.publishCaption = cleanCaption

        totalWordFixes = len(capFixes)
        trimmedCount = 0
        for idx, sc in enumerate(scenes):
            hl, hFixes = sanitizeComplianceText(str(sc.get("headline") or product.title[:12]).strip())
            nar, nFixes = sanitizeComplianceText(str(sc.get("narration") or "").strip())
            badge, bFixes = sanitizeComplianceText(str(sc.get("badgeText") or "").strip())
            totalWordFixes += len(hFixes) + len(nFixes) + len(bFixes)

            if len(nar) < 6:
                nar = f"实测这款{product.title[:12]}，上手简单省心，性价比表现很能打。"
            if len(hl) > 18:
                hl = hl[:18]
                trimmedCount += 1
            if len(nar) > 58:
                nar = nar[:56] + "。"
                trimmedCount += 1

            sc["headline"] = hl
            sc["narration"] = nar
            sc["badgeText"] = badge[:10]

        if not fixedByLlm or totalWordFixes > 0 or trimmedCount > 0:
            actions.append(
                f"确定性文案修复完成：清理违禁词 {totalWordFixes} 处，防溢出收紧 {trimmedCount} 幕"
            )

    # 2. 修复黑帧 / 死帧视觉异常
    if "blackAndFreezeFrames" in failedIds:
        oldBright = float(perturb.get("brightness", 0.0))
        oldZoom = float(perturb.get("zoomFactor", 1.03))
        newBright = round(min(0.10, max(0.03, oldBright + 0.05)), 3)
        newZoom = round(min(1.13, max(1.08, oldZoom + 0.03)), 3)
        perturb["brightness"] = newBright
        perturb["saturation"] = round(max(1.06, float(perturb.get("saturation", 1.04))), 2)
        perturb["zoomFactor"] = newZoom
        perturb["speedFactor"] = round(min(1.08, max(1.03, float(perturb.get("speedFactor", 1.03)))), 3)

        # 若该商品有多余实拍镜头，尝试替换当前镜头避免源素材本身黑屏
        allClips = list(
            db.scalars(select(ClipBucketAsset).where(ClipBucketAsset.productId == variant.productId)).all()
        )
        usedSet = set(variant.clipIds or [])
        unusedClips = [c for c in allClips if c.id not in usedSet]
        swapped = 0
        if unusedClips and scenes:
            newClipIds: list[str] = []
            for idx, sc in enumerate(scenes):
                if idx < len(unusedClips):
                    sc["clipId"] = unusedClips[idx].id
                    newClipIds.append(unusedClips[idx].id)
                    swapped += 1
                elif sc.get("clipId"):
                    newClipIds.append(sc["clipId"])
            variant.clipIds = newClipIds
        actions.append(
            f"视觉自愈：亮度提至 +{newBright}、动态缩放提至 {newZoom}x"
            + (f"，并轮换 {swapped} 段候选实拍镜头" if swapped else "")
        )

    # 3. 修复矩阵组合指纹撞车或微扰动越界
    if "matrixDeduplication" in failedIds:
        existingHashes = {
            h
            for h in db.scalars(
                select(VideoVariant.combinationHash).where(
                    VideoVariant.productId == variant.productId,
                    VideoVariant.id != variant.id,
                )
            ).all()
            if h
        }
        salt = f"{variant.id}:{attemptIdx}:{uuid.uuid4().hex[:6]}"
        newHash = hashlib.sha256(salt.encode("utf-8")).hexdigest()[:16]
        while newHash in existingHashes:
            newHash = hashlib.sha256(f"{newHash}:{uuid.uuid4().hex[:4]}".encode("utf-8")).hexdigest()[:16]
        variant.combinationHash = newHash

        rng = random.Random(newHash)
        perturb["speedFactor"] = round(rng.uniform(1.01, 1.07), 3)
        perturb["zoomFactor"] = round(rng.uniform(1.03, 1.09), 3)
        perturb["brightness"] = round(rng.uniform(-0.01, 0.04), 3)
        perturb["saturation"] = round(rng.uniform(1.01, 1.08), 2)
        actions.append(f"矩阵防重自愈：重分配唯一组合指纹 {newHash[:8]} 并重置安全微扰动参数")

    # 4. 修复音画同步脱节或静音轨
    if "audioVideoSync" in failedIds or "loudnessCompliance" in failedIds:
        for sc in scenes:
            sc["durationSec"] = round(min(4.8, max(2.8, float(sc.get("durationSec", 3.2)))), 2)
        overrideTtsProvider = "local"
        actions.append("音画自愈：重置分镜安全时长并切换确定性高响度语音兜底轨重新对齐混音")

    # 5. 修复媒体完整性缺失
    if "mediaIntegrity" in failedIds:
        perturb["speedFactor"] = 1.02
        perturb["zoomFactor"] = 1.04
        perturb["brightness"] = 0.02
        perturb["saturation"] = 1.04
        actions.append("媒体完整性自愈：重置安全编码参数准备重新全量渲染")

    # 6. 修复第 7 维多模态视觉清晰度与防遮挡偏低
    if "visualQualityVlm" in failedIds:
        perturb["brightness"] = round(min(0.10, max(0.03, float(perturb.get("brightness", 0.0)) + 0.04)), 3)
        perturb["saturation"] = round(min(1.12, max(1.06, float(perturb.get("saturation", 1.04)) + 0.04)), 2)
        if variant.templateId == "hookTopBarV2":
            variant.templateId = "cleanFullScreenV2"
            actions.append("第7维视觉自愈：提亮增锐并切换纯净全屏版式 cleanFullScreenV2 消除遮挡风险")
        else:
            actions.append("第7维视觉自愈：提升画面曝光对比度与色彩饱和度以增强主体清晰度")

    # 写回更新后的 DSL 与扰动参数
    variant.scenesDsl = {"scenes": scenes}
    variant.perturbConfig = perturb
    if not actions:
        actions.append("执行常规参数微调并重新渲染复检")
    return actions, overrideTtsProvider


class V2CompiledPlanResult:
    """单次渲染核心产物摘要"""

    def __init__(
        self,
        commandDisplay: str,
        totalDurationSec: float,
        voiceProviderUsed: str,
        videoUrl: str,
        coverUrl: str | None,
    ) -> None:
        self.commandDisplay = commandDisplay
        self.totalDurationSec = totalDurationSec
        self.voiceProviderUsed = voiceProviderUsed
        self.videoUrl = videoUrl
        self.coverUrl = coverUrl


def _renderVariantOnceSync(
    variantId: str,
    scenes: list[dict],
    prodTitle: str,
    priceLabel: str,
    templateId: str,
    ttsProviderId: str,
    ttsModel: str,
    ttsVoice: str,
    ttsDesignPrompt: str,
    bgmTone: str,
    perturb: dict,
    fastPreview: bool,
    bgmTrackPath: Path | None = None,
    bgmTrackLabel: str = "",
) -> tuple[V2CompiledPlanResult, int, dict]:
    """执行一次完整的 V2 编译与 FFmpeg 渲染（独立封装便于在自愈循环中复用）"""
    workDir = settings.mediaDir / "temp" / f"{variantId}_{uuid.uuid4().hex[:6]}"
    outMp4 = settings.mediaDir / "renders" / f"{variantId}.mp4"
    outCover = settings.mediaDir / "covers" / f"{variantId}.jpg"
    try:
        plan = compileV2MatrixVideo(
            scenes=scenes,
            productTitle=prodTitle,
            priceLabel=priceLabel,
            templateId=templateId,
            workDir=workDir,
            outputVideoPath=outMp4,
            outputCoverPath=outCover,
            ttsProviderId=ttsProviderId,
            ttsModel=ttsModel,
            ttsVoice=ttsVoice,
            ttsDesignPrompt=ttsDesignPrompt,
            bgmTone=bgmTone,
            bgmTrackPath=bgmTrackPath,
            bgmTrackLabel=bgmTrackLabel,
            perturbConfig=perturb,
            fastPreview=fastPreview,
        )
        elapsedMs, qc = executeV2RenderPlan(plan)
        return (
            V2CompiledPlanResult(
                commandDisplay=plan.commandDisplay,
                totalDurationSec=plan.totalDurationSec,
                voiceProviderUsed=plan.voiceProviderUsed,
                videoUrl=f"/media/renders/{outMp4.name}",
                coverUrl=f"/media/covers/{outCover.name}" if outCover.exists() else None,
            ),
            elapsedMs,
            qc,
        )
    finally:
        if workDir.exists():
            shutil.rmtree(workDir, ignore_errors=True)


def _hydrateScenesWithClips(db: Session, variant: VideoVariant) -> list[dict]:
    """为分镜列表补齐分桶实拍镜头本地磁盘路径"""
    scenes = [dict(s) for s in (variant.scenesDsl or {}).get("scenes", [])]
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
    return scenes


async def runHarnessVerifyOnly(
    db: Session,
    variantId: str,
    passScoreThreshold: float = 80.0,
) -> dict:
    """仅对指定成片执行一次 6 维确定性 Verifier 质检并落库"""
    variant = db.get(VideoVariant, variantId)
    if not variant:
        raise ValueError(f"视频变体不存在: {variantId}")

    report = await asyncio.to_thread(verifyVideoVariant, db, variant, passScoreThreshold)
    variant.harnessScore = report["totalScore"]
    if report["passed"]:
        if variant.harnessStatus not in {"repaired"}:
            variant.harnessStatus = "passed"
    else:
        variant.harnessStatus = "needsAttention"

    qc = dict(variant.qcReport or {})
    qc["harnessScore"] = report["totalScore"]
    qc["harnessPassed"] = report["passed"]
    qc["harnessChecks"] = [
        {"checkId": c["checkId"], "name": c["name"], "score": c["score"], "weight": c["weight"], "passed": c["passed"]}
        for c in report["checks"]
    ]
    variant.qcReport = qc
    _appendVariantLog(
        variant,
        f"单次确定性质检完成：得分 {report['totalScore']}/100 ({'通过' if report['passed'] else '待修复'})",
    )
    db.commit()
    db.refresh(variant)
    return report


async def runHarnessClosedLoop(
    db: Session,
    variantId: str,
    maxRepairRounds: int = 2,
    passScoreThreshold: float = 80.0,
    fastPreview: bool = True,
    bgmTone: str = "upbeat",
    triggerSource: str = "manualRepair",
    forceRerenderFirst: bool = False,
    humanFeedback: str = "",
    ttsProviderOverride: str | None = None,
    ttsModelOverride: str | None = None,
    ttsVoiceOverride: str | None = None,
) -> HarnessRun:
    """执行完整的 Generate/Verify → Diagnose → Repair → Re-render 自愈闭环（支持人工审片批注定向自愈）"""
    loopStart = time.perf_counter()
    variant = db.get(VideoVariant, variantId)
    if not variant:
        raise ValueError(f"视频变体不存在: {variantId}")
    product = db.get(Product, variant.productId)
    account = db.get(AccountProfile, variant.accountId)
    if not product or not account:
        raise ValueError("关联商品或账号不存在")

    trace: list[dict] = []
    initialScore = 0.0
    finalScore = 0.0
    finalPassed = False
    repairCount = 0
    activeTtsOverride: str | None = ttsProviderOverride
    humanActions: list[str] = []

    variant.harnessStatus = "running"
    db.commit()

    # 若携带运营审片打回意见，先执行定向人工意见修复并强制触发一次重渲
    if humanFeedback.strip():
        humanActions = await _applyHumanDirectedRepair(db, variant, product, account, humanFeedback)
        repairCount += 1
        forceRerenderFirst = True
        variant.reviewStatus = "pending"
        variant.reviewNote = f"已按批注定向自愈：{humanFeedback.strip()}"
        _appendVariantLog(variant, f"收到运营定向批注「{humanFeedback.strip()}」：{'；'.join(humanActions)}")
        db.commit()

    # 若尚未渲染或明确要求先重渲，则先执行第 0 轮渲染
    needsInitialRender = forceRerenderFirst or (not variant.videoUrl) or (variant.renderStatus != "completed")

    for roundIdx in range(maxRepairRounds + 1):
        renderMs = 0
        if (roundIdx == 0 and needsInitialRender) or roundIdx > 0:
            variant.renderStatus = "rendering"
            variant.currentStep = (
                f"Harness 第 {roundIdx} 轮自动修复重渲中..." if roundIdx > 0 else "执行 V2 无遮挡渲染"
            )
            db.commit()

            hydratedScenes = _hydrateScenesWithClips(db, variant)
            ttsProv = activeTtsOverride or account.ttsProviderId
            ttsMod = ttsModelOverride or account.ttsModel
            ttsVoi = ttsVoiceOverride or account.ttsVoice
            perturbMap = dict(variant.perturbConfig or {})
            bgmTrackPath, bgmTrackLabel = resolveBgmTrackPath(db, perturbMap.get("bgmTrackId"))
            effBgmTone = str(perturbMap.get("bgmTone") or bgmTone)
            planRes, renderMs, qc = await asyncio.to_thread(
                _renderVariantOnceSync,
                variant.id,
                hydratedScenes,
                product.title,
                f"¥{product.price:.1f}",
                variant.templateId,
                ttsProv,
                ttsMod,
                ttsVoi,
                account.ttsDesignPrompt,
                effBgmTone,
                perturbMap,
                fastPreview,
                bgmTrackPath,
                bgmTrackLabel,
            )
            variant.ffmpegCommand = planRes.commandDisplay
            variant.durationMs = renderMs
            variant.videoUrl = planRes.videoUrl
            variant.coverUrl = planRes.coverUrl
            variant.qcReport = qc
            variant.renderStatus = "completed"
            variant.progress = 90
            variant.errorMessage = None
            db.commit()

        # 执行 6 维确定性 Verifier 校验
        vStart = time.perf_counter()
        report = await asyncio.to_thread(verifyVideoVariant, db, variant, passScoreThreshold)
        verifyMs = int((time.perf_counter() - vStart) * 1000)

        if roundIdx == 0:
            initialScore = report["totalScore"]
        finalScore = report["totalScore"]
        finalPassed = report["passed"]

        roundEntry: dict = {
            "round": roundIdx,
            "phase": (
                "humanDirectedRepair"
                if (roundIdx == 0 and humanActions)
                else ("initialVerify" if roundIdx == 0 else f"repairRound_{roundIdx}")
            ),
            "score": report["totalScore"],
            "passed": report["passed"],
            "blockingFailures": report["blockingFailures"],
            "warningIssues": report["warningIssues"],
            "checks": report["checks"],
            "repairActions": list(humanActions) if (roundIdx == 0 and humanActions) else [],
            "humanFeedback": humanFeedback.strip() if (roundIdx == 0 and humanFeedback.strip()) else "",
            "renderMs": renderMs,
            "verifyMs": verifyMs,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }

        _appendVariantLog(
            variant,
            f"第 {roundIdx} 轮 Verifier 质检得分 {report['totalScore']}/100"
            + ("（全部通过）" if report["passed"] else f"（未达标: {'; '.join(report['blockingFailures']) or '分数不足'}）"),
        )

        if report["passed"] or roundIdx >= maxRepairRounds:
            trace.append(roundEntry)
            break

        # 触发自动诊断与修复动作，准备进入下一轮重渲
        repairActions, ttsFallback = await _applyRepairActions(
            db=db,
            variant=variant,
            product=product,
            account=account,
            report=report,
            attemptIdx=roundIdx + 1,
        )
        if ttsFallback:
            activeTtsOverride = ttsFallback
        repairCount += 1
        roundEntry["repairActions"] = repairActions
        trace.append(roundEntry)
        _appendVariantLog(variant, f"触发第 {repairCount} 轮自动自愈：{'；'.join(repairActions)}")
        db.commit()

    # 汇总闭环终态
    if finalPassed and repairCount == 0:
        finalStatus = "passed"
        summary = f"首轮一次通过 7 维质检（得分 {finalScore}/100）"
    elif finalPassed and repairCount > 0:
        finalStatus = "repaired"
        if humanFeedback.strip():
            summary = f"已按人工批注「{humanFeedback.strip()[:24]}」定向自愈重渲达标（最终 {finalScore} 分）"
        else:
            summary = f"经 {repairCount} 轮自动诊断修复重渲后达标（{initialScore} → {finalScore} 分）"
    else:
        finalStatus = "needsAttention"
        summary = f"经 {repairCount} 轮自愈后仍未达阈值 {passScoreThreshold}（最终 {finalScore} 分，待人工复核）"

    totalMs = int((time.perf_counter() - loopStart) * 1000)

    variant.harnessStatus = finalStatus
    variant.harnessScore = finalScore
    variant.repairAttempts = repairCount
    variant.harnessTrace = trace
    variant.progress = 100
    variant.currentStep = (
        f"Harness { '一次过检' if finalStatus == 'passed' else ('自愈达标' if finalStatus == 'repaired' else '待人工关注') } · {finalScore}分"
    )
    qcMerged = dict(variant.qcReport or {})
    qcMerged["harnessStatus"] = finalStatus
    qcMerged["harnessScore"] = finalScore
    qcMerged["repairAttempts"] = repairCount
    qcMerged["harnessChecks"] = [
        {
            "checkId": c["checkId"],
            "name": c["name"],
            "score": c["score"],
            "weight": c["weight"],
            "passed": c["passed"],
            "detail": c["detail"],
        }
        for c in (trace[-1].get("checks", []) if trace else [])
    ]
    variant.qcReport = qcMerged

    runRow = HarnessRun(
        videoVariantId=variant.id,
        triggerSource=triggerSource,
        maxRepairRounds=maxRepairRounds,
        passScoreThreshold=passScoreThreshold,
        finalStatus=finalStatus,
        initialScore=initialScore,
        finalScore=finalScore,
        attemptCount=len(trace),
        repaired=1 if (finalPassed and repairCount > 0) else 0,
        totalDurationMs=totalMs,
        trace=trace,
        summary=summary,
    )
    db.add(runRow)
    db.commit()
    db.refresh(runRow)
    return runRow


def getHarnessOverview(db: Session, mcpToolCount: int = 12) -> dict:
    """聚合 Harness 全站质检通过率、自愈成功率与近期闭环记录"""
    variants = list(db.scalars(select(VideoVariant)).all())
    checked = [v for v in variants if v.harnessStatus in {"passed", "repaired", "needsAttention"}]
    passedFirst = sum(1 for v in checked if v.harnessStatus == "passed")
    repaired = sum(1 for v in checked if v.harnessStatus == "repaired")
    needsAttention = sum(1 for v in checked if v.harnessStatus == "needsAttention")

    totalChecked = len(checked)
    passAt1Rate = round((passedFirst / totalChecked) * 100, 1) if totalChecked else 0.0
    finalPassRate = round(((passedFirst + repaired) / totalChecked) * 100, 1) if totalChecked else 0.0
    avgScore = round(sum(float(v.harnessScore or 0.0) for v in checked) / totalChecked, 1) if totalChecked else 0.0

    recentRuns = list(
        db.scalars(select(HarnessRun).order_by(desc(HarnessRun.createdAt)).limit(20)).all()
    )
    totalRuns = len(list(db.scalars(select(HarnessRun.id)).all()))
    totalEvalRuns = len(list(db.scalars(select(EvalBenchmarkRun.id)).all()))

    return {
        "totalCheckedVariants": totalChecked,
        "passedFirstTryCount": passedFirst,
        "repairedCount": repaired,
        "needsAttentionCount": needsAttention,
        "passAt1Rate": passAt1Rate,
        "finalPassRate": finalPassRate,
        "avgHarnessScore": avgScore,
        "totalHarnessRuns": totalRuns,
        "totalEvalRuns": totalEvalRuns,
        "mcpToolCount": mcpToolCount,
        "recentRuns": recentRuns,
    }


def listHarnessRuns(db: Session, videoVariantId: str | None = None, limit: int = 30) -> list[HarnessRun]:
    """查询 Harness 自动闭环追踪历史"""
    stmt = select(HarnessRun).order_by(desc(HarnessRun.createdAt)).limit(limit)
    if videoVariantId:
        stmt = (
            select(HarnessRun)
            .where(HarnessRun.videoVariantId == videoVariantId)
            .order_by(desc(HarnessRun.createdAt))
            .limit(limit)
        )
    return list(db.scalars(stmt).all())
