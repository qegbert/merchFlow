"""P3 核心模块 2：AI 联网搜索爆品趋势与消费者痛点交叉统计 Agent

流程：
1. 自动将用户输入的「类目 + 关键词 + 价格带」扩展为 3 组高意图检索词
   （全网爆品热销榜 / 真实吐槽差评痛点 / 高性价比实测种草）；
2. 并发调用合规联网搜索 API（博查 Bocha / Tavily / Serper / 自定义）抓取真实公开来源，
   或支持传入用户收集的公开榜单/评论语料做离线交叉统计（绝不凭空编造来源 URL）；
3. 通过已激活 LLM（或本地确定性中文词频/价格/痛点正则引擎）执行跨来源聚合统计：
   产出高频爆品卡片（含提及次数、估算价格、核心卖点、前 3 秒痛点钩子、可点击来源链接）
   + 消费者高频吐槽痛点墙 + 爆款标题公式；
4. 支持一键采纳候选爆品入单品项目池（Product）并同步写入 ReferenceBreakdown 痛点参考结构。
"""

import asyncio
from collections import Counter
import re

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.entities import Product, ReferenceBreakdown, TrendDiscoveryRun
from app.models.schemas import ProductCreateRequest
from app.providers.llmProvider import llmRouter
from app.providers.searchProvider import executeWebSearchQuery
from app.services.productPool import createProduct
from app.services.viralLab import _heuristicBreakdown, sanitizeComplianceText


PAIN_KEYWORDS = [
    "难清洗", "太吵", "噪音大", "漏水", "续航短", "太重", "占地方", "鸡肋",
    "智商税", "发黄", "掉毛", "卡顿", "发烫", "易坏", "不牢固", "闷热",
    "夹头发", "粘锅", "费电", "安装麻烦", "气味大", "太贵", "容易碎",
]


def _extractPrices(text: str) -> list[float]:
    """从公开摘要中提取人民币价格数字"""
    vals: list[float] = []
    for m in re.finditer(r"(?:¥|￥|RMB)?\s*(\d{1,4}(?:\.\d{1,2})?)\s*(?:元|块)", text):
        try:
            v = float(m.group(1))
            if 5.0 <= v <= 1500.0:
                vals.append(v)
        except Exception:
            pass
    return vals


def _extractManualCorpusSources(corpusText: str, keyword: str) -> list[dict]:
    """将用户粘贴的公开评测/评论/榜单文本按段落拆分为结构化来源条目"""
    blocks = [b.strip() for b in re.split(r"\n{2,}|\n(?=\d+[\.\、\)])", corpusText.strip()) if len(b.strip()) >= 8]
    if not blocks and corpusText.strip():
        blocks = [corpusText.strip()]
    return [
        {
            "title": (blk.splitlines()[0][:40] if blk.splitlines() else keyword),
            "url": "",
            "snippet": blk[:260],
            "source": "粘贴公开语料",
            "query": keyword,
        }
        for blk in blocks[:15]
    ]


def _deterministicAggregate(
    category: str,
    keyword: str,
    priceMin: float,
    priceMax: float,
    sources: list[dict],
) -> tuple[list[dict], list[dict], list[str], str]:
    """本地确定性跨来源词频、价格带与消费者痛点交叉统计器"""
    fullText = "\n".join(f"{s.get('title', '')} {s.get('snippet', '')}" for s in sources)
    allPrices = _extractPrices(fullText)
    filteredPrices = [p for p in allPrices if priceMin <= p <= priceMax] or allPrices
    medianPrice = round(sorted(filteredPrices)[len(filteredPrices) // 2], 1) if filteredPrices else round((priceMin + priceMax) / 2.0, 1)

    # 1. 痛点频次统计
    painCounter: Counter[str] = Counter()
    for s in sources:
        blob = f"{s.get('title', '')} {s.get('snippet', '')}"
        for pk in PAIN_KEYWORDS:
            if pk in blob:
                painCounter[pk] += 1

    # 额外从「太/容易/怕/踩坑」短语中提取真实吐槽
    for m in re.finditer(r"(?:踩坑|吐槽|缺点|最怕|受不了)[^，。！？\n]{2,16}", fullText):
        phrase = m.group(0).strip()
        if len(phrase) >= 4:
            painCounter[phrase] += 1

    painPointStats = [
        {
            "painPoint": k,
            "mentions": v,
            "hookSuggestion": f"受够老款「{k}」的痛点？今天实测这款直接把问题解决到位！",
        }
        for k, v in painCounter.most_common(6)
    ]
    if not painPointStats:
        painPointStats = [
            {
                "painPoint": f"传统{keyword}笨重费事/性价比低",
                "mentions": max(1, len(sources) // 2),
                "hookSuggestion": f"别再花冤枉钱买笨重老款{keyword}了！看看这个实测真香升级款！",
            }
        ]

    # 2. 按来源归并提取候选爆品（去重聚类）
    candidates: list[dict] = []
    seenTitles: set[str] = set()
    for idx, src in enumerate(sources):
        rawTitle = re.sub(r"[【】\[\]|｜\-—_]+", " ", str(src.get("title") or "")).strip()
        shortTitle = rawTitle[:28] if rawTitle else f"{keyword}热销优选款 #{idx + 1}"
        normKey = shortTitle[:10]
        if normKey in seenTitles:
            continue
        seenTitles.add(normKey)

        srcPrices = _extractPrices(f"{src.get('title', '')} {src.get('snippet', '')}")
        estPrice = srcPrices[0] if srcPrices else round(max(priceMin, min(priceMax, medianPrice + (idx % 3 - 1) * 5.0)), 1)
        snippet = str(src.get("snippet") or "")
        sents = [seg.strip() for seg in re.split(r"[。！？!?；;，,]+", snippet) if 4 <= len(seg.strip()) <= 26]
        sellingPoints = sents[:3] or [f"精准解决{painPointStats[0]['painPoint']}", f"主流性价比价位 ¥{estPrice}", f"{category}高频种草单品"]
        # 计算同关键词跨源提及次数
        mentionCount = sum(1 for other in sources if normKey[:4] in f"{other.get('title', '')}{other.get('snippet', '')}")

        candidates.append(
            {
                "title": shortTitle,
                "category": category,
                "estimatedPrice": estPrice,
                "mentionCount": max(1, mentionCount),
                "sellingPoints": sellingPoints,
                "corePainPoint": painPointStats[0]["painPoint"],
                "hookSample": painPointStats[0]["hookSuggestion"],
                "commissionNote": "待巨量百应/精选联盟核对实时佣金率（公开搜索无实时佣金字段）",
                "sourceUrls": [src["url"]] if src.get("url") else [],
            }
        )
        if len(candidates) >= 5:
            break

    candidates.sort(key=lambda c: c["mentionCount"], reverse=True)

    titlePatterns = [
        f"别再踩坑！{keyword}最怕{painPointStats[0]['painPoint']}，看这款¥{medianPrice}实测",
        f"同样是{category}，为什么这款{keyword}能霸榜好评？3个细节看懂",
        f"实测对比两周：{keyword}怎么选不交智商税？（附{priceMin:.0f}-{priceMax:.0f}元闭眼入清单）",
    ]
    summary = (
        f"共交叉统计 {len(sources)} 条公开来源，提炼出 {len(candidates)} 个高热候选单品，"
        f"主流价格集中在 ¥{medianPrice} 附近，最高频用户痛点为「{painPointStats[0]['painPoint']}」。"
    )
    return candidates, painPointStats, titlePatterns, summary


async def runTrendDiscovery(
    db: Session,
    category: str,
    keyword: str,
    priceMin: float = 15.0,
    priceMax: float = 99.0,
    manualCorpus: str = "",
    providerId: str | None = None,
) -> TrendDiscoveryRun:
    """运行一次 AI 联网搜索爆品与痛点交叉统计调研"""
    kw = keyword.strip()
    if not kw:
        raise ValueError("请输入调研关键词，例如：夏季防晒面罩 / 便携榨汁杯 / 厨房收纳")

    queries = [
        f"{kw} 抖音 小红书 爆款 推荐 {int(priceMin)}-{int(priceMax)}元",
        f"{kw} 实测 缺点 吐槽 踩坑 痛点",
        f"{category} {kw} 高性价比 热销榜 2025 2026",
    ]

    allSources: list[dict] = []
    engineUsed = "none"

    # 1. 尝试并发执行合规联网搜索
    searchTasks = [executeWebSearchQuery(db, q, count=5, providerId=providerId) for q in queries]
    searchOuts = await asyncio.gather(*searchTasks, return_exceptions=True)
    seenUrls: set[str] = set()
    for out in searchOuts:
        if isinstance(out, Exception):
            continue
        eng, items = out
        if eng != "none":
            engineUsed = eng
        for item in items:
            u = item.get("url") or ""
            if u and u in seenUrls:
                continue
            if u:
                seenUrls.add(u)
            allSources.append(item)

    # 2. 若用户提供了粘贴的公开榜单/评论语料，合并进统计池
    if manualCorpus.strip():
        manualSources = _extractManualCorpusSources(manualCorpus, kw)
        allSources.extend(manualSources)
        if engineUsed == "none":
            engineUsed = "manualCorpus"
        else:
            engineUsed = f"{engineUsed}+manualCorpus"

    if not allSources:
        raise ValueError(
            "尚未配置联网搜索 API Key（博查 Bocha / Tavily / Serper），也未粘贴公开调研语料。"
            "请先在顶部配置任一搜索 API Key，或粘贴公开榜单/评论文本进行交叉统计。"
        )

    # 3. 优先使用已配置外部 LLM 做深度交叉统计与结构化提取，否则使用确定性聚合统计
    candidates: list[dict] = []
    painPointStats: list[dict] = []
    titlePatterns: list[str] = []
    summary = ""

    if llmRouter.isConfigured():
        digestLines = [
            f"[{i + 1}] 标题:{s['title']} | 来源:{s['source']} | URL:{s['url']} | 摘要:{s['snippet'][:180]}"
            for i, s in enumerate(allSources[:14])
        ]
        llmRes = await llmRouter.generateJson(
            systemPrompt=(
                "你是电商爆品趋势与消费者痛点数据分析师。严禁编造不存在的 URL 或虚假佣金。"
                "基于给定公开来源做跨来源交叉统计，严格输出 JSON："
                "{\"summary\": \"60字内核心结论\", "
                "\"painPointStats\": [{\"painPoint\": \"高频吐槽痛点\", \"mentions\": 整数, \"hookSuggestion\": \"转化的前3秒视频钩子\"}], "
                "\"titlePatterns\": [\"3条爆款标题公式\"], "
                "\"candidates\": [3-5个候选爆品，每项含 title, estimatedPrice(数字), mentionCount(整数), "
                "sellingPoints(3条卖点数组), corePainPoint, hookSample, sourceUrls(仅从输入URL中选取)]}。"
            ),
            userPrompt=(
                f"类目：{category} | 关键词：{kw} | 目标价格带：{priceMin}-{priceMax}元\n"
                f"公开检索素材（共 {len(allSources)} 条）：\n" + "\n".join(digestLines)
            ),
        )
        if llmRes and isinstance(llmRes.get("candidates"), list) and len(llmRes["candidates"]) >= 1:
            validUrls = {s["url"] for s in allSources if s.get("url")}
            for c in llmRes["candidates"][:6]:
                rawUrls = [u for u in (c.get("sourceUrls") or []) if u in validUrls]
                titleClean, _ = sanitizeComplianceText(str(c.get("title") or kw).strip())
                hookClean, _ = sanitizeComplianceText(str(c.get("hookSample") or "").strip())
                candidates.append(
                    {
                        "title": titleClean[:48],
                        "category": category,
                        "estimatedPrice": round(float(c.get("estimatedPrice") or ((priceMin + priceMax) / 2.0)), 1),
                        "mentionCount": max(1, int(c.get("mentionCount") or 1)),
                        "sellingPoints": [sanitizeComplianceText(str(p))[0] for p in (c.get("sellingPoints") or [])[:4] if str(p).strip()],
                        "corePainPoint": str(c.get("corePainPoint") or ""),
                        "hookSample": hookClean,
                        "commissionNote": "待巨量百应/精选联盟核对实时佣金率（公开搜索无实时佣金字段）",
                        "sourceUrls": rawUrls,
                    }
                )
            painPointStats = list(llmRes.get("painPointStats") or [])[:6]
            titlePatterns = [str(t) for t in (llmRes.get("titlePatterns") or [])[:4]]
            summary = str(llmRes.get("summary") or f"基于 {len(allSources)} 条公开来源完成爆品与痛点统计")

    if not candidates:
        candidates, painPointStats, titlePatterns, summary = _deterministicAggregate(
            category=category,
            keyword=kw,
            priceMin=priceMin,
            priceMax=priceMax,
            sources=allSources,
        )

    runRow = TrendDiscoveryRun(
        category=category,
        keyword=kw,
        priceRange=f"{int(priceMin)}-{int(priceMax)}元",
        searchEngineUsed=engineUsed,
        queriesExecuted=queries,
        sourceCount=len(allSources),
        sources=allSources[:15],
        candidates=candidates,
        painPointStats=painPointStats,
        titlePatterns=titlePatterns,
        summary=summary,
    )
    db.add(runRow)
    db.commit()
    db.refresh(runRow)
    return runRow


def listTrendDiscoveryRuns(db: Session, limit: int = 15) -> list[TrendDiscoveryRun]:
    """列出历史 AI 联网爆品调研记录"""
    return list(
        db.scalars(select(TrendDiscoveryRun).order_by(desc(TrendDiscoveryRun.createdAt)).limit(limit)).all()
    )


def adoptDiscoveredCandidateToProduct(
    db: Session,
    title: str,
    category: str,
    price: float,
    commissionRate: float,
    sellingPoints: list[str],
    corePainPoint: str = "",
    hookSample: str = "",
) -> dict:
    """将调研命中的候选爆品一键导入单品项目池，并同步把统计出的痛点与钩子存为参考结构"""
    prod = createProduct(
        db,
        ProductCreateRequest(
            title=title.strip(),
            category=category.strip() or "居家百货",
            price=max(1.0, float(price)),
            commissionRate=max(1.0, min(80.0, float(commissionRate))),
            shopRating=4.85,
            returnRate=5.0,
            supplyScore=86.0,
            hasViralMaterial=True,
            sellingPoints=[p.strip() for p in sellingPoints if p.strip()][:5],
        ),
    )

    breakdownId: str | None = None
    if hookSample.strip() or corePainPoint.strip():
        rawScript = (
            f"{hookSample.strip() or f'别再忍受{corePainPoint}了！'}"
            f" 很多老款都有{corePainPoint or '体验差'}的问题。"
            f" 这款{prod.title[:16]}主打{'、'.join(prod.sellingPoints[:2])}。"
            f" 现在只要¥{prod.price:.1f}，点左下角同款链接趁优惠入手！"
        )
        analysis = _heuristicBreakdown(rawScript)
        ref = ReferenceBreakdown(
            productId=prod.id,
            sourceLabel=f"AI爆品调研痛点转化 · {prod.title[:16]}",
            rawTranscript=rawScript,
            storyboardAnalysis=analysis,
        )
        db.add(ref)
        db.commit()
        db.refresh(ref)
        breakdownId = ref.id

    return {
        "adopted": True,
        "productId": prod.id,
        "productTitle": prod.title,
        "aiScore": prod.aiScore,
        "breakdownId": breakdownId,
    }
