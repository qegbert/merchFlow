"""投流策略规则引擎与多臂老虎机（MAB）回测沙箱 API 路由"""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import PerformanceRecord, StrategyRule
from app.models.schemas import (
    PerformanceRecordCreateRequest,
    PerformanceRecordResponse,
    StrategyRuleCreateRequest,
    StrategyRuleResponse,
    StrategySimulateRequest,
    StrategySimulateResponse,
    WinningGeneProfileResponse,
)
from app.services.strategyEngine import (
    computeWinningGeneProfile,
    createPerformanceRecord,
    createStrategyRule,
    deleteStrategyRule,
    importPerformanceCsv,
    listPerformanceRecords,
    listStrategyRules,
    runStrategyBacktest,
    toggleStrategyRule,
)

router = APIRouter(prefix="/strategy", tags=["投流与策略闭环"])


@router.get("/rules", response_model=list[StrategyRuleResponse])
def getStrategyRules(db: Session = Depends(getDb)) -> list[StrategyRule]:
    """查询全部 IF-THEN 自动化投流策略规则"""
    return listStrategyRules(db)


@router.post("/rules", response_model=StrategyRuleResponse)
def addStrategyRule(req: StrategyRuleCreateRequest, db: Session = Depends(getDb)) -> StrategyRule:
    """新建投流策略规则"""
    return createStrategyRule(db, req)


@router.post("/rules/{ruleId}/toggle", response_model=StrategyRuleResponse)
def switchStrategyRule(ruleId: str, db: Session = Depends(getDb)) -> StrategyRule:
    """启用或停用指定策略规则"""
    rule = toggleStrategyRule(db, ruleId)
    if not rule:
        raise HTTPException(status_code=404, detail="策略规则不存在")
    return rule


@router.delete("/rules/{ruleId}")
def removeStrategyRule(ruleId: str, db: Session = Depends(getDb)) -> dict:
    """删除指定策略规则"""
    if not deleteStrategyRule(db, ruleId):
        raise HTTPException(status_code=404, detail="策略规则不存在")
    return {"deleted": True, "ruleId": ruleId}


@router.post("/simulate", response_model=StrategySimulateResponse)
def simulateStrategy(
    req: StrategySimulateRequest,
    db: Session = Depends(getDb),
) -> StrategySimulateResponse:
    """运行多周期离线策略回测沙箱（对比均分预算 vs 规则引擎 + 汤普森采样）"""
    return runStrategyBacktest(db, req)


@router.get("/metrics", response_model=list[PerformanceRecordResponse])
def getPerformanceMetrics(db: Session = Depends(getDb)) -> list[PerformanceRecord]:
    """查询已回流的实盘/CSV 投放效果数据"""
    return listPerformanceRecords(db)


@router.post("/metrics", response_model=PerformanceRecordResponse)
def addPerformanceMetric(
    req: PerformanceRecordCreateRequest,
    db: Session = Depends(getDb),
) -> PerformanceRecord:
    """手工录入单条投放效果回流数据"""
    return createPerformanceRecord(db, req)


@router.post("/metrics/importCsv", response_model=list[PerformanceRecordResponse])
async def uploadPerformanceCsv(
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> list[PerformanceRecord]:
    """批量导入投放效果 CSV（自动计算 ROI 并更新高转化内容基因权重）"""
    rawBytes = await file.read()
    try:
        csvText = rawBytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        csvText = rawBytes.decode("gbk", errors="ignore")
    created = importPerformanceCsv(db, csvText)
    if not created:
        raise HTTPException(status_code=400, detail="CSV 中未解析到有效记录，请确认包含 productTitle 或 商品名称 列")
    return created


@router.get("/geneProfile", response_model=WinningGeneProfileResponse)
def getWinningGeneProfile(db: Session = Depends(getDb)) -> WinningGeneProfileResponse:
    """获取基于回流数据聚合出的高转化内容基因画像（自动反哺脚本裂变）"""
    return computeWinningGeneProfile(db)
