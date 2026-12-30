"""统一系统配置、独立 ASR 工具、用户自定义外部工具与环境诊断 API 路由"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.toolConfigSchemas import (
    AsrHubOverviewResponse,
    AsrProviderSaveRequest,
    ConfigExportBundle,
    ConfigImportRequest,
    ConfigImportResponse,
    CustomToolCreateRequest,
    CustomToolInvokeRequest,
    CustomToolInvokeResponse,
    CustomToolResponse,
    CustomToolTemplateItem,
    CustomToolUpdateRequest,
    EnvironmentDiagnosticsResponse,
    SystemToolSettingResponse,
    SystemToolSettingUpdateRequest,
)
from app.services.toolSettingsService import (
    clearAsrHubProvider,
    createCustomTool,
    deleteCustomTool,
    exportSafeConfigBundle,
    getSystemToolSettings,
    importSafeConfigBundle,
    invokeCustomTool,
    listAsrHubProviders,
    listCustomToolTemplates,
    listCustomTools,
    runEnvironmentDiagnostics,
    saveAsrHubProvider,
    updateCustomTool,
    updateSystemToolSettings,
)

router = APIRouter(prefix="/settings", tags=["统一配置与自由工具中心"])


# ===================== 1. 系统运行参数与功能开关 =====================


@router.get("/system", response_model=SystemToolSettingResponse)
def getSystemSettingsEndpoint(db: Session = Depends(getDb)) -> SystemToolSettingResponse:
    """获取当前系统运行参数、媒体工具链路径、质检护栏与功能模块开关"""
    return getSystemToolSettings(db)


@router.put("/system", response_model=SystemToolSettingResponse)
def updateSystemSettingsEndpoint(
    req: SystemToolSettingUpdateRequest,
    db: Session = Depends(getDb),
) -> SystemToolSettingResponse:
    """更新并实时生效系统运行参数与模块开关（无需重启服务）"""
    return updateSystemToolSettings(db, req)


# ===================== 2. 独立 ASR 语音转写工具中心 =====================


@router.get("/asr/providers", response_model=AsrHubOverviewResponse)
def getAsrProvidersEndpoint(db: Session = Depends(getDb)) -> AsrHubOverviewResponse:
    """查询全部 ASR 语音转写工具状态（密钥严格脱敏）"""
    return listAsrHubProviders(db)


@router.put("/asr/config", response_model=AsrHubOverviewResponse)
def saveAsrProviderEndpoint(
    req: AsrProviderSaveRequest,
    db: Session = Depends(getDb),
) -> AsrHubOverviewResponse:
    """保存并启用独立 ASR 语音转写工具"""
    try:
        return saveAsrHubProvider(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/asr/config/{providerId}", response_model=AsrHubOverviewResponse)
def clearAsrProviderEndpoint(
    providerId: str,
    db: Session = Depends(getDb),
) -> AsrHubOverviewResponse:
    """清除指定 ASR 工具配置并回落默认"""
    return clearAsrHubProvider(db, providerId)


# ===================== 3. 用户自由配置的自定义外部工具 =====================


@router.get("/customTools/templates", response_model=list[CustomToolTemplateItem])
def getCustomToolTemplatesEndpoint() -> list[CustomToolTemplateItem]:
    """获取开箱即用的自定义工具快速模板（飞书/钉钉/企微/n8n/自定义 HTTP API）"""
    return listCustomToolTemplates()


@router.get("/customTools", response_model=list[CustomToolResponse])
def getCustomToolsEndpoint(db: Session = Depends(getDb)) -> list[CustomToolResponse]:
    """列出用户已注册的全部自定义工具（敏感请求头脱敏展示）"""
    return listCustomTools(db)


@router.post("/customTools", response_model=CustomToolResponse)
def createCustomToolEndpoint(
    req: CustomToolCreateRequest,
    db: Session = Depends(getDb),
) -> CustomToolResponse:
    """注册新自定义工具"""
    try:
        return createCustomTool(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/customTools/{toolId}", response_model=CustomToolResponse)
def updateCustomToolEndpoint(
    toolId: str,
    req: CustomToolUpdateRequest,
    db: Session = Depends(getDb),
) -> CustomToolResponse:
    """编辑或启停自定义工具"""
    try:
        return updateCustomTool(db, toolId, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/customTools/{toolId}")
def deleteCustomToolEndpoint(toolId: str, db: Session = Depends(getDb)) -> dict:
    """删除自定义工具"""
    if not deleteCustomTool(db, toolId):
        raise HTTPException(status_code=404, detail="自定义工具不存在")
    return {"deleted": True, "toolId": toolId}


@router.post("/customTools/{toolId}/invoke", response_model=CustomToolInvokeResponse)
async def invokeCustomToolEndpoint(
    toolId: str,
    req: CustomToolInvokeRequest,
    db: Session = Depends(getDb),
) -> CustomToolInvokeResponse:
    """在线连通性测试或手动按上下文变量触发自定义工具"""
    try:
        return await invokeCustomTool(db, toolId, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ===================== 4. 一键环境健康诊断 & 脱敏配置导出导入 =====================


@router.get("/diagnostics", response_model=EnvironmentDiagnosticsResponse)
def getDiagnosticsEndpoint(db: Session = Depends(getDb)) -> EnvironmentDiagnosticsResponse:
    """一键检测本机 FFmpeg / ffprobe / 中文字体 / Whisper / 磁盘余量与全部工具状态"""
    return runEnvironmentDiagnostics(db)


@router.get("/export", response_model=ConfigExportBundle)
def exportConfigEndpoint(db: Session = Depends(getDb)) -> ConfigExportBundle:
    """导出安全脱敏配置 JSON 清单（绝不含任何明文密钥）"""
    return exportSafeConfigBundle(db)


@router.post("/import", response_model=ConfigImportResponse)
def importConfigEndpoint(
    req: ConfigImportRequest,
    db: Session = Depends(getDb),
) -> ConfigImportResponse:
    """从脱敏配置 JSON 恢复系统参数与自定义工具结构"""
    try:
        return importSafeConfigBundle(db, req)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"配置导入失败: {exc}") from exc
