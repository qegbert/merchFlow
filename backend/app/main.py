"""MerchFlow FastAPI 应用入口

支持独立前后端开发联调，也支持生产环境下单容器直接托管 Vite 构建后的静态 Web 控制台。
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    assetRoutes,
    distributionRoutes,
    harnessRoutes,
    llmRoutes,
    productRoutes,
    renderRoutes,
    strategyRoutes,
    toolConfigRoutes,
    ttsRoutes,
    v2Routes,
    videoModelRoutes,
    viralRoutes,
)
from app.core.config import settings
from app.core.database import SessionLocal, initDatabase
from app.services.accountMatrix import seedInitialAccounts
from app.services.productPool import seedInitialProducts
from app.services.schedulerService import distributionScheduler
from app.services.strategyEngine import seedInitialPerformanceRecords, seedInitialStrategyRules
from app.services.toolSettingsService import syncRuntimeSettingsOnStartup
from app.services.workflowService import seedInitialWorkflowTemplates


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """应用启动生命周期：准备目录、平滑迁移建表、同步动态工具配置、初始化默认数据并启动后台调度"""
    settings.ensureDirectories()
    initDatabase()
    syncRuntimeSettingsOnStartup()
    with SessionLocal() as db:
        seedInitialProducts(db)
        seedInitialAccounts(db)
        seedInitialStrategyRules(db)
        seedInitialPerformanceRecords(db)
        seedInitialWorkflowTemplates(db)
    distributionScheduler.start()
    try:
        yield
    finally:
        await distributionScheduler.stop()


app = FastAPI(
    title="MerchFlow API",
    description="开源 AI 电商内容生产与纯 FFmpeg 滤镜渲染工作流引擎",
    version=settings.appVersion,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册核心业务 API 路由
app.include_router(productRoutes.router, prefix=settings.apiPrefix)
app.include_router(viralRoutes.router, prefix=settings.apiPrefix)
app.include_router(renderRoutes.router, prefix=settings.apiPrefix)
app.include_router(assetRoutes.router, prefix=settings.apiPrefix)
app.include_router(strategyRoutes.router, prefix=settings.apiPrefix)
app.include_router(llmRoutes.router, prefix=settings.apiPrefix)
app.include_router(ttsRoutes.router, prefix=settings.apiPrefix)
app.include_router(videoModelRoutes.router, prefix=settings.apiPrefix)
app.include_router(v2Routes.router, prefix=settings.apiPrefix)
app.include_router(harnessRoutes.router, prefix=settings.apiPrefix)
app.include_router(toolConfigRoutes.router, prefix=settings.apiPrefix)
app.include_router(distributionRoutes.router, prefix=settings.apiPrefix)

# 挂载静态成片与封面目录
settings.ensureDirectories()
app.mount("/media", StaticFiles(directory=str(settings.mediaDir)), name="media")


@app.get("/health")
def healthCheck() -> dict:
    """服务健康检查探针"""
    return {"status": "ok", "app": settings.appName, "version": settings.appVersion}


# 生产单容器模式：若存在 Vite 构建产物 frontend/dist，则直接托管 Web 控制台
if settings.frontendDistDir.exists():
    assetsDir = settings.frontendDistDir / "assets"
    if assetsDir.exists():
        app.mount("/assets", StaticFiles(directory=str(assetsDir)), name="frontend-assets")

    @app.get("/{fullPath:path}")
    def serveSpaFallback(fullPath: str):
        """SPA 静态资源回退路由"""
        candidate = settings.frontendDistDir / fullPath
        if fullPath and candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(settings.frontendDistDir / "index.html")
