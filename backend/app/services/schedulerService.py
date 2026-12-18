"""持久化后台定时分发调度引擎

核心能力：
1. 幂等防重复发布（基于 renderTaskId + adapterName + accountRef 计算唯一幂等键）
2. 定时调度扫描（支持延迟 N 分钟到点自动执行，重启不丢失待执行任务）
3. 失败指数退避自动重试（最多 3 次：30s -> 120s -> 300s）
"""

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.channelAdapter import adapterRegistry
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import DistributionJob, RenderTask


def buildIdempotencyKey(renderTaskId: str, adapterName: str, accountRef: str) -> str:
    """为同一视频+渠道+账号生成确定性幂等键，防止重复发布"""
    raw = f"{renderTaskId}:{adapterName}:{accountRef.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


async def executeDistributionJobById(jobId: str) -> DistributionJob | None:
    """执行单条分发任务并持久化执行回执与失败退避状态"""
    with SessionLocal() as db:
        job = db.get(DistributionJob, jobId)
        if not job:
            return None
        renderTask = db.get(RenderTask, job.renderTaskId)
        if not renderTask or renderTask.status != "completed" or not renderTask.videoUrl:
            # 关联成片尚未渲染完毕时，保持 scheduled 并延迟 10 秒再检查
            job.executeAt = datetime.now(timezone.utc) + timedelta(seconds=10)
            job.resultDetail = {"message": "等待关联视频渲染完成后自动执行"}
            db.commit()
            db.refresh(job)
            return job

        adapter = adapterRegistry.get(job.adapterName)
        videoFile = settings.mediaDir / "renders" / Path(renderTask.videoUrl).name
        coverFile = (
            settings.mediaDir / "covers" / Path(renderTask.coverUrl).name
            if renderTask.coverUrl
            else None
        )

        payload = {
            "accountRef": job.accountRef,
            "caption": job.caption,
            "hashtags": job.hashtags,
            "scheduledAt": job.scheduledAt,
            "videoUrl": renderTask.videoUrl,
            "coverUrl": renderTask.coverUrl,
            "videoFilePath": str(videoFile),
            "coverFilePath": str(coverFile) if coverFile else None,
        }

    result = await adapter.execute(payload)

    with SessionLocal() as db:
        job = db.get(DistributionJob, jobId)
        if not job:
            return None

        resStatus = result.get("status", "published")
        if resStatus == "failed" and job.retryCount < job.maxRetries:
            job.retryCount += 1
            backoffSec = [30, 120, 300][min(job.retryCount - 1, 2)]
            job.status = "retrying"
            job.executeAt = datetime.now(timezone.utc) + timedelta(seconds=backoffSec)
            job.resultDetail = {
                **result,
                "message": f"{result.get('message', '执行失败')}（第 {job.retryCount}/{job.maxRetries} 次退避重试，{backoffSec}s 后执行）",
            }
        else:
            job.status = resStatus
            job.externalPostId = result.get("externalPostId")
            job.resultDetail = result
        db.commit()
        db.refresh(job)
        return job


def scheduleOrCreateDistribution(
    db: Session,
    renderTaskId: str,
    adapterName: str,
    accountRef: str,
    caption: str,
    hashtags: list[str],
    scheduledAt: str,
    delayMinutes: int = 0,
    allowPendingRender: bool = False,
) -> tuple[DistributionJob, bool]:
    """创建分发任务并校验幂等性；返回 (job, shouldExecuteNow)"""
    renderTask = db.get(RenderTask, renderTaskId)
    if not renderTask:
        raise ValueError("关联渲染任务不存在")
    if not allowPendingRender and (renderTask.status != "completed" or not renderTask.videoUrl):
        raise ValueError("关联渲染任务尚未完成，无法创建分发任务")

    # 校验插件是否存在
    adapterRegistry.get(adapterName)

    idemKey = buildIdempotencyKey(renderTaskId, adapterName, accountRef)
    existing = db.scalars(
        select(DistributionJob)
        .where(DistributionJob.idempotencyKey == idemKey)
        .where(DistributionJob.status.in_(["published", "scheduled", "retrying"]))
        .limit(1)
    ).first()
    if existing:
        return existing, False

    now = datetime.now(timezone.utc)
    execTime = now + timedelta(minutes=delayMinutes)
    label = f"{delayMinutes} 分钟后定时执行 ({execTime.strftime('%H:%M')})" if delayMinutes > 0 else scheduledAt

    job = DistributionJob(
        renderTaskId=renderTaskId,
        adapterName=adapterName,
        accountRef=accountRef,
        caption=caption,
        hashtags=hashtags,
        scheduledAt=label,
        executeAt=execTime,
        idempotencyKey=idemKey,
        status="scheduled",
        resultDetail={
            "message": f"已进入后台定时调度队列（预计 {delayMinutes} 分钟后自动触发）"
            if delayMinutes > 0
            else "等待调度执行"
        },
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job, (delayMinutes == 0 and renderTask.status == "completed")


class DistributionScheduler:
    """后台持久化定时调度守护循环"""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._running = False

    def start(self) -> None:
        """启动后台定时扫描协程"""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """优雅关闭后台调度循环"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def tickOnce(self) -> int:
        """扫描一次到期任务并执行，返回本次触发数量（便于单元测试精确驱动）"""
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            dueJobs = list(
                db.scalars(
                    select(DistributionJob).where(
                        DistributionJob.status.in_(["scheduled", "retrying"])
                    )
                ).all()
            )
            dueIds: list[str] = []
            for item in dueJobs:
                execAt = item.executeAt
                if execAt is None:
                    dueIds.append(item.id)
                else:
                    if execAt.tzinfo is None:
                        execAt = execAt.replace(tzinfo=timezone.utc)
                    if execAt <= now:
                        dueIds.append(item.id)

        for jobId in dueIds:
            try:
                await executeDistributionJobById(jobId)
            except Exception:
                continue
        return len(dueIds)

    async def _loop(self) -> None:
        """每 5 秒轮询一次到期定时分发任务"""
        while self._running:
            try:
                await self.tickOnce()
            except Exception:
                pass
            await asyncio.sleep(5)


distributionScheduler = DistributionScheduler()
