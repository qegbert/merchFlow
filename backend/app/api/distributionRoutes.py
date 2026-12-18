"""分发插件定时调度、可复用全自动工作流模板与总览工作台统计 API 路由"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.adapters.channelAdapter import adapterRegistry
from app.core.database import getDb
from app.models.entities import DistributionJob, MediaAsset, Product, RenderTask, ScriptVariant, WorkflowTemplate
from app.models.schemas import (
    DashboardOverviewResponse,
    DistributionCreateRequest,
    DistributionJobResponse,
    WorkflowRunResponse,
    WorkflowTemplateCreateRequest,
    WorkflowTemplateResponse,
)
from app.services.renderEngine import detectFfmpegCapabilities
from app.services.schedulerService import executeDistributionJobById, scheduleOrCreateDistribution
from app.services.workflowService import (
    createWorkflowTemplate,
    deleteWorkflowTemplate,
    listWorkflowTemplates,
    runWorkflowTemplate,
)

router = APIRouter(tags=["分发、工作流与总览"])


@router.get("/dashboard/overview", response_model=DashboardOverviewResponse)
def getDashboardOverview(db: Session = Depends(getDb)) -> DashboardOverviewResponse:
    """获取总览工作台核心运营与工程指标"""
    totalProducts = db.scalar(select(func.count(Product.id))) or 0
    highPotentialProducts = db.scalar(select(func.count(Product.id)).where(Product.aiScore >= 85.0)) or 0
    totalScripts = db.scalar(select(func.count(ScriptVariant.id))) or 0
    completedVideos = db.scalar(select(func.count(RenderTask.id)).where(RenderTask.status == "completed")) or 0
    activeRenderTasks = (
        db.scalar(
            select(func.count(RenderTask.id)).where(RenderTask.status.in_(["queued", "compiling", "rendering"]))
        )
        or 0
    )
    scheduledDistributions = db.scalar(select(func.count(DistributionJob.id))) or 0
    totalMediaAssets = db.scalar(select(func.count(MediaAsset.id))) or 0
    avgMs = db.scalar(select(func.avg(RenderTask.durationMs)).where(RenderTask.status == "completed")) or 0.0

    recentRenders = list(
        db.scalars(select(RenderTask).order_by(desc(RenderTask.createdAt)).limit(6)).all()
    )

    return DashboardOverviewResponse(
        totalProducts=totalProducts,
        highPotentialProducts=highPotentialProducts,
        totalScripts=totalScripts,
        completedVideos=completedVideos,
        activeRenderTasks=activeRenderTasks,
        scheduledDistributions=scheduledDistributions,
        totalMediaAssets=totalMediaAssets,
        avgRenderSeconds=round(float(avgMs) / 1000.0, 2),
        ffmpegCapabilities=detectFfmpegCapabilities(),
        recentRenders=recentRenders,
    )


@router.get("/distributions/adapters")
def listChannelAdapters() -> list[dict]:
    """查询已注册的标准化渠道插件列表"""
    return adapterRegistry.listMetadata()


@router.get("/distributions", response_model=list[DistributionJobResponse])
def listDistributionJobs(db: Session = Depends(getDb)) -> list[DistributionJob]:
    """查询历史分发与定时调度任务"""
    return list(db.scalars(select(DistributionJob).order_by(desc(DistributionJob.createdAt))).all())


@router.post("/distributions", response_model=DistributionJobResponse)
async def createDistributionJob(
    req: DistributionCreateRequest,
    db: Session = Depends(getDb),
) -> DistributionJob:
    """创建分发任务（带幂等防重校验；delayMinutes=0 立即执行，>0 进入持久化后台定时调度）"""
    try:
        job, shouldExecuteNow = scheduleOrCreateDistribution(
            db=db,
            renderTaskId=req.renderTaskId,
            adapterName=req.adapterName,
            accountRef=req.accountRef,
            caption=req.caption,
            hashtags=req.hashtags,
            scheduledAt=req.scheduledAt,
            delayMinutes=req.delayMinutes,
            allowPendingRender=False,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if shouldExecuteNow:
        executed = await executeDistributionJobById(job.id)
        if executed:
            return executed
    return job


@router.post("/distributions/{jobId}/runNow", response_model=DistributionJobResponse)
async def triggerDistributionNow(jobId: str, db: Session = Depends(getDb)) -> DistributionJob:
    """立即触发指定定时或重试中的分发任务"""
    job = db.get(DistributionJob, jobId)
    if not job:
        raise HTTPException(status_code=404, detail="分发任务不存在")
    executed = await executeDistributionJobById(jobId)
    if not executed:
        raise HTTPException(status_code=404, detail="分发任务不存在")
    return executed


# ===================== 可复用全自动工作流模板路由 =====================


@router.get("/workflows", response_model=list[WorkflowTemplateResponse])
def getWorkflowTemplates(db: Session = Depends(getDb)) -> list[WorkflowTemplate]:
    """查询所有可一键复用的全自动带货工作流模板"""
    return listWorkflowTemplates(db)


@router.post("/workflows", response_model=WorkflowTemplateResponse)
def addWorkflowTemplate(
    req: WorkflowTemplateCreateRequest,
    db: Session = Depends(getDb),
) -> WorkflowTemplate:
    """新建工作流模板"""
    return createWorkflowTemplate(db, req)


@router.delete("/workflows/{workflowId}")
def removeWorkflowTemplate(workflowId: str, db: Session = Depends(getDb)) -> dict:
    """删除工作流模板"""
    if not deleteWorkflowTemplate(db, workflowId):
        raise HTTPException(status_code=404, detail="工作流模板不存在")
    return {"deleted": True, "workflowId": workflowId}


@router.post("/workflows/{workflowId}/run", response_model=WorkflowRunResponse)
async def triggerWorkflowTemplate(
    workflowId: str,
    db: Session = Depends(getDb),
) -> WorkflowRunResponse:
    """一键触发全自动工作流：自动选品 → 高转化基因裂变 → 批量渲染 → 后台定时分发"""
    try:
        return await runWorkflowTemplate(db, workflowId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
