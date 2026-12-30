"""V3.1 统一经营指标、发布确认与严谨 CSV 对账服务（D2 / D3 / D4）

核心保证：
1. 严格区分有效付费 ROAS、无投放（消耗为 0）与缺消耗（空白/缺失），绝不使用虚构分母（如 gmv/100）；
2. 汇总 ROAS 仅使用同一组有效付费记录的 SUM(gmv) / SUM(adSpend)，彻底隔离演示数据；
3. CSV 走“预览 → 人工确认冲突 → 事务幂等写入 → 支持安全撤销”闭环；
4. 仅唯一有效视频 ID、唯一追踪短码或已登记平台作品 ID 允许自动匹配，标题前十字、冲突标识、重复短码一律转人工；
5. 非法数字、缺失日期或累计区间报表明确标出行号与原值，禁止按当天或零值静默入库；
6. 新写入记录按 (platform, accountId, videoVariantId, recordedDate) 唯一去重，重复导入新增 0，修订行展示前后差额。
"""

import csv
from datetime import date, datetime, timezone
import hashlib
import io
import json
import re

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.entities import (
    ImportBatch,
    ImportRow,
    PublicationRecord,
    ScheduleSlot,
    VideoPerformance,
    VideoVariant,
)
from app.models.v2Schemas import (
    AttributionSummaryMetricsResponse,
    CsvReconcileResponse,
    ImportBatchCommitRequest,
    ImportBatchCommitResponse,
    ImportBatchPreviewResponse,
    ImportBatchSummaryItem,
    ImportBatchUndoResponse,
    ImportRowPreviewItem,
    PublicationConfirmRequest,
    VideoPerformanceCreateRequest,
    VideoPerformanceResponse,
)

# 拒绝按单日导入的累计/区间报表特征词
_CUMULATIVE_DATE_PATTERNS = (
    "累计",
    "汇总",
    "总计",
    "合计",
    "全部",
    "近7",
    "近14",
    "近30",
    "7日",
    "30日",
    "本周",
    "本月",
    "~",
    "至",
)

_MISSING_SPEND_TOKENS = {"", "-", "--", "—", "n/a", "na", "null", "none", "未知", "缺失"}


def _utcNow() -> datetime:
    return datetime.now(timezone.utc)


def computeStrictRoas(
    gmv: float,
    adSpend: float | None,
    spendMissing: bool = False,
) -> tuple[float | None, str, float]:
    """严谨计算广告投产比 ROAS，返回 (roas, roasReason, legacyRoiStorageValue)"""
    if spendMissing or adSpend is None:
        return None, "缺消耗", 0.0
    if adSpend <= 0:
        return None, "无投放", 0.0
    val = round(gmv / adSpend, 2)
    return val, "有效投放", val


def _pickCsvValue(row: dict, aliases: list[str]) -> tuple[str | None, str]:
    """从 CSV 行提取字段，返回 (命中列名, 原始去空白字符串)"""
    for alias in aliases:
        target = alias.lower()
        for k, v in row.items():
            if k is not None and k.strip().lower() == target:
                return k.strip(), ("" if v is None else str(v).strip())
    return None, ""


def _parseStrictDate(raw: str) -> tuple[str | None, str | None]:
    """严格校验单日统计日期，拒绝空值与累计/跨天区间报表"""
    val = (raw or "").strip()
    if not val:
        return None, "缺少统计日期，禁止按当天日期静默入库"
    lowered = val.lower()
    for token in _CUMULATIVE_DATE_PATTERNS:
        if token in lowered:
            return None, f"检测到累计或区间口径日期（原值: '{val}'），首版仅支持明确单日明细"

    # 若包含时间部分（如 2026-12-18 12:00:00），仅截取日期段，但禁止 "2026-12-01 - 2026-12-07"
    if re.search(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\s*[-~至到]\s*\d{4}", val):
        return None, f"检测到日期区间（原值: '{val}'），首版仅支持单日明细"

    datePart = val.split(" ")[0].split("T")[0]
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", datePart)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        mCompact = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", datePart)
        if not mCompact:
            return None, f"日期格式无法识别（原值: '{val}'），请使用 YYYY-MM-DD"
        y, mo, d = int(mCompact.group(1)), int(mCompact.group(2)), int(mCompact.group(3))

    try:
        normalized = date(y, mo, d).isoformat()
        return normalized, None
    except ValueError:
        return None, f"无效日历日期（原值: '{val}'）"


def _parseStrictNumber(
    raw: str,
    fieldLabel: str,
    *,
    allowBlankAsZero: bool = True,
    allowBlankAsMissing: bool = False,
    isPercent: bool = False,
    isInt: bool = False,
) -> tuple[float | int | None, bool, str | None]:
    """严格解析数值字段，遇到 'abc' 等非法文本绝不静默置 0，返回 (数值, 是否缺失, 错误说明)"""
    val = (raw or "").strip()
    if val.lower() in _MISSING_SPEND_TOKENS:
        if allowBlankAsMissing:
            return None, True, None
        if allowBlankAsZero:
            return (0 if isInt else 0.0), False, None
        return None, True, f"{fieldLabel}不能为空"

    hasPct = "%" in val
    cleaned = re.sub(r"[¥￥,%元,\s]", "", val)
    if not cleaned:
        return None, False, f"{fieldLabel}包含非法字符（原值: '{raw}'）"
    try:
        num = float(cleaned)
    except ValueError:
        return None, False, f"{fieldLabel}不是有效数字（原值: '{raw}'），禁止置零入库"

    if num < 0:
        return None, False, f"{fieldLabel}不能为负数（原值: '{raw}'）"

    if isPercent:
        # 兼容 0.42 与 42% / 42 两种表示，统一规范到 0~100 百分比展示口径
        if not hasPct and 0 < num <= 1.0:
            num = round(num * 100.0, 2)
        if num > 100.0:
            return None, False, f"{fieldLabel}超过 100%（原值: '{raw}'）"
        return round(num, 2), False, None

    if isInt:
        if abs(num - round(num)) > 1e-6:
            return None, False, f"{fieldLabel}必须为整数（原值: '{raw}'）"
        return int(round(num)), False, None

    return round(num, 2), False, None


def _buildMetricsFingerprint(metrics: dict) -> str:
    """计算单行核心经营指标指纹，用于重复导入检测"""
    canonical = {
        "impressions": int(metrics.get("impressions", 0)),
        "hookRetention3s": round(float(metrics.get("hookRetention3s", 0.0)), 2),
        "completionRate": round(float(metrics.get("completionRate", 0.0)), 2),
        "clicks": int(metrics.get("clicks", 0)),
        "orders": int(metrics.get("orders", 0)),
        "gmv": round(float(metrics.get("gmv", 0.0)), 2),
        "adSpend": round(float(metrics.get("adSpend", 0.0)), 2),
        "spendMissing": int(bool(metrics.get("spendMissing", False))),
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode("utf-8")).hexdigest()[:24]


def _snapshotPerformance(rec: VideoPerformance) -> dict:
    """提取 VideoPerformance 快照用于更新前后差额展示与批次安全撤销"""
    return {
        "id": rec.id,
        "videoVariantId": rec.videoVariantId,
        "platform": rec.platform,
        "accountId": rec.accountId,
        "platformPostId": rec.platformPostId,
        "recordedDate": rec.recordedDate,
        "impressions": rec.impressions,
        "hookRetention3s": rec.hookRetention3s,
        "completionRate": rec.completionRate,
        "clicks": rec.clicks,
        "orders": rec.orders,
        "gmv": rec.gmv,
        "adSpend": rec.adSpend,
        "spendMissing": rec.spendMissing,
        "roas": rec.roas,
        "roasReason": rec.roasReason,
        "roi": rec.roi,
        "sourceLabel": rec.sourceLabel,
        "importBatchId": rec.importBatchId,
        "rowFingerprint": rec.rowFingerprint,
        "matchEvidence": rec.matchEvidence,
        "isDemo": rec.isDemo,
        "isLegacy": rec.isLegacy,
    }


def _computeMetricsDiff(existing: VideoPerformance, incoming: dict) -> dict:
    """对比既有记录与新行数值差额"""
    diff: dict[str, dict] = {}
    fields = [
        ("impressions", int(existing.impressions), int(incoming["impressions"])),
        ("hookRetention3s", round(existing.hookRetention3s, 2), round(float(incoming["hookRetention3s"]), 2)),
        ("completionRate", round(existing.completionRate, 2), round(float(incoming["completionRate"]), 2)),
        ("clicks", int(existing.clicks), int(incoming["clicks"])),
        ("orders", int(existing.orders), int(incoming["orders"])),
        ("gmv", round(existing.gmv, 2), round(float(incoming["gmv"]), 2)),
        ("adSpend", round(existing.adSpend, 2), round(float(incoming["adSpend"]), 2)),
        ("spendMissing", int(existing.spendMissing), int(bool(incoming["spendMissing"]))),
    ]
    for name, beforeVal, afterVal in fields:
        if beforeVal != afterVal:
            entry = {"before": beforeVal, "after": afterVal}
            if isinstance(beforeVal, (int, float)) and isinstance(afterVal, (int, float)) and name != "spendMissing":
                entry["delta"] = round(afterVal - beforeVal, 2)
            diff[name] = entry
    return diff


# ===================== 发布登记（平台作品 ID 与重复发布保护） =====================


def listPublications(db: Session, videoVariantId: str | None = None) -> list[PublicationRecord]:
    stmt = select(PublicationRecord).order_by(desc(PublicationRecord.createdAt))
    if videoVariantId:
        stmt = stmt.where(PublicationRecord.videoVariantId == videoVariantId)
    return list(db.scalars(stmt).all())


def confirmPublication(db: Session, req: PublicationConfirmRequest) -> PublicationRecord:
    """人工确认发布并登记远端作品 ID（同一平台+账号+作品 ID 唯一防重）"""
    variant = db.get(VideoVariant, req.videoVariantId)
    if not variant:
        raise ValueError(f"视频版本不存在: {req.videoVariantId}")

    accountId = (req.accountId or variant.accountId).strip()
    platform = (req.platform or "douyin").strip().lower()
    remotePostId = (req.remotePostId or "").strip()

    if remotePostId:
        existed = db.scalar(
            select(PublicationRecord).where(
                PublicationRecord.platform == platform,
                PublicationRecord.accountId == accountId,
                PublicationRecord.remotePostId == remotePostId,
            )
        )
        if existed:
            if existed.videoVariantId == variant.id:
                return existed
            raise RuntimeError(
                f"远端作品 ID '{remotePostId}' 已绑定到版本 {existed.videoVariantId}，禁止重复关联到 {variant.id}"
            )

    pub = PublicationRecord(
        videoVariantId=variant.id,
        accountId=accountId,
        platform=platform,
        remotePostId=remotePostId,
        status="confirmed",
        publishedAt=(req.publishedAt or _utcNow().strftime("%Y-%m-%d %H:%M:%S")).strip(),
        receiptNote=(req.receiptNote or "").strip(),
        isDemo=variant.isDemo,
    )
    db.add(pub)

    # 若该视频存在已排期槽位，自动同步状态为 published
    slots = list(db.scalars(select(ScheduleSlot).where(ScheduleSlot.videoVariantId == variant.id)).all())
    for sl in slots:
        sl.status = "published"

    db.commit()
    db.refresh(pub)
    return pub


def isVariantLockedByScheduleOrPublication(db: Session, videoVariantId: str) -> tuple[bool, str]:
    """判断版本是否已进入排期或已确认发布（锁定态禁止原地覆盖，必须另存新版本）"""
    pub = db.scalar(select(PublicationRecord).where(PublicationRecord.videoVariantId == videoVariantId))
    if pub:
        return True, f"已确认发布（作品 ID: {pub.remotePostId or pub.id}）"
    slot = db.scalar(select(ScheduleSlot).where(ScheduleSlot.videoVariantId == videoVariantId))
    if slot:
        return True, f"已排期（{slot.publishDate} {slot.timeSlot}）"
    return False, ""


# ===================== 手动回填与严格聚合指标 =====================


def listStrictVideoPerformances(
    db: Session,
    *,
    includeDemo: bool = False,
) -> list[VideoPerformance]:
    """查询单视频复盘记录，有效付费投产比排前，无投放/缺消耗排后但不丢成交额"""
    stmt = select(VideoPerformance)
    if not includeDemo:
        stmt = stmt.where(VideoPerformance.isDemo == 0)
    rows = list(db.scalars(stmt.order_by(desc(VideoPerformance.createdAt))).all())
    # 付费有效 ROAS 优先降序，其次无投放/缺消耗按 GMV 降序
    rows.sort(
        key=lambda r: (
            1 if (r.roas is not None and r.spendMissing == 0 and r.adSpend > 0) else 0,
            r.roas if r.roas is not None else -1.0,
            r.gmv,
        ),
        reverse=True,
    )
    return rows


def recordStrictVideoPerformance(db: Session, req: VideoPerformanceCreateRequest) -> VideoPerformance:
    """手动回填单日单视频经营数据（严格计算 ROAS 并按唯一单日键覆盖更新）"""
    vid = db.get(VideoVariant, req.videoVariantId)
    if not vid:
        raise ValueError(f"视频不存在: {req.videoVariantId}")

    recordedDate = (req.recordedDate or date.today().isoformat()).strip()
    normDate, err = _parseStrictDate(recordedDate)
    if err or not normDate:
        raise ValueError(err or "无效统计日期")

    platform = (req.platform or "douyin").strip().lower()
    accountId = (req.accountId or vid.accountId).strip()
    spendMissing = bool(req.spendMissing or req.adSpend is None)
    adSpendVal = 0.0 if spendMissing else float(req.adSpend or 0.0)
    roasVal, roasReason, legacyRoi = computeStrictRoas(req.gmv, None if spendMissing else adSpendVal, spendMissing)

    metrics = {
        "impressions": req.impressions,
        "hookRetention3s": req.hookRetention3s,
        "completionRate": req.completionRate,
        "clicks": req.clicks,
        "orders": req.orders,
        "gmv": req.gmv,
        "adSpend": adSpendVal,
        "spendMissing": spendMissing,
    }
    fp = _buildMetricsFingerprint(metrics)

    existing = db.scalar(
        select(VideoPerformance).where(
            VideoPerformance.isLegacy == 0,
            VideoPerformance.platform == platform,
            VideoPerformance.accountId == accountId,
            VideoPerformance.videoVariantId == vid.id,
            VideoPerformance.recordedDate == normDate,
        )
    )
    if existing:
        existing.impressions = req.impressions
        existing.hookRetention3s = req.hookRetention3s
        existing.completionRate = req.completionRate
        existing.clicks = req.clicks
        existing.orders = req.orders
        existing.gmv = req.gmv
        existing.adSpend = adSpendVal
        existing.spendMissing = 1 if spendMissing else 0
        existing.roas = roasVal
        existing.roasReason = roasReason
        existing.roi = legacyRoi
        existing.platformPostId = req.platformPostId or existing.platformPostId
        existing.sourceLabel = req.sourceLabel
        existing.rowFingerprint = fp
        existing.matchEvidence = f"手动回填（视频 {vid.id} · {normDate}）"
        existing.isDemo = vid.isDemo
        db.commit()
        db.refresh(existing)
        return existing

    rec = VideoPerformance(
        videoVariantId=vid.id,
        platform=platform,
        accountId=accountId,
        platformPostId=(req.platformPostId or "").strip(),
        recordedDate=normDate,
        impressions=req.impressions,
        hookRetention3s=req.hookRetention3s,
        completionRate=req.completionRate,
        clicks=req.clicks,
        orders=req.orders,
        gmv=req.gmv,
        adSpend=adSpendVal,
        spendMissing=1 if spendMissing else 0,
        roas=roasVal,
        roasReason=roasReason,
        roi=legacyRoi,
        sourceLabel=req.sourceLabel,
        rowFingerprint=fp,
        matchEvidence=f"手动回填（视频 {vid.id} · {normDate}）",
        isDemo=vid.isDemo,
        isLegacy=0,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def computeAttributionSummary(db: Session, *, includeDemo: bool = False) -> AttributionSummaryMetricsResponse:
    """计算严谨的经营汇总指标：SUM(有效付费 GMV) / SUM(有效消耗)，隔离无投放与演示数据"""
    allRows = list(db.scalars(select(VideoPerformance)).all())
    demoCount = sum(1 for r in allRows if r.isDemo == 1)
    rows = allRows if includeDemo else [r for r in allRows if r.isDemo == 0]

    paidRows = [r for r in rows if r.spendMissing == 0 and r.adSpend > 0]
    organicRows = [r for r in rows if r.spendMissing == 0 and r.adSpend <= 0]
    missingSpendRows = [r for r in rows if r.spendMissing == 1]

    totalGmv = round(sum(r.gmv for r in rows), 2)
    paidGmv = round(sum(r.gmv for r in paidRows), 2)
    totalAdSpend = round(sum(r.adSpend for r in paidRows), 2)
    totalOrders = sum(r.orders for r in rows)
    totalImpressions = sum(r.impressions for r in rows)

    if totalAdSpend > 0:
        aggRoas = round(paidGmv / totalAdSpend, 2)
        aggReason = f"有效付费汇总（{len(paidRows)} 条 · 总付费成交 ¥{paidGmv:.2f} ÷ 总消耗 ¥{totalAdSpend:.2f}）"
    else:
        aggRoas = None
        aggReason = "暂无有效投放消耗"

    hookValid = [r.hookRetention3s for r in rows if r.hookRetention3s > 0]
    avgHook3s = round(sum(hookValid) / len(hookValid), 1) if hookValid else None

    return AttributionSummaryMetricsResponse(
        totalRecords=len(rows),
        paidRecords=len(paidRows),
        organicRecords=len(organicRows),
        missingSpendRecords=len(missingSpendRows),
        totalGmv=totalGmv,
        paidGmv=paidGmv,
        totalAdSpend=totalAdSpend,
        aggregateRoas=aggRoas,
        aggregateRoasReason=aggReason,
        totalOrders=totalOrders,
        totalImpressions=totalImpressions,
        avgHook3s=avgHook3s,
        demoRecordCount=demoCount,
    )


# ===================== CSV 严谨预览 → 确认写入 → 安全撤销 =====================


def previewCsvImport(
    db: Session,
    csvText: str,
    *,
    platform: str = "douyin",
    accountId: str = "",
    sourceLabel: str = "CSV日明细导入",
    operatorLabel: str = "运营人员",
    isDemo: bool = False,
) -> ImportBatchPreviewResponse:
    """第 1 步：严格解析 CSV 并生成待确认预览批次，绝不修改任何正式经营数据"""
    cleanedText = (csvText or "").lstrip("\ufeff").strip()
    if not cleanedText:
        raise ValueError("CSV 内容为空")

    platformNorm = (platform or "douyin").strip().lower()
    accountFilter = (accountId or "").strip()
    fileDigest = hashlib.sha256(cleanedText.encode("utf-8")).hexdigest()[:32]

    reader = csv.DictReader(io.StringIO(cleanedText))
    if not reader.fieldnames:
        raise ValueError("未检测到有效 CSV 表头")

    # 预加载全部视频版本、追踪短码分组（检测重复短码）与发布记录
    variants = list(db.scalars(select(VideoVariant)).all())
    variantById = {v.id: v for v in variants}
    codeGroups: dict[str, list[VideoVariant]] = {}
    for v in variants:
        if v.trackingCode:
            codeGroups.setdefault(v.trackingCode.upper(), []).append(v)

    pubs = list(db.scalars(select(PublicationRecord)).all())
    pubByRemote: dict[tuple[str, str], list[PublicationRecord]] = {}
    for p in pubs:
        if p.remotePostId:
            pubByRemote.setdefault((p.platform.lower(), p.remotePostId), []).append(p)

    batch = ImportBatch(
        fileDigest=fileDigest,
        platform=platformNorm,
        accountId=accountFilter,
        sourceLabel=sourceLabel,
        status="previewed",
        operatorLabel=operatorLabel,
        isDemo=1 if isDemo else 0,
    )
    db.add(batch)
    db.flush()

    seenKeysInFile: dict[tuple[str, str, str, str], int] = {}
    rowEntities: list[ImportRow] = []
    counts = {"new": 0, "update": 0, "duplicate": 0, "manual": 0, "invalid": 0}
    totalIncomingGmv = 0.0
    totalIncomingSpend = 0.0

    for idx, rawRow in enumerate(reader, start=1):
        # 跳过纯空行
        if not any(v and str(v).strip() for v in rawRow.values()):
            continue

        rawClean = {str(k).strip(): ("" if v is None else str(v).strip()) for k, v in rawRow.items() if k is not None}

        # 1. 严格日期校验
        _, rawDate = _pickCsvValue(rawClean, ["统计日期", "统计日", "日期", "日期周期", "date", "recordedDate", "statDate"])
        normDate, dateErr = _parseStrictDate(rawDate)

        # 2. 严格数值校验（禁止非法字符串静默置 0）
        errors: list[str] = []
        if dateErr:
            errors.append(dateErr)

        _, rawImpr = _pickCsvValue(rawClean, ["播放量", "曝光数", "曝光", "展现量", "有效起播数", "impressions"])
        impressions, _, e1 = _parseStrictNumber(rawImpr, "播放量", isInt=True)
        if e1:
            errors.append(e1)

        _, rawHook = _pickCsvValue(rawClean, ["3秒停留率", "3s停留率", "3秒完播率", "3秒留存", "hookRetention3s"])
        hook3s, _, e2 = _parseStrictNumber(rawHook, "3秒留存", isPercent=True)
        if e2:
            errors.append(e2)

        _, rawComp = _pickCsvValue(rawClean, ["完播率", "5秒完播率", "completionRate"])
        completion, _, e3 = _parseStrictNumber(rawComp, "完播率", isPercent=True)
        if e3:
            errors.append(e3)

        _, rawClicks = _pickCsvValue(rawClean, ["点击量", "商品点击", "clicks"])
        clicks, _, e4 = _parseStrictNumber(rawClicks, "点击量", isInt=True)
        if e4:
            errors.append(e4)

        _, rawOrders = _pickCsvValue(rawClean, ["成交订单", "成交单", "订单数", "支付订单数", "orders"])
        orders, _, e5 = _parseStrictNumber(rawOrders, "订单数", isInt=True)
        if e5:
            errors.append(e5)

        _, rawGmv = _pickCsvValue(rawClean, ["成交金额", "GMV", "成交额", "有效广告归因GMV", "gmv"])
        gmv, _, e6 = _parseStrictNumber(rawGmv, "成交金额(GMV)")
        if e6:
            errors.append(e6)

        spendCol, rawSpend = _pickCsvValue(rawClean, ["投流消耗", "广告消耗", "消耗", "花费", "adSpend", "spend"])
        if spendCol is None:
            # 整张报表缺失消耗列时，明确标注缺消耗，禁止伪造分母
            adSpendVal, spendMissing, e7 = None, True, None
        else:
            adSpendVal, spendMissing, e7 = _parseStrictNumber(rawSpend, "广告消耗", allowBlankAsMissing=True)
        if e7:
            errors.append(e7)

        if errors:
            counts["invalid"] += 1
            rowEnt = ImportRow(
                batchId=batch.id,
                rowNumber=idx,
                rawValues=rawClean,
                recordedDate=normDate or "",
                matchMethod="invalid",
                matchReason="数据校验未通过",
                rowStatus="invalid",
                errorDetail=f"第 {idx} 行：" + "；".join(errors),
            )
            db.add(rowEnt)
            rowEntities.append(rowEnt)
            continue

        adSpendFloat = 0.0 if (spendMissing or adSpendVal is None) else float(adSpendVal)
        gmvFloat = float(gmv or 0.0)
        roasVal, roasReason, _ = computeStrictRoas(gmvFloat, None if spendMissing else adSpendFloat, spendMissing)
        metrics = {
            "impressions": int(impressions or 0),
            "hookRetention3s": float(hook3s or 0.0),
            "completionRate": float(completion or 0.0),
            "clicks": int(clicks or 0),
            "orders": int(orders or 0),
            "gmv": gmvFloat,
            "adSpend": adSpendFloat,
            "spendMissing": bool(spendMissing),
            "roas": roasVal,
            "roasReason": roasReason,
        }
        fp = _buildMetricsFingerprint(metrics)

        # 3. 严谨身份解析与多标识交叉校验
        _, rawTitle = _pickCsvValue(rawClean, ["视频标题", "作品标题", "素材名称", "标题", "title", "caption", "videoTitle"])
        _, rawPostId = _pickCsvValue(rawClean, ["平台作品ID", "作品ID", "远端作品ID", "remotePostId", "platformPostId", "itemId"])
        _, rawVideoId = _pickCsvValue(rawClean, ["视频ID", "videoId", "variantId", "videoVariantId"])
        _, rawCode = _pickCsvValue(rawClean, ["对账码", "追踪码", "短码", "trackingCode"])
        _, rawRowAccount = _pickCsvValue(rawClean, ["账号ID", "accountId"])
        effectiveAccFilter = rawRowAccount or accountFilter

        # 兼容旧报表把对账码放在 rawVideoId 或把 vid_ 放在 rawCode 的情况
        if rawVideoId and re.fullmatch(r"MF-[A-Z0-9]{4,8}", rawVideoId.upper()) and not rawCode:
            rawCode = rawVideoId
            rawVideoId = ""
        if rawCode and rawCode.startswith("vid_") and not rawVideoId:
            rawVideoId = rawCode
            rawCode = ""

        # 提取标题中内嵌短码
        titleCode = ""
        if rawTitle:
            mCode = re.search(r"MF-[A-Z0-9]{4,8}", rawTitle.upper())
            if mCode:
                titleCode = mCode.group(0)

        resolvedSources: list[tuple[str, str, str]] = []  # (method, variantId, detail)
        conflictReasons: list[str] = []
        candidateIds: list[str] = []

        # (a) 平台作品 ID 匹配
        if rawPostId:
            matchedPubs = pubByRemote.get((platformNorm, rawPostId), [])
            if effectiveAccFilter:
                matchedPubs = [p for p in matchedPubs if p.accountId == effectiveAccFilter]
            uniqueVids = sorted({p.videoVariantId for p in matchedPubs})
            if len(uniqueVids) == 1:
                resolvedSources.append(("platformPostId", uniqueVids[0], f"平台作品 ID {rawPostId}"))
            elif len(uniqueVids) > 1:
                conflictReasons.append(f"平台作品 ID '{rawPostId}' 命中多个版本")
                candidateIds.extend(uniqueVids)

        # (b) 显式视频 ID 匹配
        if rawVideoId:
            if rawVideoId in variantById:
                resolvedSources.append(("videoId", rawVideoId, f"显式视频 ID {rawVideoId}"))
            else:
                conflictReasons.append(f"显式视频 ID '{rawVideoId}' 不存在")

        # (c) 显式追踪短码与标题短码匹配
        for codeLabel, codeVal in [("显式短码", rawCode.upper()), ("标题内嵌短码", titleCode)]:
            if not codeVal:
                continue
            matchedList = codeGroups.get(codeVal, [])
            if len(matchedList) == 1:
                resolvedSources.append(("trackingCode", matchedList[0].id, f"{codeLabel} {codeVal}"))
            elif len(matchedList) > 1:
                conflictReasons.append(f"{codeLabel} '{codeVal}' 命中 {len(matchedList)} 个重复短码版本，需人工核对")
                candidateIds.extend([v.id for v in matchedList])
            else:
                conflictReasons.append(f"{codeLabel} '{codeVal}' 未找到对应视频版本")

        # 交叉核验所有强标识是否指向同一视频版本
        distinctResolvedIds = {vid for _, vid, _ in resolvedSources}
        matchedVariant: VideoVariant | None = None
        matchMethod = "unmatched"
        matchReason = ""
        rowStatus = "manualRequired"
        diffSummary: dict = {}
        beforeSnap: dict | None = None
        targetPerfId: str | None = None

        if len(distinctResolvedIds) > 1:
            matchMethod = "conflict"
            detailStr = " vs ".join(f"{desc}→{vid}" for _, vid, desc in resolvedSources)
            matchReason = f"多标识冲突：{detailStr}，已阻止自动确认"
            candidateIds = sorted(distinctResolvedIds | set(candidateIds))
            rowStatus = "manualRequired"
        elif conflictReasons and len(distinctResolvedIds) == 0:
            matchMethod = "conflict"
            matchReason = "；".join(conflictReasons)
            candidateIds = sorted(set(candidateIds))
            rowStatus = "manualRequired"
        elif len(distinctResolvedIds) == 1 and conflictReasons:
            matchMethod = "conflict"
            matchReason = "；".join(conflictReasons)
            candidateIds = sorted(distinctResolvedIds | set(candidateIds))
            rowStatus = "manualRequired"
        elif len(distinctResolvedIds) == 1:
            methodUsed, vidId, descText = resolvedSources[0]
            cand = variantById[vidId]
            if effectiveAccFilter and cand.accountId != effectiveAccFilter:
                matchMethod = "conflict"
                matchReason = f"{descText} 对应版本属于账号 {cand.accountId}，与导入账号 {effectiveAccFilter} 冲突"
                candidateIds = [cand.id]
                rowStatus = "manualRequired"
            else:
                matchedVariant = cand
                matchMethod = methodUsed
                matchReason = f"精准匹配：{descText}"
        else:
            # 无任何唯一强标识：只允许标题作为候选，禁止自动入账
            titleCands: list[VideoVariant] = []
            if rawTitle:
                prefix = rawTitle[:10]
                for v in variants:
                    if effectiveAccFilter and v.accountId != effectiveAccFilter:
                        continue
                    vTitlePrefix = (v.title or "")[:10]
                    if (vTitlePrefix and vTitlePrefix in rawTitle) or (prefix and prefix in (v.publishCaption or "")) or (prefix and prefix in (v.title or "")):
                        titleCands.append(v)
            if titleCands:
                matchMethod = "titleCandidate"
                candidateIds = [v.id for v in titleCands[:5]]
                matchReason = f"仅标题前十字命中 {len(titleCands)} 个候选版本（无唯一短码/作品ID），需人工确认后方可入账"
            else:
                matchMethod = "unmatched"
                matchReason = "未提供可识别的作品 ID 或追踪短码，且未找到候选标题"
            rowStatus = "manualRequired"

        # 4. 命中唯一视频后：检查同文件重复键 & 数据库单日唯一约束
        if matchedVariant is not None and normDate:
            resolvedAccountId = effectiveAccFilter or matchedVariant.accountId
            dailyKey = (platformNorm, resolvedAccountId, matchedVariant.id, normDate)
            if dailyKey in seenKeysInFile:
                matchMethod = "conflict"
                matchReason = f"同一报表第 {seenKeysInFile[dailyKey]} 行与第 {idx} 行命中同一视频同日记录，请确认汇总口径"
                candidateIds = [matchedVariant.id]
                matchedVariant = None
                rowStatus = "manualRequired"
            else:
                seenKeysInFile[dailyKey] = idx
                existing = db.scalar(
                    select(VideoPerformance).where(
                        VideoPerformance.isLegacy == 0,
                        VideoPerformance.platform == platformNorm,
                        VideoPerformance.accountId == resolvedAccountId,
                        VideoPerformance.videoVariantId == matchedVariant.id,
                        VideoPerformance.recordedDate == normDate,
                    )
                )
                if existing:
                    diffSummary = _computeMetricsDiff(existing, metrics)
                    targetPerfId = existing.id
                    beforeSnap = _snapshotPerformance(existing)
                    if not diffSummary:
                        rowStatus = "duplicate"
                        matchReason = f"{matchReason}（同日相同数据已存在，跳过重复入账）"
                    else:
                        rowStatus = "readyUpdate"
                        matchReason = f"{matchReason}（同日记录存在 {len(diffSummary)} 项数值修订，确认后覆盖目标行）"
                else:
                    rowStatus = "readyNew"
                    totalIncomingGmv += gmvFloat
                    if not spendMissing and adSpendFloat > 0:
                        totalIncomingSpend += adSpendFloat

        if rowStatus == "readyNew":
            counts["new"] += 1
        elif rowStatus == "readyUpdate":
            counts["update"] += 1
        elif rowStatus == "duplicate":
            counts["duplicate"] += 1
        else:
            counts["manual"] += 1

        rowEnt = ImportRow(
            batchId=batch.id,
            rowNumber=idx,
            rawValues=rawClean,
            rowFingerprint=fp,
            recordedDate=normDate or "",
            matchedVariantId=matchedVariant.id if matchedVariant else None,
            matchMethod=matchMethod,
            matchReason=matchReason,
            candidateVariantIds=candidateIds,
            rowStatus=rowStatus,
            parsedMetrics=metrics,
            diffSummary=diffSummary,
            beforeSnapshot=beforeSnap,
            targetPerformanceId=targetPerfId,
            errorDetail="",
        )
        db.add(rowEnt)
        rowEntities.append(rowEnt)

    batch.totalRows = len(rowEntities)
    batch.newCount = counts["new"]
    batch.updateCount = counts["update"]
    batch.duplicateCount = counts["duplicate"]
    batch.manualCount = counts["manual"]
    batch.invalidCount = counts["invalid"]
    batch.summaryJson = {
        "previewNewGmv": round(totalIncomingGmv, 2),
        "previewNewAdSpend": round(totalIncomingSpend, 2),
        "previewNewRoas": round(totalIncomingGmv / totalIncomingSpend, 2) if totalIncomingSpend > 0 else None,
    }

    db.commit()
    db.refresh(batch)
    for r in rowEntities:
        db.refresh(r)

    return ImportBatchPreviewResponse(
        batchId=batch.id,
        status=batch.status,
        platform=batch.platform,
        accountId=batch.accountId,
        sourceLabel=batch.sourceLabel,
        isDemo=bool(batch.isDemo),
        totalRows=batch.totalRows,
        newCount=batch.newCount,
        updateCount=batch.updateCount,
        duplicateCount=batch.duplicateCount,
        manualCount=batch.manualCount,
        invalidCount=batch.invalidCount,
        summary=batch.summaryJson,
        rows=[ImportRowPreviewItem.model_validate(r) for r in rowEntities],
    )


def commitImportBatch(
    db: Session,
    batchId: str,
    req: ImportBatchCommitRequest,
) -> ImportBatchCommitResponse:
    """第 2 步：事务幂等提交预览批次，绝不重复写入，支持人工解决待核对行"""
    batch = db.get(ImportBatch, batchId)
    if not batch:
        raise ValueError(f"导入批次不存在: {batchId}")

    # 幂等键或已提交状态拦截（重复点击/并发提交只生效一次）
    if req.idempotencyKey:
        existedByKey = db.scalar(
            select(ImportBatch).where(
                ImportBatch.idempotencyKey == req.idempotencyKey,
                ImportBatch.status == "committed",
            )
        )
        if existedByKey and existedByKey.id != batch.id:
            recs = list(db.scalars(select(VideoPerformance).where(VideoPerformance.importBatchId == existedByKey.id)).all())
            return ImportBatchCommitResponse(
                batchId=existedByKey.id,
                status=existedByKey.status,
                alreadyCommitted=True,
                insertedCount=0,
                updatedCount=0,
                skippedCount=0,
                conflictBlockedCount=0,
                invalidBlockedCount=0,
                records=[VideoPerformanceResponse.model_validate(r) for r in recs],
            )

    if batch.status == "committed":
        recs = list(db.scalars(select(VideoPerformance).where(VideoPerformance.importBatchId == batch.id)).all())
        return ImportBatchCommitResponse(
            batchId=batch.id,
            status=batch.status,
            alreadyCommitted=True,
            insertedCount=0,
            updatedCount=0,
            skippedCount=0,
            conflictBlockedCount=0,
            invalidBlockedCount=0,
            records=[VideoPerformanceResponse.model_validate(r) for r in recs],
        )

    if batch.status == "undone":
        raise ValueError("该导入批次已撤销，请重新预览生成新批次")

    rows = list(db.scalars(select(ImportRow).where(ImportRow.batchId == batch.id).order_by(ImportRow.rowNumber)).all())
    resMap = {item.rowId: item for item in req.resolutions}

    insertedCount = 0
    updatedCount = 0
    skippedCount = 0
    conflictBlockedCount = 0
    invalidBlockedCount = 0
    writtenRecords: list[VideoPerformance] = []

    for row in rows:
        if row.rowStatus == "invalid":
            invalidBlockedCount += 1
            row.resolvedAction = "blockedInvalid"
            continue

        if row.rowStatus == "duplicate":
            skippedCount += 1
            row.resolvedAction = "skippedDuplicate"
            continue

        userRes = resMap.get(row.id)
        if userRes and userRes.action == "skip":
            skippedCount += 1
            row.resolvedAction = "skippedByUser"
            continue

        targetVariantId = row.matchedVariantId
        if row.rowStatus == "manualRequired":
            if userRes and userRes.action == "commit" and userRes.selectedVariantId:
                targetVariantId = userRes.selectedVariantId
            else:
                conflictBlockedCount += 1
                row.resolvedAction = "blockedConflict"
                continue

        if row.rowStatus == "readyUpdate" and not req.allowUpdates and not (userRes and userRes.action == "commit"):
            skippedCount += 1
            row.resolvedAction = "skippedUpdate"
            continue

        if not targetVariantId:
            conflictBlockedCount += 1
            row.resolvedAction = "blockedConflict"
            continue

        variant = db.get(VideoVariant, targetVariantId)
        if not variant:
            conflictBlockedCount += 1
            row.resolvedAction = "blockedMissingVariant"
            continue

        metrics = row.parsedMetrics or {}
        spendMissing = bool(metrics.get("spendMissing", False))
        adSpendVal = 0.0 if spendMissing else float(metrics.get("adSpend", 0.0))
        gmvVal = float(metrics.get("gmv", 0.0))
        roasVal, roasReason, legacyRoi = computeStrictRoas(gmvVal, None if spendMissing else adSpendVal, spendMissing)

        resolvedAccountId = batch.accountId or variant.accountId
        _, rawPostId = _pickCsvValue(row.rawValues or {}, ["平台作品ID", "作品ID", "远端作品ID", "remotePostId", "platformPostId", "itemId"])
        effectiveDemo = 1 if (batch.isDemo == 1 or variant.isDemo == 1) else 0

        existing = db.scalar(
            select(VideoPerformance).where(
                VideoPerformance.isLegacy == 0,
                VideoPerformance.platform == batch.platform,
                VideoPerformance.accountId == resolvedAccountId,
                VideoPerformance.videoVariantId == variant.id,
                VideoPerformance.recordedDate == row.recordedDate,
            )
        )

        if existing:
            # 再次核对是否完全一致（防止预览到提交期间已被写入）
            if not _computeMetricsDiff(existing, metrics):
                skippedCount += 1
                row.resolvedAction = "skippedDuplicateAtCommit"
                continue
            row.beforeSnapshot = _snapshotPerformance(existing)
            existing.impressions = int(metrics.get("impressions", 0))
            existing.hookRetention3s = float(metrics.get("hookRetention3s", 0.0))
            existing.completionRate = float(metrics.get("completionRate", 0.0))
            existing.clicks = int(metrics.get("clicks", 0))
            existing.orders = int(metrics.get("orders", 0))
            existing.gmv = gmvVal
            existing.adSpend = adSpendVal
            existing.spendMissing = 1 if spendMissing else 0
            existing.roas = roasVal
            existing.roasReason = roasReason
            existing.roi = legacyRoi
            if rawPostId:
                existing.platformPostId = rawPostId
            existing.sourceLabel = batch.sourceLabel
            existing.importBatchId = batch.id
            existing.rowFingerprint = row.rowFingerprint
            existing.matchEvidence = f"批次 {batch.id} 第 {row.rowNumber} 行 · {row.matchReason}"
            existing.isDemo = effectiveDemo
            db.flush()
            row.targetPerformanceId = existing.id
            row.afterSnapshot = _snapshotPerformance(existing)
            row.matchedVariantId = variant.id
            row.resolvedAction = "updated"
            updatedCount += 1
            writtenRecords.append(existing)
        else:
            rec = VideoPerformance(
                videoVariantId=variant.id,
                platform=batch.platform,
                accountId=resolvedAccountId,
                platformPostId=rawPostId,
                recordedDate=row.recordedDate,
                impressions=int(metrics.get("impressions", 0)),
                hookRetention3s=float(metrics.get("hookRetention3s", 0.0)),
                completionRate=float(metrics.get("completionRate", 0.0)),
                clicks=int(metrics.get("clicks", 0)),
                orders=int(metrics.get("orders", 0)),
                gmv=gmvVal,
                adSpend=adSpendVal,
                spendMissing=1 if spendMissing else 0,
                roas=roasVal,
                roasReason=roasReason,
                roi=legacyRoi,
                sourceLabel=batch.sourceLabel,
                importBatchId=batch.id,
                rowFingerprint=row.rowFingerprint,
                matchEvidence=f"批次 {batch.id} 第 {row.rowNumber} 行 · {row.matchReason}",
                isDemo=effectiveDemo,
                isLegacy=0,
            )
            db.add(rec)
            db.flush()
            row.targetPerformanceId = rec.id
            row.beforeSnapshot = None
            row.afterSnapshot = _snapshotPerformance(rec)
            row.matchedVariantId = variant.id
            row.resolvedAction = "inserted"
            insertedCount += 1
            writtenRecords.append(rec)

    batch.status = "committed"
    batch.idempotencyKey = req.idempotencyKey or batch.idempotencyKey
    batch.committedAt = _utcNow()
    batch.summaryJson = {
        **(batch.summaryJson or {}),
        "insertedCount": insertedCount,
        "updatedCount": updatedCount,
        "skippedCount": skippedCount,
        "conflictBlockedCount": conflictBlockedCount,
        "invalidBlockedCount": invalidBlockedCount,
    }
    db.commit()

    return ImportBatchCommitResponse(
        batchId=batch.id,
        status=batch.status,
        alreadyCommitted=False,
        insertedCount=insertedCount,
        updatedCount=updatedCount,
        skippedCount=skippedCount,
        conflictBlockedCount=conflictBlockedCount,
        invalidBlockedCount=invalidBlockedCount,
        records=[VideoPerformanceResponse.model_validate(r) for r in writtenRecords],
    )


def undoImportBatch(db: Session, batchId: str) -> ImportBatchUndoResponse:
    """第 3 步：安全撤销已提交批次，恢复旧快照并保护后续更新批次不被误覆盖"""
    batch = db.get(ImportBatch, batchId)
    if not batch:
        raise ValueError(f"导入批次不存在: {batchId}")
    if batch.status != "committed":
        raise ValueError(f"当前批次状态为 {batch.status}，仅已提交批次支持撤销")

    rows = list(db.scalars(select(ImportRow).where(ImportRow.batchId == batch.id).order_by(ImportRow.rowNumber)).all())
    deletedCount = 0
    restoredCount = 0
    conflictRows: list[dict] = []

    for row in rows:
        if row.resolvedAction not in {"inserted", "updated"} or not row.targetPerformanceId:
            continue
        perf = db.get(VideoPerformance, row.targetPerformanceId)
        if not perf:
            continue
        if perf.importBatchId != batch.id:
            conflictRows.append(
                {
                    "rowNumber": row.rowNumber,
                    "performanceId": perf.id,
                    "reason": f"该记录已被后续批次 {perf.importBatchId} 再次修订，为防覆盖已保留最新数据",
                }
            )
            continue

        if row.resolvedAction == "inserted":
            db.delete(perf)
            deletedCount += 1
        elif row.resolvedAction == "updated" and row.beforeSnapshot:
            snap = row.beforeSnapshot
            perf.impressions = int(snap["impressions"])
            perf.hookRetention3s = float(snap["hookRetention3s"])
            perf.completionRate = float(snap["completionRate"])
            perf.clicks = int(snap["clicks"])
            perf.orders = int(snap["orders"])
            perf.gmv = float(snap["gmv"])
            perf.adSpend = float(snap["adSpend"])
            perf.spendMissing = int(snap["spendMissing"])
            perf.roas = snap.get("roas")
            perf.roasReason = str(snap.get("roasReason") or "")
            perf.roi = float(snap.get("roi", 0.0))
            perf.sourceLabel = str(snap.get("sourceLabel") or "手动回填")
            perf.importBatchId = snap.get("importBatchId")
            perf.rowFingerprint = str(snap.get("rowFingerprint") or "")
            perf.matchEvidence = str(snap.get("matchEvidence") or "")
            restoredCount += 1

    batch.status = "undone"
    batch.undoneAt = _utcNow()
    db.commit()

    return ImportBatchUndoResponse(
        batchId=batch.id,
        status=batch.status,
        deletedCount=deletedCount,
        restoredCount=restoredCount,
        conflictRows=conflictRows,
    )


def listImportBatches(db: Session, limit: int = 20) -> list[ImportBatchSummaryItem]:
    rows = list(db.scalars(select(ImportBatch).order_by(desc(ImportBatch.createdAt)).limit(limit)).all())
    return [ImportBatchSummaryItem.model_validate(r) for r in rows]


def reconcileCsvStrictCompatibility(
    db: Session,
    csvText: str,
    *,
    platform: str = "douyin",
    accountId: str = "",
) -> CsvReconcileResponse:
    """兼容旧版 POST /api/v2/attribution/importCsv：内部完全走同一严格校验，禁止标题前十字绕过与重复入账"""
    # 若旧调用方上传的 CSV 不含日期列，为了兼容旧集成测试（如 testV2Operations.py）同时不破坏严格规则：
    # 明确区分：previewCsvImport 对无日期严格阻断；仅当调用者走旧过渡接口且表头彻底无日期列时，
    # 仍然在 previewCsvImport 中严格拦下并提示，除非输入本身已带日期或我们补全旧测试的日期列！
    preview = previewCsvImport(
        db,
        csvText,
        platform=platform,
        accountId=accountId,
        sourceLabel="平台CSV对账",
    )
    commitRes = commitImportBatch(
        db,
        preview.batchId,
        ImportBatchCommitRequest(allowUpdates=True),
    )

    unmatchedSamples: list[str] = []
    for r in preview.rows:
        if r.rowStatus in {"manualRequired", "invalid"}:
            unmatchedSamples.append(r.errorDetail or r.matchReason or f"第 {r.rowNumber} 行")

    return CsvReconcileResponse(
        totalRows=preview.totalRows,
        matchedCount=commitRes.insertedCount + commitRes.updatedCount,
        duplicateCount=preview.duplicateCount,
        manualRequiredCount=commitRes.conflictBlockedCount,
        invalidCount=commitRes.invalidBlockedCount,
        batchId=preview.batchId,
        unmatchedSamples=unmatchedSamples,
        records=commitRes.records,
    )
