"""选品打分引擎与爆款违禁词合规替换单元测试"""

from app.models.schemas import ScoringWeights
from app.services.productPool import calculateProductScore
from app.services.viralLab import sanitizeComplianceText


def testCalculateProductScoreFavorsHighCommissionLowReturn() -> None:
    """高佣金、高评分、低退货商品得分应显著高于低质量商品"""
    highScore = calculateProductScore(
        commissionRate=40.0,
        shopRating=4.95,
        returnRate=2.5,
        supplyScore=95.0,
        hasViralMaterial=True,
        weights=ScoringWeights(),
    )
    lowScore = calculateProductScore(
        commissionRate=10.0,
        shopRating=4.2,
        returnRate=16.0,
        supplyScore=60.0,
        hasViralMaterial=False,
        weights=ScoringWeights(),
    )
    assert highScore > lowScore + 30.0
    assert 0.0 <= highScore <= 99.5


def testSanitizeComplianceReplacesForbiddenWords() -> None:
    """广告法违禁词应被自动替换为安全表达并记录替换轨迹"""
    raw = "全网最低价，绝对第一好用的神奇杯子，100%好评！"
    cleaned, fixes = sanitizeComplianceText(raw)
    assert "全网最低" not in cleaned
    assert "绝对" not in cleaned
    assert "第一" not in cleaned
    assert "100%" not in cleaned
    assert len(fixes) == 4
