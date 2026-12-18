"""投流策略规则引擎与多臂老虎机（Thompson Sampling）离线回测沙箱

核心算法与工程亮点：
1. IF-THEN 可配置自动化投流策略规则（低 ROI 自动止损、爆量计划阶梯放量、单日风控上限）
2. 汤普森采样（Beta-Bernoulli 多臂老虎机）动态预算倾斜，将有限日预算自动向高转化脚本与模板集中
3. 确定性离线回测沙箱：对比「人工固定均分预算」与「规则引擎 + MAB 智能调控」的 GMV / ROI 提升曲线，
   并自动沉淀可反哺回爆款实验室的高转化内容基因洞察。
"""

import csv
import io
import random
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.entities import PerformanceRecord, StrategyRule
from app.models.schemas import (
    CreativeAllocationItem,
    PerformanceRecordCreateRequest,
    StrategyDailyPoint,
    StrategyRuleCreateRequest,
    StrategySimulateRequest,
    StrategySimulateResponse,
    WinningGeneProfileResponse,
)


# 首次启动默认预置的 3 条经典工业级投流策略规则
DEFAULT_STRATEGY_RULES: list[dict] = [
    {
        "name": "低 ROI 自动止损规则",
        "ruleType": "stopLoss",
        "enabled": 1,
        "minSpend": 260.0,
        "roiThreshold": 2.3,
        "minOrders": 0,
        "budgetAdjustPercent": -100.0,
        "description": "当单条素材累计消耗超过 ¥260 且综合 ROI 低于 2.3 时，自动关停止损避免空耗预算。",
    },
    {
        "name": "高转化爆量计划阶梯放量",
        "ruleType": "scaleUp",
        "enabled": 1,
        "minSpend": 180.0,
        "roiThreshold": 4.2,
        "minOrders": 5,
        "budgetAdjustPercent": 35.0,
        "description": "当单条素材成交达到 5 单以上且 ROI ≥ 4.2 时，自动触发 +35% 预算放量倾斜。",
    },
    {
        "name": "单素材单日消耗风控上限",
        "ruleType": "budgetCap",
        "enabled": 1,
        "minSpend": 1200.0,
        "roiThreshold": 3.0,
        "minOrders": 1,
        "budgetAdjustPercent": -20.0,
        "description": "防止单条素材过度集中导致疲劳衰减，超限后温和回调出价权重。",
    },
]

# 回测沙箱内置的 5 组典型带货素材实验臂（不同风格与模板组合的真实转化差异分布）
SIMULATION_ARMS: list[dict] = [
    {
        "creativeId": "CR-01",
        "styleTag": "痛点反转",
        "templateId": "commerceHighlightV1",
        "baseCtr": 0.046,
        "baseCvr": 0.042,
        "aov": 42.0,
        "cpm": 36.0,
    },
    {
        "creativeId": "CR-02",
        "styleTag": "实测对比",
        "templateId": "comparisonSplitV1",
        "baseCtr": 0.041,
        "baseCvr": 0.038,
        "aov": 45.0,
        "cpm": 34.0,
    },
    {
        "creativeId": "CR-03",
        "styleTag": "场景安利",
        "templateId": "minimalReviewV1",
        "baseCtr": 0.032,
        "baseCvr": 0.025,
        "aov": 38.0,
        "cpm": 35.0,
    },
    {
        "creativeId": "CR-04",
        "styleTag": "痛点反转",
        "templateId": "minimalReviewV1",
        "baseCtr": 0.024,
        "baseCvr": 0.015,
        "aov": 36.0,
        "cpm": 39.0,
    },
    {
        "creativeId": "CR-05",
        "styleTag": "硬广口播",
        "templateId": "comparisonSplitV1",
        "baseCtr": 0.018,
        "baseCvr": 0.011,
        "aov": 34.0,
        "cpm": 42.0,
    },
]


def seedInitialStrategyRules(db: Session) -> None:
    """首次启动时写入默认投流自动化规则"""
    exists = db.execute(select(StrategyRule.id).limit(1)).first()
    if exists:
        return
    for item in DEFAULT_STRATEGY_RULES:
        db.add(StrategyRule(**item))
    db.commit()


def listStrategyRules(db: Session) -> list[StrategyRule]:
    """查询全部策略规则"""
    return list(db.scalars(select(StrategyRule).order_by(desc(StrategyRule.createdAt))).all())


def createStrategyRule(db: Session, req: StrategyRuleCreateRequest) -> StrategyRule:
    """新建策略规则"""
    rule = StrategyRule(
        name=req.name,
        ruleType=req.ruleType,
        enabled=1 if req.enabled else 0,
        minSpend=req.minSpend,
        roiThreshold=req.roiThreshold,
        minOrders=req.minOrders,
        budgetAdjustPercent=req.budgetAdjustPercent,
        description=req.description or f"{req.ruleType} 阈值 ROI {req.roiThreshold}",
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def toggleStrategyRule(db: Session, ruleId: str) -> StrategyRule | None:
    """启停指定策略规则"""
    rule = db.get(StrategyRule, ruleId)
    if not rule:
        return None
    rule.enabled = 0 if rule.enabled == 1 else 1
    db.commit()
    db.refresh(rule)
    return rule


def deleteStrategyRule(db: Session, ruleId: str) -> bool:
    """删除策略规则"""
    rule = db.get(StrategyRule, ruleId)
    if not rule:
        return False
    db.delete(rule)
    db.commit()
    return True


def _simulateArmOutcome(arm: dict, spend: float, rng: random.Random) -> tuple[int, float]:
    """给定某条素材当日消耗，按真实广告漏斗（CPM -> CTR -> CVR -> AOV）模拟当日成交单数与 GMV"""
    if spend <= 0:
        return 0, 0.0
    impressions = (spend / arm["cpm"]) * 1000.0
    noise = rng.uniform(0.86, 1.14)
    expectedOrders = impressions * arm["baseCtr"] * arm["baseCvr"] * noise
    orders = max(0, int(round(expectedOrders)))
    gmv = round(orders * arm["aov"], 2)
    return orders, gmv


def runStrategyBacktest(db: Session, req: StrategySimulateRequest) -> StrategySimulateResponse:
    """执行确定性多周期离线回测：对比人工固定均分 vs 规则引擎 + 汤普森采样（MAB）"""
    rules = [r for r in listStrategyRules(db) if r.enabled == 1]
    stopRules = [r for r in rules if r.ruleType == "stopLoss"]
    scaleRules = [r for r in rules if r.ruleType == "scaleUp"]

    rngBaseline = random.Random(req.seed)
    rngStrategy = random.Random(req.seed)

    # 初始化策略组每个实验臂的 Beta 后验分布参数（alpha=成功转化先验, beta=未转化先验）
    armStates: list[dict] = []
    for arm in SIMULATION_ARMS:
        armStates.append(
            {
                **arm,
                "alpha": 2.0,
                "beta": 2.0,
                "paused": False,
                "boostFactor": 1.0,
                "baselineSpend": 0.0,
                "strategySpend": 0.0,
                "strategyGmv": 0.0,
                "strategyOrders": 0,
            }
        )

    dailySeries: list[StrategyDailyPoint] = []
    auditLogs: list[str] = []
    totalBaseSpend = 0.0
    totalBaseGmv = 0.0
    totalStratSpend = 0.0
    totalStratGmv = 0.0

    for day in range(1, req.days + 1):
        # 1. 对照组（Baseline）：每日人工固定均分日预算
        equalBudget = req.dailyBudget / len(armStates)
        dayBaseSpend = 0.0
        dayBaseGmv = 0.0
        for st in armStates:
            _, gmv = _simulateArmOutcome(st, equalBudget, rngBaseline)
            st["baselineSpend"] += equalBudget
            dayBaseSpend += equalBudget
            dayBaseGmv += gmv

        # 2. 实验组（Strategy）：汤普森采样（MAB）+ 规则引擎动态分配日预算
        activeArms = [st for st in armStates if not st["paused"]]
        if not activeArms:
            # 保护兜底：若全部暂停则保留表现最好的一条继续跑
            bestArm = max(armStates, key=lambda x: x["strategyGmv"] / max(x["strategySpend"], 1.0))
            bestArm["paused"] = False
            activeArms = [bestArm]

        if req.enableMabAllocation:
            sampledScores = [
                max(0.05, rngStrategy.betavariate(st["alpha"], st["beta"])) * st["boostFactor"]
                for st in activeArms
            ]
        else:
            sampledScores = [st["boostFactor"] for st in activeArms]

        scoreSum = sum(sampledScores) or 1.0
        dayStratSpend = 0.0
        dayStratGmv = 0.0

        for st, weightScore in zip(activeArms, sampledScores):
            allocated = req.dailyBudget * (weightScore / scoreSum)
            orders, gmv = _simulateArmOutcome(st, allocated, rngStrategy)
            st["strategySpend"] += allocated
            st["strategyGmv"] += gmv
            st["strategyOrders"] += orders
            dayStratSpend += allocated
            dayStratGmv += gmv

            # 根据当日实际 ROI 达标情况更新 Thompson Sampling 后验分布
            dayRoi = gmv / max(allocated, 1.0)
            if dayRoi >= req.targetRoi:
                st["alpha"] += 2.2
            elif dayRoi >= req.targetRoi * 0.7:
                st["alpha"] += 0.8
                st["beta"] += 0.8
            else:
                st["beta"] += 2.4

            # 3. 触发 IF-THEN 策略规则引擎评估
            cumRoi = st["strategyGmv"] / max(st["strategySpend"], 1.0)
            for sRule in stopRules:
                if not st["paused"] and st["strategySpend"] >= sRule.minSpend and cumRoi < sRule.roiThreshold:
                    st["paused"] = True
                    auditLogs.append(
                        f"Day {day:02d} · [{sRule.name}] 触发：{st['creativeId']}({st['styleTag']}) "
                        f"累计消耗 ¥{st['strategySpend']:.0f}，ROI {cumRoi:.2f} < {sRule.roiThreshold}，已自动止损暂停"
                    )
                    break

            if not st["paused"]:
                for uRule in scaleRules:
                    if (
                        st["strategySpend"] >= uRule.minSpend
                        and st["strategyOrders"] >= uRule.minOrders
                        and cumRoi >= uRule.roiThreshold
                        and st["boostFactor"] < 2.2
                    ):
                        factor = 1.0 + max(0.05, uRule.budgetAdjustPercent / 100.0)
                        st["boostFactor"] = round(min(2.2, st["boostFactor"] * factor), 2)
                        auditLogs.append(
                            f"Day {day:02d} · [{uRule.name}] 触发：{st['creativeId']}({st['styleTag']}) "
                            f"成交 {st['strategyOrders']} 单，ROI {cumRoi:.2f}，预算权重上调至 {st['boostFactor']}x"
                        )
                        break

        totalBaseSpend += dayBaseSpend
        totalBaseGmv += dayBaseGmv
        totalStratSpend += dayStratSpend
        totalStratGmv += dayStratGmv

        dailySeries.append(
            StrategyDailyPoint(
                day=day,
                baselineSpend=round(dayBaseSpend, 1),
                baselineGmv=round(dayBaseGmv, 1),
                baselineRoi=round(dayBaseGmv / max(dayBaseSpend, 1.0), 2),
                strategySpend=round(dayStratSpend, 1),
                strategyGmv=round(dayStratGmv, 1),
                strategyRoi=round(dayStratGmv / max(dayStratSpend, 1.0), 2),
            )
        )

    baseRoi = round(totalBaseGmv / max(totalBaseSpend, 1.0), 2)
    stratRoi = round(totalStratGmv / max(totalStratSpend, 1.0), 2)
    roiLiftPct = round(((stratRoi - baseRoi) / max(baseRoi, 0.01)) * 100.0, 1)
    gmvLift = round(totalStratGmv - totalBaseGmv, 1)

    breakdown = [
        CreativeAllocationItem(
            creativeId=st["creativeId"],
            styleTag=st["styleTag"],
            templateId=st["templateId"],
            baselineSpend=round(st["baselineSpend"], 1),
            strategySpend=round(st["strategySpend"], 1),
            strategyRoi=round(st["strategyGmv"] / max(st["strategySpend"], 1.0), 2),
            orders=st["strategyOrders"],
            status="paused" if st["paused"] else ("scaled" if st["boostFactor"] > 1.0 else "active"),
        )
        for st in sorted(armStates, key=lambda item: item["strategyGmv"], reverse=True)
    ]

    topCreative = breakdown[0]
    pausedCount = sum(1 for item in breakdown if item.status == "paused")
    feedbackInsights = [
        f"高转化基因锁定：【{topCreative.styleTag}】+ 模板 {topCreative.templateId} 表现最佳（综合 ROI {topCreative.strategyRoi}，成交 {topCreative.orders} 单），建议在爆款实验室提高该组合生成占比。",
        f"自动止损拦截：策略引擎共关停 {pausedCount} 条低效素材，将预算重新倾斜至头部高 ROI 计划，周期额外增收 GMV ¥{gmvLift:,.1f}。",
        f"算法收益验证：{'开启' if req.enableMabAllocation else '关闭'} Thompson Sampling 汤普森采样后，综合 ROI 从 {baseRoi} 提升至 {stratRoi}（相对提升 {roiLiftPct:+.1f}%）。",
    ]

    return StrategySimulateResponse(
        summary={
            "days": req.days,
            "dailyBudget": req.dailyBudget,
            "baselineGmv": round(totalBaseGmv, 1),
            "strategyGmv": round(totalStratGmv, 1),
            "gmvLift": gmvLift,
            "baselineRoi": baseRoi,
            "strategyRoi": stratRoi,
            "roiLiftPercent": roiLiftPct,
            "stoppedCreatives": pausedCount,
        },
        dailySeries=dailySeries,
        creativeBreakdown=breakdown,
        auditLogs=auditLogs[:20],
        feedbackInsights=feedbackInsights,
    )


# ===================== 真实/CSV 投放效果回流 & 高转化基因聚合 =====================

SEED_PERFORMANCE_RECORDS: list[dict] = [
    {
        "productTitle": "迷你无线便携榨汁杯 350ml",
        "styleTag": "痛点反转",
        "templateId": "commerceHighlightV1",
        "hookSample": "别再花几百买占地方的笨重大机器了，巴掌大 40 秒现榨！",
        "impressions": 48200,
        "clicks": 2210,
        "orders": 112,
        "gmv": 4468.8,
        "adSpend": 720.0,
    },
    {
        "productTitle": "食品级硅胶保鲜盖 6件套",
        "styleTag": "实测对比",
        "templateId": "comparisonSplitV1",
        "hookSample": "19块9和一次性保鲜膜实测对比，倒置装汤真的一滴不漏！",
        "impressions": 36500,
        "clicks": 1580,
        "orders": 146,
        "gmv": 2905.4,
        "adSpend": 580.0,
    },
    {
        "productTitle": "免打孔旋转调味料收纳盘",
        "styleTag": "场景安利",
        "templateId": "minimalReviewV1",
        "hookSample": "厨房台面乱成一团？转一下瞬间多出一倍空间。",
        "impressions": 22400,
        "clicks": 790,
        "orders": 48,
        "gmv": 1435.2,
        "adSpend": 430.0,
    },
]


def seedInitialPerformanceRecords(db: Session) -> None:
    """首次启动时写入 3 条演示效果回流数据，便于开箱体验基因反哺闭环"""
    exists = db.execute(select(PerformanceRecord.id).limit(1)).first()
    if exists:
        return
    for item in SEED_PERFORMANCE_RECORDS:
        roi = round(item["gmv"] / max(item["adSpend"], 1.0), 2)
        db.add(PerformanceRecord(roi=roi, **item))
    db.commit()


def listPerformanceRecords(db: Session) -> list[PerformanceRecord]:
    """按 ROI 和时间倒序返回全部效果回流记录"""
    return list(
        db.scalars(
            select(PerformanceRecord).order_by(desc(PerformanceRecord.roi), desc(PerformanceRecord.createdAt))
        ).all()
    )


def createPerformanceRecord(db: Session, req: PerformanceRecordCreateRequest) -> PerformanceRecord:
    """录入单条投放效果回流记录"""
    roi = round(req.gmv / max(req.adSpend, 1.0), 2) if req.adSpend > 0 else 0.0
    rec = PerformanceRecord(
        productTitle=req.productTitle,
        styleTag=req.styleTag,
        templateId=req.templateId,
        hookSample=req.hookSample,
        impressions=req.impressions,
        clicks=req.clicks,
        orders=req.orders,
        gmv=req.gmv,
        adSpend=req.adSpend,
        roi=roi,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def importPerformanceCsv(db: Session, csvText: str) -> list[PerformanceRecord]:
    """批量导入投放效果回流 CSV（支持中英文表头）"""
    reader = csv.DictReader(io.StringIO(csvText.strip()))
    created: list[PerformanceRecord] = []
    for row in reader:
        title = (row.get("productTitle") or row.get("商品名称") or "").strip()
        style = (row.get("styleTag") or row.get("风格") or "痛点反转").strip()
        if not title:
            continue
        req = PerformanceRecordCreateRequest(
            productTitle=title,
            styleTag=style,
            templateId=(row.get("templateId") or row.get("模板") or "commerceHighlightV1").strip(),
            hookSample=(row.get("hookSample") or row.get("爆款钩子") or "").strip(),
            impressions=int(float(row.get("impressions") or row.get("曝光") or 0)),
            clicks=int(float(row.get("clicks") or row.get("点击") or 0)),
            orders=int(float(row.get("orders") or row.get("成交单") or 0)),
            gmv=float(row.get("gmv") or row.get("成交额") or 0.0),
            adSpend=float(row.get("adSpend") or row.get("消耗") or 1.0),
        )
        created.append(createPerformanceRecord(db, req))
    return created


def computeWinningGeneProfile(db: Session) -> WinningGeneProfileResponse:
    """聚合全部已回流效果数据，提炼高转化风格、最优模板与可直接注入 Prompt 的内容基因画像"""
    records = listPerformanceRecords(db)
    if not records:
        return WinningGeneProfileResponse(
            totalRecords=0,
            overallRoi=0.0,
            topStyleTag="痛点反转",
            topTemplateId="commerceHighlightV1",
            styleRanking=[],
            winningHooks=[],
            promptInjectionPreview="暂无历史回流数据，使用默认四段式爆款权重。",
        )

    totalGmv = sum(r.gmv for r in records)
    totalSpend = sum(r.adSpend for r in records)
    overallRoi = round(totalGmv / max(totalSpend, 1.0), 2)

    styleAgg: dict[str, dict] = {}
    tplAgg: dict[str, dict] = {}
    for r in records:
        sBucket = styleAgg.setdefault(r.styleTag, {"styleTag": r.styleTag, "gmv": 0.0, "spend": 0.0, "orders": 0, "count": 0})
        sBucket["gmv"] += r.gmv
        sBucket["spend"] += r.adSpend
        sBucket["orders"] += r.orders
        sBucket["count"] += 1

        tBucket = tplAgg.setdefault(r.templateId, {"templateId": r.templateId, "gmv": 0.0, "spend": 0.0})
        tBucket["gmv"] += r.gmv
        tBucket["spend"] += r.adSpend

    styleRanking = sorted(
        [
            {
                "styleTag": b["styleTag"],
                "avgRoi": round(b["gmv"] / max(b["spend"], 1.0), 2),
                "totalGmv": round(b["gmv"], 1),
                "totalOrders": b["orders"],
                "samples": b["count"],
            }
            for b in styleAgg.values()
        ],
        key=lambda x: x["avgRoi"],
        reverse=True,
    )

    topStyleTag = styleRanking[0]["styleTag"]
    topTemplateId = max(
        tplAgg.values(),
        key=lambda b: b["gmv"] / max(b["spend"], 1.0),
    )["templateId"]
    winningHooks = [r.hookSample for r in records if r.hookSample][:3]

    hookSnippet = "；".join(winningHooks[:2]) if winningHooks else "前3秒强反差提问+具体数字锚点"
    promptPreview = (
        f"历史实盘最高转化风格为【{topStyleTag}】（平均 ROI {styleRanking[0]['avgRoi']}），"
        f"最佳视觉模板 {topTemplateId}；请优先借鉴高转化钩子结构：{hookSnippet}。"
    )

    return WinningGeneProfileResponse(
        totalRecords=len(records),
        overallRoi=overallRoi,
        topStyleTag=topStyleTag,
        topTemplateId=topTemplateId,
        styleRanking=styleRanking,
        winningHooks=winningHooks,
        promptInjectionPreview=promptPreview,
    )
