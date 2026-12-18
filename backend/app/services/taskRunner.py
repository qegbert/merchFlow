"""异步批量渲染调度器与 SSE 实时事件总线

支持并发限流（Semaphore）、商品实拍素材加载、中文 TTS 语音合成路由、实时 SSE 日志推送与单步重试。
"""

import asyncio
from collections import defaultdict
from datetime import datetime
import json
import shutil

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import RenderTask, ScriptVariant
from app.models.schemas import StoryboardDsl
from app.services.assetLibrary import listMediaAssets
from app.services.renderEngine import executeRenderPlan, filterGraphCompiler


class RenderTaskRunner:
    """管理并发渲染队列与 SSE 实时状态广播"""

    def __init__(self) -> None:
        self._semaphore: asyncio.Semaphore | None = None
        self._subscribers: dict[str, list[asyncio.Queue[str]]] = defaultdict(list)

    def _getSemaphore(self) -> asyncio.Semaphore:
        """在当前事件循环中惰性初始化并发信号量"""
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(settings.maxRenderConcurrency)
        return self._semaphore

    def subscribe(self, taskId: str) -> asyncio.Queue[str]:
        """订阅指定渲染任务的实时进度流"""
        queue: asyncio.Queue[str] = asyncio.Queue()
        self._subscribers[taskId].append(queue)
        return queue

    def unsubscribe(self, taskId: str, queue: asyncio.Queue[str]) -> None:
        """取消订阅实时进度流"""
        if taskId in self._subscribers and queue in self._subscribers[taskId]:
            self._subscribers[taskId].remove(queue)

    def _broadcast(self, taskId: str, payload: dict) -> None:
        """向所有订阅该任务的 SSE 客户端推送状态帧"""
        dataStr = json.dumps(payload, ensure_ascii=False)
        for queue in list(self._subscribers.get(taskId, [])):
            queue.put_nowait(dataStr)

    def _appendStep(
        self,
        taskId: str,
        status: str,
        progress: int,
        stepName: str,
        logMessage: str,
        extraFields: dict | None = None,
    ) -> None:
        """持久化任务进度与日志，并同步触发 SSE 推送"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{timestamp}] {logMessage}"
        with SessionLocal() as db:
            task = db.get(RenderTask, taskId)
            if not task:
                return
            task.status = status
            task.progress = progress
            task.currentStep = stepName
            logs = list(task.logs or [])
            logs.append(line)
            task.logs = logs
            if extraFields:
                for key, val in extraFields.items():
                    setattr(task, key, val)
            db.commit()
            db.refresh(task)

            self._broadcast(
                taskId,
                {
                    "taskId": task.id,
                    "status": task.status,
                    "progress": task.progress,
                    "currentStep": task.currentStep,
                    "logLine": line,
                    "videoUrl": task.videoUrl,
                    "coverUrl": task.coverUrl,
                    "qcReport": task.qcReport,
                    "durationMs": task.durationMs,
                    "errorMessage": task.errorMessage,
                },
            )

    def enqueue(
        self,
        taskId: str,
        bgmTone: str = "upbeat",
        fastPreview: bool = False,
        voiceProvider: str = "auto",
        voiceName: str = "冰糖",
        useProductAssets: bool = True,
        mimoModel: str | None = None,
        voiceDesignPrompt: str | None = None,
    ) -> None:
        """将渲染任务提交到后台协程池"""
        asyncio.create_task(
            self._runSingleTask(
                taskId=taskId,
                bgmTone=bgmTone,
                fastPreview=fastPreview,
                voiceProvider=voiceProvider,
                voiceName=voiceName,
                useProductAssets=useProductAssets,
                mimoModel=mimoModel,
                voiceDesignPrompt=voiceDesignPrompt,
            )
        )

    async def _runSingleTask(
        self,
        taskId: str,
        bgmTone: str,
        fastPreview: bool,
        voiceProvider: str,
        voiceName: str,
        useProductAssets: bool,
        mimoModel: str | None = None,
        voiceDesignPrompt: str | None = None,
    ) -> None:
        """执行单条视频的完整语音合成、实拍素材融合与 FFmpeg 编译渲染流程"""
        sem = self._getSemaphore()
        async with sem:
            workDir = settings.mediaDir / "temp" / taskId
            try:
                with SessionLocal() as db:
                    task = db.get(RenderTask, taskId)
                    if not task:
                        return
                    script = db.get(ScriptVariant, task.scriptId)
                    if not script:
                        raise ValueError("关联脚本不存在")
                    dslDict = dict(script.scenesDsl)
                    dslDict["templateId"] = task.templateId
                    audioDict = dict(dslDict.get("audio", {}))
                    audioDict["bgmTone"] = bgmTone
                    dslDict["audio"] = audioDict
                    dsl = StoryboardDsl.model_validate(dslDict)

                    productAssets: list[dict] = []
                    if useProductAssets:
                        rows = listMediaAssets(db, productId=task.productId)
                        productAssets = [
                            {"filePath": r.filePath, "assetType": r.assetType, "fileName": r.fileName}
                            for r in rows
                        ]

                self._appendStep(
                    taskId,
                    status="compiling",
                    progress=25,
                    stepName="合成中文语音并编译滤镜图",
                    logMessage=(
                        f"开始编译声明式分镜 DSL（{len(dsl.scenes)} 个分镜，挂载实拍素材 {len(productAssets)} 份，"
                        f"语音模式 {voiceProvider}）"
                    ),
                )

                outputVideoPath = settings.mediaDir / "renders" / f"{taskId}.mp4"
                outputCoverPath = settings.mediaDir / "covers" / f"{taskId}.jpg"

                plan = await asyncio.to_thread(
                    filterGraphCompiler.compile,
                    dsl,
                    workDir,
                    outputVideoPath,
                    outputCoverPath,
                    fastPreview,
                    voiceProvider,
                    voiceName,
                    productAssets,
                    mimoModel,
                    voiceDesignPrompt,
                )

                self._appendStep(
                    taskId,
                    status="rendering",
                    progress=60,
                    stepName="执行 FFmpeg 滤镜图编码",
                    logMessage=(
                        f"语音({plan.voiceProviderUsed})对齐完成，总时长 {plan.totalDurationSec}s，"
                        f"启动 {plan.encoderUsed} 滤镜合成..."
                    ),
                    extraFields={"ffmpegCommand": plan.commandDisplay},
                )

                elapsedMs, qcReport = await asyncio.to_thread(executeRenderPlan, plan)

                self._appendStep(
                    taskId,
                    status="completed",
                    progress=100,
                    stepName="渲染与质检完成",
                    logMessage=(
                        f"成片交付成功！耗时 {elapsedMs / 1000:.2f}s，"
                        f"分辨率 {qcReport.get('resolution', '-')}, "
                        f"体积 {qcReport.get('fileSizeKb', 0)} KB"
                    ),
                    extraFields={
                        "durationMs": elapsedMs,
                        "videoUrl": f"/media/renders/{outputVideoPath.name}",
                        "coverUrl": f"/media/covers/{outputCoverPath.name}" if outputCoverPath.exists() else None,
                        "qcReport": qcReport,
                        "errorMessage": None,
                    },
                )
            except Exception as exc:
                self._appendStep(
                    taskId,
                    status="failed",
                    progress=100,
                    stepName="渲染失败",
                    logMessage=f"渲染任务异常终止: {exc}",
                    extraFields={"errorMessage": str(exc)},
                )
            finally:
                if workDir.exists():
                    shutil.rmtree(workDir, ignore_errors=True)


renderTaskRunner = RenderTaskRunner()
