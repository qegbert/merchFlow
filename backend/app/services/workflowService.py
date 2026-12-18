"""可复用全自动工作流模板引擎

将「多因子选品筛选 → 高转化基因注入脚本裂变 → 纯 FFmpeg 并发出片 → 自动定时分发」封装为可保存、可一键复用的标准化工作流。
"""

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.entities import Product, RenderTask, WorkflowTemplate
from app.models.schemas import (
    ScriptGenerateRequest,
    WorkflowRunResponse,
    WorkflowTemplateCreateRequest,
)
from app.services.schedulerService import scheduleOrCreateDistribution
from app.services.strategyEngine import computeWinningGeneProfile
from app.services.taskRunner import renderTaskRunner
from app.services.viralLab import generateScriptVariants


DEFAULT_WORKFLOW_TEMPLATES: list[dict] = [
    {
        "name": "高佣居家爆款全自动流水线",
        "description": "自动筛出综合分 ≥ 85 的头部潜力品，注入历史高 ROI 基因裂变 2 条脚本，渲染后自动归档发布素材包。",
        "minAiScore": 85.0,
        "topProductLimit": 1,
        "scriptCountPerProduct": 2,
        "styles": ["痛点反转", "实测对比"],
        "templateId": "commerceHighlightV1",
        "voiceProvider": "auto",
        "autoDistributeAdapter": "localBundleAdapter",
        "scheduleDelayMinutes": 0,
        "useWinningGene": 1,
    },
    {
        "name": "硬核对比测评定时分发流",
        "description": "自动选取潜力商品生成对比测评模板视频，渲染完成后延迟 5 分钟进入定时发布队列。",
        "minAiScore": 78.0,
        "topProductLimit": 1,
        "scriptCountPerProduct": 1,
        "styles": ["实测对比"],
        "templateId": "comparisonSplitV1",
        "voiceProvider": "auto",
        "autoDistributeAdapter": "localBundleAdapter",
        "scheduleDelayMinutes": 5,
        "useWinningGene": 1,
    },
]


def seedInitialWorkflowTemplates(db: Session) -> None:
    """首次启动写入 2 套开箱即用的标准化全自动工作流模板"""
    exists = db.execute(select(WorkflowTemplate.id).limit(1)).first()
    if exists:
        return
    for item in DEFAULT_WORKFLOW_TEMPLATES:
        db.add(WorkflowTemplate(**item))
    db.commit()


def listWorkflowTemplates(db: Session) -> list[WorkflowTemplate]:
    """查询全部已保存工作流模板"""
    return list(
        db.scalars(select(WorkflowTemplate).order_by(desc(WorkflowTemplate.createdAt))).all()
    )


def createWorkflowTemplate(db: Session, req: WorkflowTemplateCreateRequest) -> WorkflowTemplate:
    """新建工作流模板"""
    tpl = WorkflowTemplate(
        name=req.name,
        description=req.description,
        minAiScore=req.minAiScore,
        topProductLimit=req.topProductLimit,
        scriptCountPerProduct=req.scriptCountPerProduct,
        styles=req.styles,
        templateId=req.templateId,
        voiceProvider=req.voiceProvider,
        autoDistributeAdapter=req.autoDistributeAdapter,
        scheduleDelayMinutes=req.scheduleDelayMinutes,
        useWinningGene=1 if req.useWinningGene else 0,
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return tpl


def deleteWorkflowTemplate(db: Session, workflowId: str) -> bool:
    """删除工作流模板"""
    tpl = db.get(WorkflowTemplate, workflowId)
    if not tpl:
        return False
    db.delete(tpl)
    db.commit()
    return True


async def runWorkflowTemplate(db: Session, workflowId: str) -> WorkflowRunResponse:
    """一键触发整条全自动工作流：选品 → 基因加持裂变 → 并发渲染 → 预排定时分发"""
    tpl = db.get(WorkflowTemplate, workflowId)
    if not tpl:
        raise ValueError(f"工作流模板不存在: {workflowId}")

    # 1. 按最低推荐分挑选头部潜力商品
    matchedProducts = list(
        db.scalars(
            select(Product)
            .where(Product.aiScore >= tpl.minAiScore)
            .order_by(desc(Product.aiScore))
            .limit(tpl.topProductLimit)
        ).all()
    )
    if not matchedProducts:
        # 兜底选取最高分商品，确保工作流不空跑
        matchedProducts = list(
            db.scalars(select(Product).order_by(desc(Product.aiScore)).limit(tpl.topProductLimit)).all()
        )
    if not matchedProducts:
        raise ValueError("商品池为空，请先导入或新增商品")

    geneProfile = computeWinningGeneProfile(db) if tpl.useWinningGene == 1 else None
    allScriptCount = 0
    renderTaskIds: list[str] = []
    scheduledDistCount = 0

    for prod in matchedProducts:
        scripts = await generateScriptVariants(
            db,
            ScriptGenerateRequest(
                productId=prod.id,
                count=tpl.scriptCountPerProduct,
                styles=tpl.styles or ["痛点反转", "实测对比"],
                templateId=tpl.templateId,  # type: ignore[arg-type]
                enableComplianceFilter=True,
                useWinningGene=bool(tpl.useWinningGene),
            ),
        )
        allScriptCount += len(scripts)

        for script in scripts:
            task = RenderTask(
                productId=prod.id,
                scriptId=script.id,
                templateId=tpl.templateId,
                status="queued",
                progress=5,
                currentStep=f"工作流[{tpl.name}]已入队",
                logs=[f"[工作流] 由模板「{tpl.name}」自动触发并发渲染"],
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            renderTaskIds.append(task.id)

            renderTaskRunner.enqueue(
                taskId=task.id,
                bgmTone="upbeat",
                fastPreview=True,
                voiceProvider=tpl.voiceProvider,
                useProductAssets=True,
            )

            # 同步向后台定时调度队列写入分发任务（等待渲染完成后自动触发执行）
            if tpl.autoDistributeAdapter:
                scheduleOrCreateDistribution(
                    db=db,
                    renderTaskId=task.id,
                    adapterName=tpl.autoDistributeAdapter,
                    accountRef=f"workflow-{tpl.id}",
                    caption=f"{script.title} | 限时 ¥{prod.price:.1f}",
                    hashtags=[prod.category, script.styleTag, "MerchFlow"],
                    scheduledAt="渲染完成后自动分发",
                    delayMinutes=tpl.scheduleDelayMinutes,
                    allowPendingRender=True,
                )
                scheduledDistCount += 1

    tpl.runCount += 1
    db.commit()

    return WorkflowRunResponse(
        workflowId=tpl.id,
        workflowName=tpl.name,
        matchedProductIds=[p.id for p in matchedProducts],
        generatedScriptCount=allScriptCount,
        renderTaskIds=renderTaskIds,
        scheduledDistributionCount=scheduledDistCount,
        geneSummaryUsed=geneProfile.promptInjectionPreview if geneProfile else "未启用数据基因注入",
    )
