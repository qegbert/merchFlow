"""选品池与多因子打分服务

提供 CSV 批量导入、可配置权重的多维评分引擎，以及开箱即用的演示商品数据初始化。
"""

import csv
import io
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.entities import Product
from app.models.schemas import ProductCreateRequest, ScoringWeights


# 默认多因子打分权重
DEFAULT_WEIGHTS = ScoringWeights()

# 开箱即用的 5 款演示爆品数据，方便零门槛体验全流程
SEED_PRODUCTS: list[dict] = [
    {
        "title": "迷你无线便携榨汁杯 350ml 食品级六叶刀",
        "category": "厨房小电",
        "price": 39.9,
        "commissionRate": 35.0,
        "shopRating": 4.92,
        "returnRate": 3.8,
        "supplyScore": 92.0,
        "hasViralMaterial": 1,
        "sellingPoints": ["40秒现榨鲜果汁", "无线磁吸充电随身带", "一键自动冲洗免拆洗"],
    },
    {
        "title": "食品级硅胶保鲜盖 6件套可微波耐高温",
        "category": "居家百货",
        "price": 19.9,
        "commissionRate": 42.0,
        "shopRating": 4.88,
        "returnRate": 2.9,
        "supplyScore": 95.0,
        "hasViralMaterial": 1,
        "sellingPoints": ["强力密封倒置不漏汤", "适配大小碗盘可反复用", "替代一次性保鲜膜更省钱"],
    },
    {
        "title": "免打孔 360度旋转调味料收纳盘",
        "category": "厨房收纳",
        "price": 29.9,
        "commissionRate": 30.0,
        "shopRating": 4.85,
        "returnRate": 5.2,
        "supplyScore": 88.0,
        "hasViralMaterial": 1,
        "sellingPoints": ["台面空间瞬间多一倍", "顺滑静音滚珠一转即拿", "加高护栏防瓶罐倾倒"],
    },
    {
        "title": "冰丝防晒面罩女 UPF50+ 护眼角透气款",
        "category": "服饰配饰",
        "price": 24.9,
        "commissionRate": 38.0,
        "shopRating": 4.90,
        "returnRate": 6.4,
        "supplyScore": 86.0,
        "hasViralMaterial": 1,
        "sellingPoints": ["隐形透气鼻孔不闷妆", "全方位包裹眼角显脸小", "水洗多次防晒力不衰减"],
    },
    {
        "title": "磁吸式充电感应橱柜灯 40cm 三色调光",
        "category": "家居照明",
        "price": 34.9,
        "commissionRate": 28.0,
        "shopRating": 4.83,
        "returnRate": 4.9,
        "supplyScore": 90.0,
        "hasViralMaterial": 0,
        "sellingPoints": ["人来即亮免布线一秒磁吸", "三档色温无极调光护眼", "单次充电超长续航30天"],
    },
]


def calculateProductScore(
    commissionRate: float,
    shopRating: float,
    returnRate: float,
    supplyScore: float,
    hasViralMaterial: bool,
    weights: ScoringWeights = DEFAULT_WEIGHTS,
) -> float:
    """根据佣金率、店铺评分、退货表现与供给稳定性计算综合选品推荐分（0-100）"""
    totalWeight = (
        weights.commissionWeight
        + weights.ratingWeight
        + weights.returnPenaltyWeight
        + weights.supplyWeight
    )
    if totalWeight <= 0:
        totalWeight = 1.0

    # 佣金率按 50% 封顶归一化到 0-100
    commissionNorm = min(max(commissionRate, 0.0), 50.0) / 50.0 * 100.0
    # 店铺评分 4.0 ~ 5.0 区间映射到 0-100
    ratingNorm = min(max((shopRating - 4.0) / 1.0, 0.0), 1.0) * 100.0
    # 退货率越低得分越高（0% -> 100分，20%及以上 -> 0分）
    returnSafetyNorm = max(0.0, 100.0 - min(returnRate, 20.0) * 5.0)
    supplyNorm = min(max(supplyScore, 0.0), 100.0)

    weighted = (
        commissionNorm * weights.commissionWeight
        + ratingNorm * weights.ratingWeight
        + returnSafetyNorm * weights.returnPenaltyWeight
        + supplyNorm * weights.supplyWeight
    ) / totalWeight

    # 若市场已有验证过的素人爆款素材，给予确定性加权 +3 分（封顶 99.5）
    bonus = 3.0 if hasViralMaterial else 0.0
    return round(min(weighted + bonus, 99.5), 1)


def seedInitialProducts(db: Session) -> None:
    """首次启动且商品池为空时写入默认演示商品"""
    existing = db.execute(select(Product.id).limit(1)).first()
    if existing:
        return

    for item in SEED_PRODUCTS:
        score = calculateProductScore(
            commissionRate=item["commissionRate"],
            shopRating=item["shopRating"],
            returnRate=item["returnRate"],
            supplyScore=item["supplyScore"],
            hasViralMaterial=bool(item["hasViralMaterial"]),
        )
        db.add(Product(aiScore=score, **item))
    db.commit()


def listProducts(
    db: Session,
    category: str | None = None,
    minCommission: float | None = None,
    maxReturnRate: float | None = None,
    onlyWithViral: bool = False,
) -> list[Product]:
    """按多维条件筛选并按综合推荐分倒序返回商品池"""
    stmt = select(Product)
    if category and category != "全类目":
        stmt = stmt.where(Product.category == category)
    if minCommission is not None:
        stmt = stmt.where(Product.commissionRate >= minCommission)
    if maxReturnRate is not None:
        stmt = stmt.where(Product.returnRate <= maxReturnRate)
    if onlyWithViral:
        stmt = stmt.where(Product.hasViralMaterial == 1)
    stmt = stmt.order_by(desc(Product.aiScore), desc(Product.createdAt))
    return list(db.scalars(stmt).all())


def createProduct(db: Session, req: ProductCreateRequest) -> Product:
    """新增单个商品并自动计算综合评分"""
    score = calculateProductScore(
        commissionRate=req.commissionRate,
        shopRating=req.shopRating,
        returnRate=req.returnRate,
        supplyScore=req.supplyScore,
        hasViralMaterial=req.hasViralMaterial,
    )
    sellingPoints = req.sellingPoints or [
        f"高性价比仅需 ¥{req.price:.1f}",
        f"{req.category}高频刚需好物",
        "开箱即用提升日常效率",
    ]
    product = Product(
        title=req.title,
        category=req.category,
        price=req.price,
        commissionRate=req.commissionRate,
        shopRating=req.shopRating,
        returnRate=req.returnRate,
        supplyScore=req.supplyScore,
        hasViralMaterial=1 if req.hasViralMaterial else 0,
        aiScore=score,
        sellingPoints=sellingPoints,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


def recalculateAllScores(db: Session, weights: ScoringWeights) -> list[Product]:
    """根据用户调整的权重重新计算全部商品推荐分"""
    products = list(db.scalars(select(Product)).all())
    for item in products:
        item.aiScore = calculateProductScore(
            commissionRate=item.commissionRate,
            shopRating=item.shopRating,
            returnRate=item.returnRate,
            supplyScore=item.supplyScore,
            hasViralMaterial=bool(item.hasViralMaterial),
            weights=weights,
        )
    db.commit()
    return listProducts(db)


def importProductsFromCsv(db: Session, csvText: str) -> list[Product]:
    """解析标准 CSV 文本并批量导入商品池

    支持中文表头（商品名称/类目/售价/佣金率/店铺评分/退货率/供给分/卖点）及英文表头。
    """
    reader = csv.DictReader(io.StringIO(csvText.strip()))
    created: list[Product] = []

    for row in reader:
        title = (row.get("title") or row.get("商品名称") or "").strip()
        if not title:
            continue
        category = (row.get("category") or row.get("类目") or "居家百货").strip()
        price = float(row.get("price") or row.get("售价") or 29.9)
        commissionRate = float(row.get("commissionRate") or row.get("佣金率") or 25.0)
        shopRating = float(row.get("shopRating") or row.get("店铺评分") or 4.85)
        returnRate = float(row.get("returnRate") or row.get("退货率") or 5.0)
        supplyScore = float(row.get("supplyScore") or row.get("供给分") or 85.0)
        rawViral = str(row.get("hasViralMaterial") or row.get("有爆款素材") or "1").strip().lower()
        hasViral = rawViral in {"1", "true", "yes", "是", "有"}
        rawPoints = (row.get("sellingPoints") or row.get("卖点") or "").strip()
        points = [p.strip() for p in rawPoints.replace("；", "|").replace(";", "|").split("|") if p.strip()]

        req = ProductCreateRequest(
            title=title,
            category=category,
            price=price,
            commissionRate=commissionRate,
            shopRating=shopRating,
            returnRate=returnRate,
            supplyScore=supplyScore,
            hasViralMaterial=hasViral,
            sellingPoints=points,
        )
        created.append(createProduct(db, req))

    return created
