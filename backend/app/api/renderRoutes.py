"""视频批量渲染与实时 SSE 日志推送 API 路由"""

import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import RenderTask, ScriptVariant
from app.models.schemas import (
    BatchRenderRequest,
    BreakdownRequest,
    PublishKitResponse,
    QuickLaunchRequest,
    QuickLaunchResponse,
    RenderTaskResponse,
    ScriptGenerateRequest,
)
from app.providers.ttsProvider import AVAILABLE_VOICES, MIMO_PRESET_VOICES, MIMO_TTS_MODELS
from app.services.renderEngine import RENDER_TEMPLATES, detectFfmpegCapabilities
from app.services.taskRunner import renderTaskRunner
from app.services.viralLab import analyzeReferenceMaterial, generatePublishKit, generateScriptVariants

router = APIRouter(prefix="/renders", tags=["视频批量工厂"])


@router.get("/templates")
def getRenderTemplates() -> dict:
    """获取内置带货视频模板、小米 MiMo-TTS / Edge-TTS 音色列表与当前 FFmpeg 滤镜能力"""
    return {
        "templates": RENDER_TEMPLATES,
        "voices": AVAILABLE_VOICES,
        "mimoModels": MIMO_TTS_MODELS,
        "mimoVoices": MIMO_PRESET_VOICES,
        "ffmpeg": detectFfmpegCapabilities(),
    }


@router.get("", response_model=list[RenderTaskResponse])
def listRenderTasks(db: Session = Depends(getDb)) -> list[RenderTask]:
    """按创建时间倒序查询全部渲染任务"""
    return list(db.scalars(select(RenderTask).order_by(desc(RenderTask.createdAt))).all())


@router.post("/batch", response_model=list[RenderTaskResponse])
async def submitBatchRender(
    req: BatchRenderRequest,
    db: Session = Depends(getDb),
) -> list[RenderTask]:
    """批量提交多条脚本进入 FFmpeg 并发渲染队列"""
    createdTasks: list[RenderTask] = []
    for scriptId in req.scriptIds:
        script = db.get(ScriptVariant, scriptId)
        if not script:
            raise HTTPException(status_code=404, detail=f"脚本不存在: {scriptId}")
        task = RenderTask(
            productId=script.productId,
            scriptId=script.id,
            templateId=req.templateId,
            status="queued",
            progress=5,
            currentStep="已加入 FFmpeg 渲染队列",
            logs=["[队列] 任务已创建，等待分配渲染 Worker"],
        )
        db.add(task)
        createdTasks.append(task)

    db.commit()
    for task in createdTasks:
        db.refresh(task)
        renderTaskRunner.enqueue(
            taskId=task.id,
            bgmTone=req.bgmTone,
            fastPreview=req.useFastPreviewResolution,
            voiceProvider=req.voiceProvider,
            voiceName=req.voiceName,
            useProductAssets=req.useProductAssets,
            mimoModel=req.mimoModel,
            voiceDesignPrompt=req.voiceDesignPrompt,
        )
    return createdTasks


@router.post("/quickLaunch", response_model=QuickLaunchResponse)
async def quickLaunchPipeline(
    req: QuickLaunchRequest,
    db: Session = Depends(getDb),
) -> QuickLaunchResponse:
    """一键启动全流程：自动完成参考拆解 → 批量脚本裂变 → 提交 FFmpeg 并发渲染"""
    try:
        breakdown = await analyzeReferenceMaterial(
            db,
            BreakdownRequest(
                productId=req.productId,
                sourceLabel="一键流水线参考模板",
                rawTranscript=req.referenceTranscript,
            ),
        )
        scripts = await generateScriptVariants(
            db,
            ScriptGenerateRequest(
                productId=req.productId,
                breakdownId=breakdown.id,
                count=req.scriptCount,
                templateId=req.templateId,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    tasks: list[RenderTask] = []
    if req.autoRender and scripts:
        tasks = await submitBatchRender(
            BatchRenderRequest(
                scriptIds=[item.id for item in scripts],
                templateId=req.templateId,
                useFastPreviewResolution=True,
            ),
            db=db,
        )

    return QuickLaunchResponse(
        breakdown=breakdown,
        scripts=scripts,
        renderTasks=tasks,
    )


@router.post("/{taskId}/retry", response_model=RenderTaskResponse)
async def retryRenderTask(taskId: str, db: Session = Depends(getDb)) -> RenderTask:
    """失败或需重渲的任务单步重试"""
    task = db.get(RenderTask, taskId)
    if not task:
        raise HTTPException(status_code=404, detail="渲染任务不存在")
    task.status = "queued"
    task.progress = 5
    task.currentStep = "已重新入队"
    task.errorMessage = None
    logs = list(task.logs or [])
    logs.append("[队列] 触发手动重试，重新进入渲染队列")
    task.logs = logs
    db.commit()
    db.refresh(task)
    renderTaskRunner.enqueue(taskId=task.id, fastPreview=True)
    return task


@router.post("/{taskId}/publishKit", response_model=PublishKitResponse)
async def buildPublishKit(taskId: str, db: Session = Depends(getDb)) -> PublishKitResponse:
    """为已完成渲染的成片自动生成 3 组高点击标题、话题标签与挂品卖点摘要"""
    try:
        return await generatePublishKit(db, taskId)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{taskId}/events")
async def streamRenderEvents(taskId: str, db: Session = Depends(getDb)) -> StreamingResponse:
    """基于 SSE（Server-Sent Events）实时推送单条渲染任务的进度与 FFmpeg 日志"""
    task = db.get(RenderTask, taskId)
    if not task:
        raise HTTPException(status_code=404, detail="渲染任务不存在")

    initialPayload = {
        "taskId": task.id,
        "status": task.status,
        "progress": task.progress,
        "currentStep": task.currentStep,
        "logs": task.logs,
        "videoUrl": task.videoUrl,
        "coverUrl": task.coverUrl,
        "qcReport": task.qcReport,
        "durationMs": task.durationMs,
        "errorMessage": task.errorMessage,
    }

    async def eventGenerator():
        yield f"data: {json.dumps(initialPayload, ensure_ascii=False)}\n\n"
        if task.status in {"completed", "failed"}:
            return

        queue = renderTaskRunner.subscribe(taskId)
        try:
            while True:
                try:
                    dataStr = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"data: {dataStr}\n\n"
                    parsed = json.loads(dataStr)
                    if parsed.get("status") in {"completed", "failed"}:
                        break
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            renderTaskRunner.unsubscribe(taskId, queue)

    return StreamingResponse(
        eventGenerator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )
