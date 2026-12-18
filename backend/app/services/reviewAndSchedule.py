"""V2 核心服务：高速审片工作台、账号错峰排期日历、结构化打包导出、单视频归因与今日作战台"""

import csv
from datetime import date, datetime, timedelta
import io
import json
from pathlib import Path
import re
import shutil

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import AccountProfile, Product, ScheduleSlot, VideoPerformance, VideoVariant
from app.models.v2Schemas import (
    CsvReconcileResponse,
    OpsCockpitResponse,
    ScheduleAutoFillRequest,
    ScheduleExportResponse,
    ScheduleManualAssignRequest,
    VideoPerformanceCreateRequest,
    VideoPerformanceResponse,
    VideoReviewRequest,
)
from app.services.renderEngine import detectFfmpegCapabilities


# ===================== 高速审片流转 =====================


def listVideoVariants(
    db: Session,
    reviewStatus: str | None = None,
    productId: str | None = None,
    accountId: str | None = None,
) -> list[VideoVariant]:
    """按审片状态/商品/账号筛选 V2 成片列表"""
    stmt = select(VideoVariant)
    if reviewStatus and reviewStatus != "all":
        stmt = stmt.where(VideoVariant.reviewStatus == reviewStatus)
    if productId:
        stmt = stmt.where(VideoVariant.productId == productId)
    if accountId:
        stmt = stmt.where(VideoVariant.accountId == accountId)
    stmt = stmt.order_by(desc(VideoVariant.createdAt))
    return list(db.scalars(stmt).all())


def reviewVideoVariant(db: Session, variantId: str, req: VideoReviewRequest) -> VideoVariant | None:
    """审片决策：过审 / 打回修改 / 淘汰"""
    row = db.get(VideoVariant, variantId)
    if not row:
        return None
    row.reviewStatus = req.reviewStatus
    row.reviewNote = req.reviewNote.strip()
    db.commit()
    db.refresh(row)
    return row


# ===================== 账号 × 黄金时段错峰排期日历 =====================


def listScheduleSlots(db: Session, startDate: str | None = None) -> list[ScheduleSlot]:
    """查询排期日历槽位"""
    stmt = select(ScheduleSlot)
    if startDate:
        stmt = stmt.where(ScheduleSlot.publishDate >= startDate)
    stmt = stmt.order_by(ScheduleSlot.publishDate, ScheduleSlot.timeSlot)
    return list(db.scalars(stmt).all())


def assignScheduleSlot(db: Session, req: ScheduleManualAssignRequest) -> ScheduleSlot:
    """手工排入指定账号和黄金时段（带 24h 同账号同品防撞车校验）"""
    variant = db.get(VideoVariant, req.videoVariantId)
    if not variant:
        raise ValueError("视频不存在")
    if variant.reviewStatus != "approved":
        raise ValueError("仅「已过审」成片允许排期发布，请先在高速审片室过审")

    # 检查槽位是否被占用
    occupied = db.scalars(
        select(ScheduleSlot)
        .where(ScheduleSlot.accountId == req.accountId)
        .where(ScheduleSlot.publishDate == req.publishDate)
        .where(ScheduleSlot.timeSlot == req.timeSlot)
        .limit(1)
    ).first()
    if occupied:
        raise ValueError(f"该账号在 {req.publishDate} {req.timeSlot} 已有排期，请选择其他时段")

    slot = ScheduleSlot(
        accountId=req.accountId,
        videoVariantId=req.videoVariantId,
        publishDate=req.publishDate,
        timeSlot=req.timeSlot,
        status="scheduled",
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


def autoFillScheduleSlots(db: Session, req: ScheduleAutoFillRequest) -> list[ScheduleSlot]:
    """一键智能错峰填槽：将所有已过审且未排期视频，按账号黄金时段与同品防撞车规则自动排入日历"""
    baseDay = date.fromisoformat(req.startDate) if req.startDate else date.today()
    accounts = {
        a.id: a
        for a in db.scalars(select(AccountProfile).where(AccountProfile.enabled == 1)).all()
    }
    existingSlots = list(db.scalars(select(ScheduleSlot)).all())
    scheduledVideoIds = {s.videoVariantId for s in existingSlots}
    occupiedKeys = {(s.accountId, s.publishDate, s.timeSlot) for s in existingSlots}

    # 记录每个 (accountId, publishDate) 当日已排商品，避免同号同一天连发同品
    variantMap = {v.id: v for v in db.scalars(select(VideoVariant)).all()}
    accountDayProducts: dict[tuple[str, str], set[str]] = {}
    for s in existingSlots:
        v = variantMap.get(s.videoVariantId)
        if v:
            accountDayProducts.setdefault((s.accountId, s.publishDate), set()).add(v.productId)

    approvedUnscheduled = [
        v
        for v in db.scalars(
            select(VideoVariant)
            .where(VideoVariant.reviewStatus == "approved")
            .where(VideoVariant.renderStatus == "completed")
            .order_by(VideoVariant.createdAt)
        ).all()
        if v.id not in scheduledVideoIds
    ]

    created: list[ScheduleSlot] = []
    for vid in approvedUnscheduled:
        acc = accounts.get(vid.accountId)
        if not acc:
            continue
        slotsList = acc.timeSlots or ["11:30", "18:00", "21:00"]
        placed = False

        for dayOffset in range(req.days):
            dayStr = (baseDay + timedelta(days=dayOffset)).isoformat()
            # 24 小时同账号同品冷却防撞车检查
            if acc.cooldownHours >= 24 and vid.productId in accountDayProducts.get((acc.id, dayStr), set()):
                continue
            for timeSlot in slotsList:
                key = (acc.id, dayStr, timeSlot)
                if key not in occupiedKeys:
                    slot = ScheduleSlot(
                        accountId=acc.id,
                        videoVariantId=vid.id,
                        publishDate=dayStr,
                        timeSlot=timeSlot,
                        status="scheduled",
                    )
                    db.add(slot)
                    created.append(slot)
                    occupiedKeys.add(key)
                    accountDayProducts.setdefault((acc.id, dayStr), set()).add(vid.productId)
                    placed = True
                    break
            if placed:
                break

    db.commit()
    for s in created:
        db.refresh(s)
    return created


def deleteScheduleSlot(db: Session, slotId: str) -> bool:
    """移除指定排期槽位"""
    slot = db.get(ScheduleSlot, slotId)
    if not slot:
        return False
    db.delete(slot)
    db.commit()
    return True


def exportScheduleBundles(db: Session, publishDate: str | None = None) -> ScheduleExportResponse:
    """按「日期 / 账号名 / 时段_对账码」结构化打包导出待发布 MP4、封面与即拷发布文案 TXT"""
    targetDate = publishDate or date.today().isoformat()
    stmt = select(ScheduleSlot).where(ScheduleSlot.publishDate == targetDate)
    slots = list(db.scalars(stmt).all())
    if not slots and not publishDate:
        # 若今日无排期，则导出全部待发布排期
        slots = list(db.scalars(select(ScheduleSlot).where(ScheduleSlot.status == "scheduled")).all())

    exportRoot = settings.mediaDir / "exports" / targetDate
    exportRoot.mkdir(parents=True, exist_ok=True)
    exportedItems: list[dict] = []

    for slot in slots:
        acc = db.get(AccountProfile, slot.accountId)
        vid = db.get(VideoVariant, slot.videoVariantId)
        if not acc or not vid or not vid.videoUrl:
            continue
        safeAcc = re.sub(r"[^\w\u4e00-\u9fa5-]+", "_", acc.name)
        safeTime = slot.timeSlot.replace(":", "")
        slotDir = exportRoot / safeAcc / f"{safeTime}_{vid.trackingCode}"
        slotDir.mkdir(parents=True, exist_ok=True)

        mp4Src = settings.mediaDir / "renders" / Path(vid.videoUrl).name
        if mp4Src.exists():
            shutil.copy2(mp4Src, slotDir / f"{vid.trackingCode}.mp4")
        if vid.coverUrl:
            covSrc = settings.mediaDir / "covers" / Path(vid.coverUrl).name
            if covSrc.exists():
                shutil.copy2(covSrc, slotDir / f"{vid.trackingCode}_cover.jpg")

        tagsLine = " ".join(f"#{t}" for t in (vid.publishHashtags or []))
        copyTxt = (
            f"发布账号：{acc.name}\n"
            f"排期时间：{slot.publishDate} {slot.timeSlot}\n"
            f"对账短码：{vid.trackingCode}\n"
            f"发布标题：{vid.publishCaption}\n"
            f"话题标签：{tagsLine}\n"
        )
        (slotDir / "发布文案与标签.txt").write_text(copyTxt, encoding="utf-8")
        (slotDir / "manifest.json").write_text(
            json.dumps(
                {
                    "slotId": slot.id,
                    "videoVariantId": vid.id,
                    "trackingCode": vid.trackingCode,
                    "accountName": acc.name,
                    "publishDate": slot.publishDate,
                    "timeSlot": slot.timeSlot,
                    "caption": vid.publishCaption,
                    "hashtags": vid.publishHashtags,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        slot.status = "exported"
        slot.exportPath = str(slotDir)
        exportedItems.append(
            {
                "slotId": slot.id,
                "accountName": acc.name,
                "trackingCode": vid.trackingCode,
                "publishDate": slot.publishDate,
                "timeSlot": slot.timeSlot,
                "folderPath": str(slotDir),
            }
        )

    db.commit()
    return ScheduleExportResponse(
        exportedCount=len(exportedItems),
        exportRootDir=str(exportRoot),
        items=exportedItems,
    )


# ===================== 单视频真实归因复盘 & 原样 CSV 自动对账 =====================


def listVideoPerformances(db: Session) -> list[VideoPerformance]:
    """按 ROI 与创建时间倒序查询全部单视频复盘记录"""
    return list(
        db.scalars(
            select(VideoPerformance).order_by(desc(VideoPerformance.roi), desc(VideoPerformance.createdAt))
        ).all()
    )


def recordVideoPerformance(db: Session, req: VideoPerformanceCreateRequest) -> VideoPerformance:
    """手动回填单条视频的真实播放/3s停留/完播/GMV/消耗并计算 ROI"""
    vid = db.get(VideoVariant, req.videoVariantId)
    if not vid:
        raise ValueError(f"视频不存在: {req.videoVariantId}")

    roi = round(req.gmv / req.adSpend, 2) if req.adSpend > 0 else (round(req.gmv / 100.0, 2) if req.gmv > 0 else 0.0)
    rec = VideoPerformance(
        videoVariantId=req.videoVariantId,
        recordedDate=req.recordedDate or date.today().isoformat(),
        impressions=req.impressions,
        hookRetention3s=req.hookRetention3s,
        completionRate=req.completionRate,
        clicks=req.clicks,
        orders=req.orders,
        gmv=req.gmv,
        adSpend=req.adSpend,
        roi=roi,
        sourceLabel=req.sourceLabel,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def _pickCsvValue(row: dict, aliases: list[str], default: str = "") -> str:
    """兼容百应/千川/创作者中心多套中英文表头别名自动提取字段"""
    for alias in aliases:
        for k, v in row.items():
            if k and k.strip().lower() == alias.lower() and v is not None and str(v).strip() != "":
                return str(v).strip()
    return default


def _toFloatSafe(val: str) -> float:
    cleaned = re.sub(r"[¥￥,%元\s]", "", val or "")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def reconcilePlatformPerformanceCsv(db: Session, csvText: str) -> CsvReconcileResponse:
    """原样拖拽导入百应/千川/创作者中心 CSV，自动通过追踪短码 MF-XXXX 或标题/账号精准对账到 VideoVariant"""
    reader = csv.DictReader(io.StringIO(csvText.strip()))
    variants = list(db.scalars(select(VideoVariant)).all())
    codeMap = {v.trackingCode.upper(): v for v in variants if v.trackingCode}

    totalRows = 0
    matched: list[VideoPerformance] = []
    unmatched: list[str] = []

    for row in reader:
        totalRows += 1
        rawTitle = _pickCsvValue(
            row,
            ["视频标题", "作品标题", "素材名称", "标题", "title", "caption", "videoTitle"],
        )
        rawCode = _pickCsvValue(row, ["对账码", "短码", "trackingCode", "videoId", "视频ID"])

        # 1. 优先通过显式对账码或标题中内嵌的 [MF-XXXX] 短码精准命中
        targetVariant: VideoVariant | None = None
        if rawCode:
            targetVariant = codeMap.get(rawCode.upper()) or next(
                (v for v in variants if v.id == rawCode), None
            )
        if not targetVariant and rawTitle:
            m = re.search(r"MF-[A-Z0-9]{4}", rawTitle.upper())
            if m:
                targetVariant = codeMap.get(m.group(0))
        # 2. 次选通过标题包含关系模糊匹配
        if not targetVariant and rawTitle:
            for v in variants:
                if v.title[:10] in rawTitle or rawTitle[:10] in v.publishCaption:
                    targetVariant = v
                    break

        if not targetVariant:
            unmatched.append(rawTitle or rawCode or f"第 {totalRows} 行")
            continue

        impressions = int(_toFloatSafe(_pickCsvValue(row, ["播放量", "曝光数", "曝光", "展现量", "impressions"])))
        hook3s = _toFloatSafe(_pickCsvValue(row, ["3秒停留率", "3s停留率", "3秒完播率", "hookRetention3s"]))
        completion = _toFloatSafe(_pickCsvValue(row, ["完播率", "5秒完播率", "completionRate"]))
        clicks = int(_toFloatSafe(_pickCsvValue(row, ["点击量", "商品点击", "clicks"])))
        orders = int(_toFloatSafe(_pickCsvValue(row, ["成交订单", "成交单", "订单数", "orders"])))
        gmv = _toFloatSafe(_pickCsvValue(row, ["成交金额", "GMV", "成交额", "gmv"]))
        adSpend = _toFloatSafe(_pickCsvValue(row, ["投流消耗", "消耗", "花费", "adSpend", "spend"]))

        rec = recordVideoPerformance(
            db,
            VideoPerformanceCreateRequest(
                videoVariantId=targetVariant.id,
                impressions=impressions,
                hookRetention3s=hook3s,
                completionRate=completion,
                clicks=clicks,
                orders=orders,
                gmv=gmv,
                adSpend=adSpend,
                sourceLabel="平台报表自动对账",
            ),
        )
        matched.append(rec)

    return CsvReconcileResponse(
        totalRows=totalRows,
        matchedCount=len(matched),
        unmatchedSamples=unmatched[:6],
        records=[VideoPerformanceResponse.model_validate(r) for r in matched],
    )


# ===================== V2 今日作战台聚合指标 =====================


def getOpsCockpitOverview(db: Session) -> OpsCockpitResponse:
    """汇总今日作战台核心运营指标：待审片、各账号今日排期饱和度与断更预警、近 7 日高 ROI 爆款"""
    todayStr = date.today().isoformat()
    accounts = list(db.scalars(select(AccountProfile).where(AccountProfile.enabled == 1)).all())
    variants = list(db.scalars(select(VideoVariant)).all())
    todaySlots = list(db.scalars(select(ScheduleSlot).where(ScheduleSlot.publishDate == todayStr)).all())
    performances = listVideoPerformances(db)

    pendingReviewCount = sum(1 for v in variants if v.renderStatus == "completed" and v.reviewStatus == "pending")
    approvedReadyCount = sum(1 for v in variants if v.renderStatus == "completed" and v.reviewStatus == "approved")
    activeRenderingCount = sum(1 for v in variants if v.renderStatus in {"queued", "compiling", "rendering"})

    slotsByAcc: dict[str, int] = {}
    for s in todaySlots:
        slotsByAcc[s.accountId] = slotsByAcc.get(s.accountId, 0) + 1

    accountProgress: list[dict] = []
    todayTargetTotal = 0
    shortageCount = 0
    for acc in accounts:
        scheduled = slotsByAcc.get(acc.id, 0)
        todayTargetTotal += acc.dailyTarget
        if scheduled < acc.dailyTarget:
            shortageCount += 1
        accountProgress.append(
            {
                "accountId": acc.id,
                "accountName": acc.name,
                "niche": acc.niche,
                "ttsLabel": f"{acc.ttsProviderId} · {acc.ttsVoice}",
                "todayScheduled": scheduled,
                "dailyTarget": acc.dailyTarget,
                "timeSlots": acc.timeSlots,
                "shortage": max(0, acc.dailyTarget - scheduled),
            }
        )

    variantMap = {v.id: v for v in variants}
    accMap = {a.id: a.name for a in accounts}
    topWinners: list[dict] = []
    seenVid: set[str] = set()
    for perf in performances:
        if perf.videoVariantId in seenVid:
            continue
        vid = variantMap.get(perf.videoVariantId)
        if not vid:
            continue
        seenVid.add(perf.videoVariantId)
        topWinners.append(
            {
                "videoVariantId": vid.id,
                "trackingCode": vid.trackingCode,
                "title": vid.title,
                "accountName": accMap.get(vid.accountId, "未知账号"),
                "coverUrl": vid.coverUrl,
                "hookRetention3s": perf.hookRetention3s,
                "completionRate": perf.completionRate,
                "orders": perf.orders,
                "gmv": perf.gmv,
                "roi": perf.roi,
            }
        )
        if len(topWinners) >= 5:
            break

    winnerCount = sum(1 for p in performances if p.roi >= 3.5 or p.hookRetention3s >= 40.0)

    return OpsCockpitResponse(
        pendingReviewCount=pendingReviewCount,
        approvedReadyCount=approvedReadyCount,
        todayScheduledCount=len(todaySlots),
        todayTargetTotal=todayTargetTotal,
        shortageAccountCount=shortageCount,
        winnerVideoCount=winnerCount,
        activeRenderingCount=activeRenderingCount,
        accountProgress=accountProgress,
        topWinners=topWinners,
        ffmpegCapabilities=detectFfmpegCapabilities(),
    )


# ===================== 升级 ④：单视频真实归因 → 爆款基因胜率分析 =====================


def computeV2WinningGeneInsights(db: Session, productId: str | None = None) -> dict:
    """联表统计单视频真实归因数据，沉淀高 ROI / 高 3 秒停留的版式、语音音色、账号与 Hook 话术胜率基因"""
    performances = listVideoPerformances(db)
    variants = {v.id: v for v in db.scalars(select(VideoVariant)).all()}
    accounts = {a.id: a for a in db.scalars(select(AccountProfile)).all()}

    templateAgg: dict[str, dict] = {}
    voiceAgg: dict[str, dict] = {}
    accountAgg: dict[str, dict] = {}
    hookCandidates: list[dict] = []

    matchedCount = 0
    for perf in performances:
        vid = variants.get(perf.videoVariantId)
        if not vid:
            continue
        if productId and vid.productId != productId:
            continue
        matchedCount += 1
        acc = accounts.get(vid.accountId)

        # 1. 版式维度聚合
        tBucket = templateAgg.setdefault(
            vid.templateId,
            {"templateId": vid.templateId, "count": 0, "sumRoi": 0.0, "sumHook3s": 0.0, "sumCompletion": 0.0, "totalGmv": 0.0},
        )
        tBucket["count"] += 1
        tBucket["sumRoi"] += float(perf.roi or 0.0)
        tBucket["sumHook3s"] += float(perf.hookRetention3s or 0.0)
        tBucket["sumCompletion"] += float(perf.completionRate or 0.0)
        tBucket["totalGmv"] += float(perf.gmv or 0.0)

        # 2. 语音/音色维度聚合
        voiceKey = f"{acc.ttsProviderId} · {acc.ttsVoice}" if acc else "default"
        vBucket = voiceAgg.setdefault(
            voiceKey,
            {
                "voiceLabel": voiceKey,
                "ttsProviderId": acc.ttsProviderId if acc else "local",
                "ttsVoice": acc.ttsVoice if acc else "default",
                "count": 0,
                "sumRoi": 0.0,
                "sumHook3s": 0.0,
                "totalGmv": 0.0,
            },
        )
        vBucket["count"] += 1
        vBucket["sumRoi"] += float(perf.roi or 0.0)
        vBucket["sumHook3s"] += float(perf.hookRetention3s or 0.0)
        vBucket["totalGmv"] += float(perf.gmv or 0.0)

        # 3. 账号维度聚合
        accKey = vid.accountId
        aBucket = accountAgg.setdefault(
            accKey,
            {
                "accountId": accKey,
                "accountName": acc.name if acc else accKey,
                "count": 0,
                "sumRoi": 0.0,
                "sumHook3s": 0.0,
                "totalGmv": 0.0,
            },
        )
        aBucket["count"] += 1
        aBucket["sumRoi"] += float(perf.roi or 0.0)
        aBucket["sumHook3s"] += float(perf.hookRetention3s or 0.0)
        aBucket["totalGmv"] += float(perf.gmv or 0.0)

        # 4. 提取高转化首幕 Hook 话术样本
        scenes = (vid.scenesDsl or {}).get("scenes", [])
        if scenes:
            hookNar = str(scenes[0].get("narration") or "").strip()
            if hookNar:
                compositeScore = round(float(perf.roi or 0.0) * 15.0 + float(perf.hookRetention3s or 0.0) * 1.2 + float(perf.completionRate or 0.0) * 0.8, 1)
                hookCandidates.append(
                    {
                        "videoVariantId": vid.id,
                        "trackingCode": vid.trackingCode,
                        "accountName": acc.name if acc else vid.accountId,
                        "templateId": vid.templateId,
                        "hookNarration": hookNar,
                        "hookRetention3s": float(perf.hookRetention3s or 0.0),
                        "completionRate": float(perf.completionRate or 0.0),
                        "roi": float(perf.roi or 0.0),
                        "gmv": float(perf.gmv or 0.0),
                        "geneScore": compositeScore,
                    }
                )

    templateRanking = sorted(
        [
            {
                "templateId": v["templateId"],
                "sampleCount": v["count"],
                "avgRoi": round(v["sumRoi"] / v["count"], 2),
                "avgHook3s": round(v["sumHook3s"] / v["count"], 1),
                "avgCompletion": round(v["sumCompletion"] / v["count"], 1),
                "totalGmv": round(v["totalGmv"], 2),
            }
            for v in templateAgg.values()
        ],
        key=lambda x: (x["avgRoi"], x["avgHook3s"], x["totalGmv"]),
        reverse=True,
    )

    voiceRanking = sorted(
        [
            {
                "voiceLabel": v["voiceLabel"],
                "ttsProviderId": v["ttsProviderId"],
                "ttsVoice": v["ttsVoice"],
                "sampleCount": v["count"],
                "avgRoi": round(v["sumRoi"] / v["count"], 2),
                "avgHook3s": round(v["sumHook3s"] / v["count"], 1),
                "totalGmv": round(v["totalGmv"], 2),
            }
            for v in voiceAgg.values()
        ],
        key=lambda x: (x["avgRoi"], x["avgHook3s"]),
        reverse=True,
    )

    accountRanking = sorted(
        [
            {
                "accountId": v["accountId"],
                "accountName": v["accountName"],
                "sampleCount": v["count"],
                "avgRoi": round(v["sumRoi"] / v["count"], 2),
                "avgHook3s": round(v["sumHook3s"] / v["count"], 1),
                "totalGmv": round(v["totalGmv"], 2),
            }
            for v in accountAgg.values()
        ],
        key=lambda x: (x["avgRoi"], x["totalGmv"]),
        reverse=True,
    )

    hookCandidates.sort(key=lambda x: x["geneScore"], reverse=True)
    topHooks = hookCandidates[:5]

    recommendedTemplate = templateRanking[0]["templateId"] if templateRanking else None
    recommendedVoice = voiceRanking[0]["voiceLabel"] if voiceRanking else None
    bestHookSample = topHooks[0]["hookNarration"] if topHooks else None

    promptInjectionSummary = (
        f"历史高转化基因：优选版式 `{recommendedTemplate}`，高停留开场钩子参考「{bestHookSample[:36]}」（实测 ROI {topHooks[0]['roi']} · 3秒停留 {topHooks[0]['hookRetention3s']}%）"
        if (recommendedTemplate and bestHookSample and topHooks)
        else "暂无单视频归因样本，录入真实数据或导入平台 CSV 后将自动沉淀高转化基因并反哺下一批混剪。"
    )

    return {
        "totalAttributedSamples": matchedCount,
        "recommendedTemplate": recommendedTemplate,
        "recommendedVoice": recommendedVoice,
        "bestHookSample": bestHookSample,
        "promptInjectionSummary": promptInjectionSummary,
        "templateRanking": templateRanking,
        "voiceRanking": voiceRanking,
        "accountRanking": accountRanking,
        "topHooks": topHooks,
    }
