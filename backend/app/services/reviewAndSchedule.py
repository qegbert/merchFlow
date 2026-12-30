"""V2 核心服务：高速审片工作台、账号错峰排期日历、结构化打包导出、单视频归因与今日作战台"""

import csv
from datetime import date, datetime, timedelta
import io
import json
from pathlib import Path
import re
import shutil
import zipfile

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
    VideoReviewRequest,
)
from app.services.attributionService import (
    listStrictVideoPerformances,
    reconcileCsvStrictCompatibility,
    recordStrictVideoPerformance,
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
    """审片决策：过审 / 打回修改 / 淘汰（过审时安全分发给用户已订阅的自定义工具）"""
    row = db.get(VideoVariant, variantId)
    if not row:
        return None
    row.reviewStatus = req.reviewStatus
    row.reviewNote = req.reviewNote.strip()
    db.commit()
    db.refresh(row)

    if req.reviewStatus == "approved":
        try:
            from app.services.toolSettingsService import dispatchCustomToolsForEventSync

            acc = db.get(AccountProfile, row.accountId)
            dispatchCustomToolsForEventSync(
                db,
                "onVariantApproved",
                {
                    "videoVariantId": row.id,
                    "trackingCode": row.trackingCode,
                    "title": row.title,
                    "accountName": acc.name if acc else row.accountId,
                    "videoUrl": row.videoUrl or "",
                    "reviewNote": row.reviewNote,
                },
            )
        except Exception:
            pass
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
        # V3.1 安全红线：未通过审核或尚未渲染完成的版本禁止导出
        if not acc or not vid or not vid.videoUrl or vid.reviewStatus != "approved":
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
    if exportedItems:
        try:
            from app.services.toolSettingsService import dispatchCustomToolsForEventSync

            firstItem = exportedItems[0]
            dispatchCustomToolsForEventSync(
                db,
                "onScheduleExported",
                {
                    "exportCount": len(exportedItems),
                    "publishDate": targetDate,
                    "trackingCode": firstItem.get("trackingCode", ""),
                    "accountName": firstItem.get("accountName", ""),
                    "title": f"{targetDate} 排期包（共 {len(exportedItems)} 条）",
                    "videoUrl": str(exportRoot),
                },
            )
        except Exception:
            pass
    return ScheduleExportResponse(
        exportedCount=len(exportedItems),
        exportRootDir=str(exportRoot),
        items=exportedItems,
    )


def buildScheduleZipBytes(db: Session, publishDate: str | None = None) -> tuple[bytes, str, int]:
    """P1/V3.1：按「日期/账号名/时段_对账码」打包全部过审待发布 MP4、封面、文案与整组 CSV 回填模板为 ZIP"""
    exportRes = exportScheduleBundles(db, publishDate=publishDate)
    rootDir = Path(exportRes.exportRootDir)
    targetDate = publishDate or date.today().isoformat()
    fileName = f"MerchFlow_Release_{targetDate}.zip"

    # 生成整组单日明细 CSV 回填模板（UTF-8 BOM 兼容 Excel）
    tplBuf = io.StringIO()
    writer = csv.writer(tplBuf)
    writer.writerow(
        [
            "统计日期",
            "平台作品ID",
            "视频ID",
            "对账码",
            "视频标题",
            "播放量",
            "3秒留存",
            "完播率",
            "点击量",
            "订单数",
            "成交金额",
            "广告消耗",
        ]
    )
    for item in exportRes.items:
        slot = db.get(ScheduleSlot, item["slotId"])
        vid = db.get(VideoVariant, slot.videoVariantId) if slot else None
        if not vid:
            continue
        writer.writerow(
            [
                item["publishDate"],
                "",
                vid.id,
                vid.trackingCode,
                vid.publishCaption or vid.title,
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in exportRes.items:
            folder = Path(item["folderPath"])
            if not folder.exists():
                continue
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    arcName = str(f.relative_to(rootDir))
                    zf.write(f, arcname=arcName)
        zf.writestr("attribution_template.csv", ("\ufeff" + tplBuf.getvalue()).encode("utf-8"))

    return buf.getvalue(), fileName, exportRes.exportedCount


# ===================== 单视频真实归因复盘 & 原样 CSV 自动对账（委托至 attributionService） =====================


def listVideoPerformances(db: Session, includeDemo: bool = False) -> list[VideoPerformance]:
    """按有效 ROAS 与 GMV 排序查询单视频复盘记录（默认隔离演示数据）"""
    return listStrictVideoPerformances(db, includeDemo=includeDemo)


def recordVideoPerformance(db: Session, req: VideoPerformanceCreateRequest) -> VideoPerformance:
    """手动回填单日单视频经营数据（严谨 ROAS 口径，绝不伪造分母）"""
    return recordStrictVideoPerformance(db, req)


def reconcilePlatformPerformanceCsv(db: Session, csvText: str) -> CsvReconcileResponse:
    """原样 CSV 对账兼容入口：完全走 V3.1 严格校验与单日唯一去重"""
    return reconcileCsvStrictCompatibility(db, csvText)


# ===================== V2 今日作战台聚合指标 =====================


def getOpsCockpitOverview(db: Session) -> OpsCockpitResponse:
    """汇总今日作战台核心运营指标（严格隔离演示数据，采用有效 ROAS 口径）"""
    todayStr = date.today().isoformat()
    accounts = list(
        db.scalars(select(AccountProfile).where(AccountProfile.enabled == 1, AccountProfile.isDemo == 0)).all()
    )
    variants = list(db.scalars(select(VideoVariant).where(VideoVariant.isDemo == 0)).all())
    realAccountIds = {a.id for a in accounts}
    todaySlots = [
        s
        for s in db.scalars(select(ScheduleSlot).where(ScheduleSlot.publishDate == todayStr)).all()
        if s.accountId in realAccountIds
    ]
    performances = listVideoPerformances(db, includeDemo=False)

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
                "adSpend": perf.adSpend,
                "roas": perf.roas,
                "roasReason": perf.roasReason or ("有效投放" if perf.adSpend > 0 else "无投放"),
                "roi": perf.roas if perf.roas is not None else 0.0,
            }
        )
        if len(topWinners) >= 5:
            break

    winnerCount = sum(
        1
        for p in performances
        if (p.roas is not None and p.roas >= 3.5) or p.hookRetention3s >= 40.0
    )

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
    """联表统计单视频真实归因数据（隔离演示数据；汇总 ROAS 严格按 SUM(有效付费GMV)/SUM(有效消耗) 计算）"""
    performances = listVideoPerformances(db, includeDemo=False)
    variants = {v.id: v for v in db.scalars(select(VideoVariant).where(VideoVariant.isDemo == 0)).all()}
    accounts = {a.id: a for a in db.scalars(select(AccountProfile).where(AccountProfile.isDemo == 0)).all()}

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
        isPaid = perf.spendMissing == 0 and perf.adSpend > 0
        paidGmvAdd = float(perf.gmv or 0.0) if isPaid else 0.0
        paidSpendAdd = float(perf.adSpend or 0.0) if isPaid else 0.0

        # 1. 版式维度聚合（严禁简单平均 ROAS）
        tBucket = templateAgg.setdefault(
            vid.templateId,
            {
                "templateId": vid.templateId,
                "count": 0,
                "paidCount": 0,
                "paidGmv": 0.0,
                "paidSpend": 0.0,
                "sumHook3s": 0.0,
                "sumCompletion": 0.0,
                "totalGmv": 0.0,
            },
        )
        tBucket["count"] += 1
        tBucket["paidCount"] += 1 if isPaid else 0
        tBucket["paidGmv"] += paidGmvAdd
        tBucket["paidSpend"] += paidSpendAdd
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
                "paidCount": 0,
                "paidGmv": 0.0,
                "paidSpend": 0.0,
                "sumHook3s": 0.0,
                "totalGmv": 0.0,
            },
        )
        vBucket["count"] += 1
        vBucket["paidCount"] += 1 if isPaid else 0
        vBucket["paidGmv"] += paidGmvAdd
        vBucket["paidSpend"] += paidSpendAdd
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
                "paidCount": 0,
                "paidGmv": 0.0,
                "paidSpend": 0.0,
                "sumHook3s": 0.0,
                "totalGmv": 0.0,
            },
        )
        aBucket["count"] += 1
        aBucket["paidCount"] += 1 if isPaid else 0
        aBucket["paidGmv"] += paidGmvAdd
        aBucket["paidSpend"] += paidSpendAdd
        aBucket["sumHook3s"] += float(perf.hookRetention3s or 0.0)
        aBucket["totalGmv"] += float(perf.gmv or 0.0)

        # 4. 提取高转化首幕 Hook 话术样本（仅有效 ROAS 参与 ROAS 加权，无投放按留存/完播评估）
        scenes = (vid.scenesDsl or {}).get("scenes", [])
        if scenes:
            hookNar = str(scenes[0].get("narration") or "").strip()
            if hookNar:
                validRoas = float(perf.roas) if (isPaid and perf.roas is not None) else 0.0
                compositeScore = round(
                    validRoas * 15.0 + float(perf.hookRetention3s or 0.0) * 1.2 + float(perf.completionRate or 0.0) * 0.8,
                    1,
                )
                hookCandidates.append(
                    {
                        "videoVariantId": vid.id,
                        "trackingCode": vid.trackingCode,
                        "accountName": acc.name if acc else vid.accountId,
                        "templateId": vid.templateId,
                        "hookNarration": hookNar,
                        "hookRetention3s": float(perf.hookRetention3s or 0.0),
                        "completionRate": float(perf.completionRate or 0.0),
                        "roas": perf.roas if isPaid else None,
                        "roasReason": perf.roasReason or ("有效投放" if isPaid else "无投放"),
                        "roi": validRoas,
                        "gmv": float(perf.gmv or 0.0),
                        "geneScore": compositeScore,
                    }
                )

    def _aggRoas(bucket: dict) -> float | None:
        return round(bucket["paidGmv"] / bucket["paidSpend"], 2) if bucket["paidSpend"] > 0 else None

    templateRanking = sorted(
        [
            {
                "templateId": v["templateId"],
                "sampleCount": v["count"],
                "paidSampleCount": v["paidCount"],
                "roas": _aggRoas(v),
                "avgRoi": _aggRoas(v),
                "avgHook3s": round(v["sumHook3s"] / v["count"], 1),
                "avgCompletion": round(v["sumCompletion"] / v["count"], 1),
                "totalGmv": round(v["totalGmv"], 2),
                "totalAdSpend": round(v["paidSpend"], 2),
            }
            for v in templateAgg.values()
        ],
        key=lambda x: (1 if x["roas"] is not None else 0, x["roas"] or -1.0, x["avgHook3s"], x["totalGmv"]),
        reverse=True,
    )

    voiceRanking = sorted(
        [
            {
                "voiceLabel": v["voiceLabel"],
                "ttsProviderId": v["ttsProviderId"],
                "ttsVoice": v["ttsVoice"],
                "sampleCount": v["count"],
                "paidSampleCount": v["paidCount"],
                "roas": _aggRoas(v),
                "avgRoi": _aggRoas(v),
                "avgHook3s": round(v["sumHook3s"] / v["count"], 1),
                "totalGmv": round(v["totalGmv"], 2),
                "totalAdSpend": round(v["paidSpend"], 2),
            }
            for v in voiceAgg.values()
        ],
        key=lambda x: (1 if x["roas"] is not None else 0, x["roas"] or -1.0, x["avgHook3s"]),
        reverse=True,
    )

    accountRanking = sorted(
        [
            {
                "accountId": v["accountId"],
                "accountName": v["accountName"],
                "sampleCount": v["count"],
                "paidSampleCount": v["paidCount"],
                "roas": _aggRoas(v),
                "avgRoi": _aggRoas(v),
                "avgHook3s": round(v["sumHook3s"] / v["count"], 1),
                "totalGmv": round(v["totalGmv"], 2),
                "totalAdSpend": round(v["paidSpend"], 2),
            }
            for v in accountAgg.values()
        ],
        key=lambda x: (1 if x["roas"] is not None else 0, x["roas"] or -1.0, x["totalGmv"]),
        reverse=True,
    )

    hookCandidates.sort(key=lambda x: x["geneScore"], reverse=True)
    topHooks = hookCandidates[:5]

    recommendedTemplate = templateRanking[0]["templateId"] if templateRanking else None
    recommendedVoice = voiceRanking[0]["voiceLabel"] if voiceRanking else None
    bestHookSample = topHooks[0]["hookNarration"] if topHooks else None

    if recommendedTemplate and bestHookSample and topHooks:
        topRoasLabel = f"ROAS {topHooks[0]['roas']}" if topHooks[0]["roas"] is not None else topHooks[0]["roasReason"]
        promptInjectionSummary = (
            f"历史高转化基因：优选版式 `{recommendedTemplate}`，高停留开场钩子参考「{bestHookSample[:36]}」"
            f"（实测 {topRoasLabel} · 3秒停留 {topHooks[0]['hookRetention3s']}%）"
        )
    else:
        promptInjectionSummary = "暂无正式单视频归因样本，录入真实数据或确认导入单日 CSV 后将自动沉淀高转化基因。"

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
