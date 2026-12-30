"""MerchFlow 统一系统配置、独立 ASR 工具、自定义工具注册与环境诊断服务

核心设计：
1. 系统运行参数（FFmpeg 路径、默认画质/帧率、Harness 自动自愈/及格线/VLM 开关、预算上限、功能模块开关、纯离线隐私模式）
   持久化至 SQLite 并在保存后实时生效，无需重启服务；
2. 独立 ASR 语音转写配置（支持自动复用 AI 中心密钥 / 硅基流动 SenseVoice / OpenAI Whisper / Groq Whisper / 自定义 Faster-Whisper / 本地 Whisper CLI）；
3. 用户自由配置自定义外部工具（Webhook / 飞书钉钉企微机器人 / n8n 自动化 / 自定义 HTTP API），
   支持请求头敏感值脱敏、变量模板插值、在线 Dry-Run / 真实连通测试、业务事件自动触发，以及一键暴露给 MCP Agent 调用；
4. 一键环境诊断（真实探测 FFmpeg / ffprobe / 中文字体 / Whisper / 磁盘空间与 7 大工具就绪状态）与脱敏配置导入导出。
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.parse import urlparse
import uuid

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import (
    AsrProviderConfig,
    CustomToolConfig,
    SystemToolSetting,
)
from app.models.toolConfigSchemas import (
    AsrHubOverviewResponse,
    AsrProviderSaveRequest,
    AsrProviderStatusItem,
    ConfigExportBundle,
    ConfigImportRequest,
    ConfigImportResponse,
    CustomToolCreateRequest,
    CustomToolInvokeRequest,
    CustomToolInvokeResponse,
    CustomToolResponse,
    CustomToolTemplateItem,
    CustomToolUpdateRequest,
    DiagnosticCheckItem,
    EnvironmentDiagnosticsResponse,
    FeatureFlagsModel,
    SystemToolSettingResponse,
    SystemToolSettingUpdateRequest,
    ToolStackStatusItem,
)
from app.providers.llmProvider import maskApiKey


DEFAULT_FEATURE_FLAGS: dict[str, bool] = {
    "enableDiscovery": True,
    "enableCharacterSwap": True,
    "enableHarnessLab": True,
    "enableOfflineOnlyMode": False,
}

# 独立 ASR 语音转写工具预设目录
ASR_HUB_PRESETS: list[dict] = [
    {
        "providerId": "autoReuse",
        "displayName": "自动复用 AI 中心密钥（默认）",
        "region": "智能路由",
        "requiresApiKey": False,
        "defaultBaseUrl": "",
        "defaultModel": "auto",
        "models": [{"id": "auto", "name": "自动复用已配的硅基流动 / OpenAI / 本机 Whisper"}],
        "keyPlaceholder": "无需单独填写",
        "docHint": "自动复用 AI 模型中心里已配置的硅基流动或 OpenAI Key，无需重复配置。",
    },
    {
        "providerId": "siliconflowAsr",
        "displayName": "硅基流动 SenseVoiceSmall（独立配置）",
        "region": "国内推荐",
        "requiresApiKey": True,
        "defaultBaseUrl": "https://api.siliconflow.cn/v1/audio/transcriptions",
        "defaultModel": "FunAudioLLM/SenseVoiceSmall",
        "models": [
            {"id": "FunAudioLLM/SenseVoiceSmall", "name": "SenseVoiceSmall（中英粤语快且便宜）"},
            {"id": "TeleAI/TeleSpeechASR", "name": "TeleSpeechASR（中文语音识别）"},
        ],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "适合中文带货口播视频转写，填硅基流动 API Key 即可独立使用。",
    },
    {
        "providerId": "openaiAsr",
        "displayName": "OpenAI Whisper-1",
        "region": "国际主流",
        "requiresApiKey": True,
        "defaultBaseUrl": "https://api.openai.com/v1/audio/transcriptions",
        "defaultModel": "whisper-1",
        "models": [
            {"id": "whisper-1", "name": "Whisper-1（多语种高精度）"},
            {"id": "gpt-4o-mini-transcribe", "name": "GPT-4o Mini Transcribe"},
        ],
        "keyPlaceholder": "sk-proj-xxxxxxxxxxxxxxxx",
        "docHint": "支持跨境英文与多语种爆款视频拆解转写。",
    },
    {
        "providerId": "groqAsr",
        "displayName": "Groq Whisper Large v3 Turbo",
        "region": "国际极速",
        "requiresApiKey": True,
        "defaultBaseUrl": "https://api.groq.com/openai/v1/audio/transcriptions",
        "defaultModel": "whisper-large-v3-turbo",
        "models": [
            {"id": "whisper-large-v3-turbo", "name": "Whisper Large v3 Turbo（极速低价）"},
            {"id": "whisper-large-v3", "name": "Whisper Large v3（高精度）"},
        ],
        "keyPlaceholder": "gsk_xxxxxxxxxxxxxxxx",
        "docHint": "OpenAI 兼容极速转写端点，适合长爆款原片秒级出稿。",
    },
    {
        "providerId": "customAsr",
        "displayName": "自定义兼容 /v1/audio/transcriptions",
        "region": "自建 / 本地",
        "requiresApiKey": False,
        "defaultBaseUrl": "http://127.0.0.1:8001/v1/audio/transcriptions",
        "defaultModel": "whisper-1",
        "models": [
            {"id": "whisper-1", "name": "Faster-Whisper / FunASR / OneAPI 兼容模型"},
        ],
        "keyPlaceholder": "本地服务可留空或填自定义 Token",
        "docHint": "可接入本机 Faster-Whisper-Server、FunASR 网关或任意 OpenAI 语音转写兼容中转站。",
    },
    {
        "providerId": "localWhisperCli",
        "displayName": "本机 Whisper CLI（完全离线）",
        "region": "本机离线",
        "requiresApiKey": False,
        "defaultBaseUrl": "",
        "defaultModel": "base",
        "models": [
            {"id": "tiny", "name": "tiny（极速轻量）"},
            {"id": "base", "name": "base（速度与精度均衡）"},
            {"id": "small", "name": "small（更高中文精度）"},
            {"id": "medium", "name": "medium（高配机器推荐）"},
        ],
        "keyPlaceholder": "免 API Key，调用系统配置中的 whisperBin",
        "docHint": "100% 离线调用本机 whisper 命令行工具，需提前安装 openai-whisper。",
    },
]

ASR_PRESET_MAP = {item["providerId"]: item for item in ASR_HUB_PRESETS}

# 开箱即用的自定义外部工具快速模板
CUSTOM_TOOL_TEMPLATES: list[dict] = [
    {
        "templateId": "feishuBot",
        "name": "飞书群成片通知机器人",
        "category": "notify",
        "description": "视频过审或排期导出时，自动将对账短码、标题和成片信息推送到运营飞书群。",
        "method": "POST",
        "endpointPlaceholder": "https://open.feishu.cn/open-apis/bot/v2/hook/你的HookID",
        "headersTemplate": {"Content-Type": "application/json"},
        "payloadTemplate": json.dumps(
            {
                "msg_type": "text",
                "content": {
                    "text": "[MerchFlow 运营通知] 事件：{{event}} | 短码：{{trackingCode}} | 标题：{{title}} | 账号：{{accountName}}"
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        "triggerEvents": ["onVariantApproved", "onScheduleExported"],
    },
    {
        "templateId": "dingtalkBot",
        "name": "钉钉群带货同步机器人",
        "category": "notify",
        "description": "成片过审或导出后推送 Markdown 播报到钉钉运营群。",
        "method": "POST",
        "endpointPlaceholder": "https://oapi.dingtalk.com/robot/send?access_token=你的Token",
        "headersTemplate": {"Content-Type": "application/json"},
        "payloadTemplate": json.dumps(
            {
                "msgtype": "text",
                "text": {
                    "content": "MerchFlow 通知：{{event}} | 短码 {{trackingCode}} | {{title}} | 链接 {{videoUrl}}"
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        "triggerEvents": ["onVariantApproved"],
    },
    {
        "templateId": "wecomBot",
        "name": "企业微信群机器人",
        "category": "notify",
        "description": "同步今日排期包或爆款视频成片摘要到企业微信群。",
        "method": "POST",
        "endpointPlaceholder": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=你的Key",
        "headersTemplate": {"Content-Type": "application/json"},
        "payloadTemplate": json.dumps(
            {
                "msgtype": "text",
                "text": {
                    "content": "[MerchFlow] {{event}} · {{trackingCode}} · {{title}}"
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        "triggerEvents": ["onScheduleExported"],
    },
    {
        "templateId": "n8nWorkflow",
        "name": "n8n / Coze / Dify 自动化工作流 Webhook",
        "category": "workflow",
        "description": "把 MerchFlow 产出的结构化视频元数据推送给你的 n8n / Make / Coze 流程做二次归档、上传网盘或飞书多维表格。",
        "method": "POST",
        "endpointPlaceholder": "http://127.0.0.1:5678/webhook/merchflow-release",
        "headersTemplate": {"Content-Type": "application/json", "X-Webhook-Secret": ""},
        "payloadTemplate": json.dumps(
            {
                "source": "MerchFlow",
                "event": "{{event}}",
                "videoVariantId": "{{videoVariantId}}",
                "trackingCode": "{{trackingCode}}",
                "title": "{{title}}",
                "accountName": "{{accountName}}",
                "videoUrl": "{{videoUrl}}",
                "exportCount": "{{exportCount}}",
            },
            ensure_ascii=False,
            indent=2,
        ),
        "triggerEvents": ["manual", "onScheduleExported"],
    },
    {
        "templateId": "customHttpApi",
        "name": "自定义 REST HTTP 工具（支持 MCP Agent 调用）",
        "category": "httpApi",
        "description": "接入自有 ERP 选品接口、内部素材库查询或第三方数据分析 API，配置后可在控制台测试也可供外部 Agent 直接调用。",
        "method": "POST",
        "endpointPlaceholder": "https://your-internal-api.example.com/v1/tool",
        "headersTemplate": {"Content-Type": "application/json", "Authorization": ""},
        "payloadTemplate": json.dumps(
            {
                "query": "{{query}}",
                "trackingCode": "{{trackingCode}}",
                "title": "{{title}}",
            },
            ensure_ascii=False,
            indent=2,
        ),
        "triggerEvents": ["manual"],
    },
]

_SENSITIVE_HEADER_KEYWORDS = ("authorization", "token", "key", "secret", "cookie", "password")


def _utcNow() -> datetime:
    return datetime.now(timezone.utc)


def _normalizeFeatureFlags(raw: dict | None) -> dict[str, bool]:
    merged = dict(DEFAULT_FEATURE_FLAGS)
    if isinstance(raw, dict):
        for k in DEFAULT_FEATURE_FLAGS:
            if k in raw:
                merged[k] = bool(raw[k])
    return merged


def _applySettingToRuntime(row: SystemToolSetting) -> None:
    """将持久化配置实时同步到全局 settings 实例，无需重启服务"""
    if (row.ffmpegBin or "").strip():
        settings.ffmpegBin = row.ffmpegBin.strip()
    if (row.ffprobeBin or "").strip():
        settings.ffprobeBin = row.ffprobeBin.strip()
    settings.maxRenderConcurrency = max(1, min(int(row.maxRenderConcurrency or 2), 8))
    if row.defaultResolution == "1080p":
        settings.defaultVideoWidth = 1080
        settings.defaultVideoHeight = 1920
    else:
        settings.defaultVideoWidth = 540
        settings.defaultVideoHeight = 960
    settings.defaultVideoFps = max(15, min(int(row.defaultFps or 24), 60))


def _ensureSystemSettingRow(db: Session) -> SystemToolSetting:
    row = db.get(SystemToolSetting, "global")
    if not row:
        row = SystemToolSetting(
            id="global",
            ffmpegBin=settings.ffmpegBin,
            ffprobeBin=settings.ffprobeBin,
            whisperBin="whisper",
            defaultResolution="540p",
            defaultFps=24,
            maxRenderConcurrency=settings.maxRenderConcurrency,
            defaultExportDir=str(settings.mediaDir / "exports"),
            enableAutoRepair=1,
            defaultPassScore=80.0,
            maxRepairRounds=2,
            enableVlmVisualCheck=1,
            defaultBudgetCapCny=10.0,
            minExperimentImpressions=500,
            featureFlags=dict(DEFAULT_FEATURE_FLAGS),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _toSystemSettingResponse(row: SystemToolSetting) -> SystemToolSettingResponse:
    flags = _normalizeFeatureFlags(row.featureFlags)
    return SystemToolSettingResponse(
        ffmpegBin=row.ffmpegBin or "ffmpeg",
        ffprobeBin=row.ffprobeBin or "ffprobe",
        whisperBin=row.whisperBin or "whisper",
        defaultResolution="1080p" if row.defaultResolution == "1080p" else "540p",
        defaultFps=int(row.defaultFps or 24),
        maxRenderConcurrency=int(row.maxRenderConcurrency or 2),
        defaultExportDir=row.defaultExportDir or str(settings.mediaDir / "exports"),
        enableAutoRepair=bool(row.enableAutoRepair),
        defaultPassScore=float(row.defaultPassScore or 80.0),
        maxRepairRounds=int(row.maxRepairRounds if row.maxRepairRounds is not None else 2),
        enableVlmVisualCheck=bool(row.enableVlmVisualCheck),
        defaultBudgetCapCny=float(row.defaultBudgetCapCny if row.defaultBudgetCapCny is not None else 10.0),
        minExperimentImpressions=int(row.minExperimentImpressions or 500),
        featureFlags=FeatureFlagsModel(**flags),
        updatedAt=row.updatedAt,
    )


def getSystemToolSettings(db: Session | None = None) -> SystemToolSettingResponse:
    """获取当前系统运行参数与模块开关"""
    if db is not None:
        row = _ensureSystemSettingRow(db)
        _applySettingToRuntime(row)
        return _toSystemSettingResponse(row)
    with SessionLocal() as tempDb:
        row = _ensureSystemSettingRow(tempDb)
        _applySettingToRuntime(row)
        return _toSystemSettingResponse(row)


def isOfflineOnlyMode(db: Session | None = None) -> bool:
    """快速判断当前是否开启了纯离线隐私模式（禁止全部外部云端模型与联网请求）"""
    try:
        cfg = getSystemToolSettings(db)
        return bool(cfg.featureFlags.enableOfflineOnlyMode)
    except Exception:
        return False


def updateSystemToolSettings(
    db: Session,
    req: SystemToolSettingUpdateRequest,
) -> SystemToolSettingResponse:
    """更新并实时生效全局系统运行参数与模块开关"""
    row = _ensureSystemSettingRow(db)
    if req.ffmpegBin is not None:
        row.ffmpegBin = req.ffmpegBin.strip()
    if req.ffprobeBin is not None:
        row.ffprobeBin = req.ffprobeBin.strip()
    if req.whisperBin is not None:
        row.whisperBin = req.whisperBin.strip()
    if req.defaultResolution is not None:
        row.defaultResolution = req.defaultResolution
    if req.defaultFps is not None:
        row.defaultFps = req.defaultFps
    if req.maxRenderConcurrency is not None:
        row.maxRenderConcurrency = req.maxRenderConcurrency
    if req.defaultExportDir is not None:
        row.defaultExportDir = req.defaultExportDir.strip()
    if req.enableAutoRepair is not None:
        row.enableAutoRepair = 1 if req.enableAutoRepair else 0
    if req.defaultPassScore is not None:
        row.defaultPassScore = float(req.defaultPassScore)
    if req.maxRepairRounds is not None:
        row.maxRepairRounds = int(req.maxRepairRounds)
    if req.enableVlmVisualCheck is not None:
        row.enableVlmVisualCheck = 1 if req.enableVlmVisualCheck else 0
    if req.defaultBudgetCapCny is not None:
        row.defaultBudgetCapCny = float(req.defaultBudgetCapCny)
    if req.minExperimentImpressions is not None:
        row.minExperimentImpressions = int(req.minExperimentImpressions)
    if req.featureFlags is not None:
        row.featureFlags = req.featureFlags.model_dump()

    db.commit()
    db.refresh(row)
    _applySettingToRuntime(row)
    return _toSystemSettingResponse(row)


def syncRuntimeSettingsOnStartup() -> None:
    """应用启动时同步加载持久化系统设置"""
    try:
        getSystemToolSettings()
    except Exception:
        pass


# ===================== 2. 独立 ASR 语音转写工具管理 =====================


def listAsrHubProviders(db: Session) -> AsrHubOverviewResponse:
    """列出全部独立 ASR 语音转写引擎与当前激活状态（密钥严格脱敏）"""
    sysCfg = getSystemToolSettings(db)
    localWhisperReady = bool(shutil.which(sysCfg.whisperBin or "whisper"))
    savedMap = {row.providerId: row for row in db.scalars(select(AsrProviderConfig)).all()}

    activeRow = next((r for r in savedMap.values() if r.isActive == 1), None)
    activePid = activeRow.providerId if activeRow else "autoReuse"
    activePreset = ASR_PRESET_MAP.get(activePid, ASR_HUB_PRESETS[0])

    items: list[AsrProviderStatusItem] = []
    for preset in ASR_HUB_PRESETS:
        pid = preset["providerId"]
        saved = savedMap.get(pid)
        rawKey = (saved.apiKey if saved else "").strip()
        items.append(
            AsrProviderStatusItem(
                providerId=pid,
                displayName=preset["displayName"],
                region=preset["region"],
                requiresApiKey=bool(preset["requiresApiKey"]),
                defaultBaseUrl=preset["defaultBaseUrl"],
                defaultModel=preset["defaultModel"],
                models=preset["models"],
                keyPlaceholder=preset["keyPlaceholder"],
                docHint=preset["docHint"],
                hasApiKey=bool(rawKey),
                maskedApiKey=maskApiKey(rawKey) if rawKey else "",
                configuredBaseUrl=(saved.apiBase if saved and saved.apiBase else preset["defaultBaseUrl"]),
                configuredModel=(saved.model if saved and saved.model else preset["defaultModel"]),
                language=(saved.language if saved and saved.language else "zh"),
                isActive=(pid == activePid),
            )
        )

    activeItem = next((i for i in items if i.isActive), items[0])
    if activePid == "localWhisperCli":
        ready = localWhisperReady
    elif activePid == "autoReuse":
        # 延迟导入避免循环依赖
        from app.providers.asrProvider import getAsrProviderStatus

        ready = bool(getAsrProviderStatus(db).get("ready"))
    else:
        ready = bool(activeItem.hasApiKey or not activeItem.requiresApiKey)

    return AsrHubOverviewResponse(
        activeProviderId=activePid,
        activeDisplayName=activePreset["displayName"],
        activeModel=activeItem.configuredModel,
        ready=ready,
        localWhisperAvailable=localWhisperReady,
        providers=items,
    )


def saveAsrHubProvider(db: Session, req: AsrProviderSaveRequest) -> AsrHubOverviewResponse:
    """保存并启用独立 ASR 语音转写引擎"""
    preset = ASR_PRESET_MAP.get(req.providerId)
    if not preset:
        raise ValueError(f"不支持的 ASR 引擎: {req.providerId}")

    row = db.get(AsrProviderConfig, req.providerId)
    if not row:
        row = AsrProviderConfig(providerId=req.providerId)
        db.add(row)

    incomingKey = (req.apiKey or "").strip()
    if incomingKey:
        row.apiKey = incomingKey
    elif preset["requiresApiKey"] and not (row.apiKey or "").strip():
        raise ValueError(f"{preset['displayName']} 需要填写 API Key")

    row.apiBase = (req.apiBase or "").strip() or preset["defaultBaseUrl"]
    row.model = (req.model or "").strip() or preset["defaultModel"]
    row.language = (req.language or "zh").strip()

    if req.activate:
        for other in db.scalars(select(AsrProviderConfig)).all():
            other.isActive = 0
        row.isActive = 1

    db.commit()
    return listAsrHubProviders(db)


def clearAsrHubProvider(db: Session, providerId: str) -> AsrHubOverviewResponse:
    """清除指定 ASR 引擎密钥与自定义配置并回落默认"""
    row = db.get(AsrProviderConfig, providerId)
    if row:
        db.delete(row)
        db.commit()
    return listAsrHubProviders(db)


# ===================== 3. 用户自由配置的自定义外部工具 =====================


def _maskHeaders(headers: dict | None) -> tuple[dict[str, str], list[str]]:
    """对 Authorization / Token / Secret 等敏感请求头进行严格脱敏"""
    masked: dict[str, str] = {}
    keys: list[str] = []
    if not isinstance(headers, dict):
        return masked, keys
    for rawK, rawV in headers.items():
        k = str(rawK).strip()
        if not k:
            continue
        v = str(rawV or "").strip()
        keys.append(k)
        lowered = k.lower()
        if any(word in lowered for word in _SENSITIVE_HEADER_KEYWORDS) and v:
            masked[k] = maskApiKey(v) if len(v) > 8 else "****"
        else:
            masked[k] = v
    return masked, keys


def _validateSafeHttpUrl(url: str) -> str:
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("自定义工具仅支持合法的 http:// 或 https:// 端点地址")
    return cleaned


def _slugifyToolKey(rawKey: str, fallbackName: str) -> str:
    candidate = (rawKey or "").strip()
    if not candidate:
        asciiPart = re.sub(r"[^a-zA-Z0-9_]+", "_", fallbackName).strip("_").lower()
        candidate = f"tool_{asciiPart[:28]}_{uuid.uuid4().hex[:4]}" if asciiPart else f"custom_tool_{uuid.uuid4().hex[:6]}"
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", candidate).strip("_")
    if not safe:
        safe = f"custom_tool_{uuid.uuid4().hex[:6]}"
    return safe[:72]


def _toCustomToolResponse(row: CustomToolConfig) -> CustomToolResponse:
    maskedHeaders, headerKeys = _maskHeaders(row.headersJson)
    return CustomToolResponse(
        id=row.id,
        toolKey=row.toolKey,
        name=row.name,
        category=row.category,
        description=row.description,
        method=row.method,
        endpointUrl=row.endpointUrl,
        maskedHeaders=maskedHeaders,
        headerKeys=headerKeys,
        payloadTemplate=row.payloadTemplate,
        triggerEvents=list(row.triggerEvents or ["manual"]),
        timeoutSec=int(row.timeoutSec or 12),
        exposeToMcp=bool(row.exposeToMcp),
        enabled=bool(row.enabled),
        lastTestStatus=row.lastTestStatus or "untested",
        lastTestMessage=row.lastTestMessage or "",
        lastTestedAt=row.lastTestedAt,
        createdAt=row.createdAt,
    )


def listCustomToolTemplates() -> list[CustomToolTemplateItem]:
    return [CustomToolTemplateItem(**tpl) for tpl in CUSTOM_TOOL_TEMPLATES]


def listCustomTools(db: Session, *, onlyEnabled: bool = False, onlyMcpExposed: bool = False) -> list[CustomToolResponse]:
    stmt = select(CustomToolConfig).order_by(desc(CustomToolConfig.createdAt))
    if onlyEnabled:
        stmt = stmt.where(CustomToolConfig.enabled == 1)
    if onlyMcpExposed:
        stmt = stmt.where(CustomToolConfig.exposeToMcp == 1)
    rows = list(db.scalars(stmt).all())
    return [_toCustomToolResponse(r) for r in rows]


def createCustomTool(db: Session, req: CustomToolCreateRequest) -> CustomToolResponse:
    """新建用户自定义外部工具"""
    endpointUrl = _validateSafeHttpUrl(req.endpointUrl)
    toolKey = _slugifyToolKey(req.toolKey, req.name)
    existed = db.scalar(select(CustomToolConfig).where(CustomToolConfig.toolKey == toolKey))
    if existed:
        toolKey = f"{toolKey[:60]}_{uuid.uuid4().hex[:4]}"

    cleanHeaders = {str(k).strip(): str(v).strip() for k, v in (req.headersJson or {}).items() if str(k).strip()}
    row = CustomToolConfig(
        toolKey=toolKey,
        name=req.name.strip(),
        category=req.category,
        description=(req.description or "").strip(),
        method=req.method,
        endpointUrl=endpointUrl,
        headersJson=cleanHeaders,
        payloadTemplate=(req.payloadTemplate or "").strip(),
        triggerEvents=list(req.triggerEvents or ["manual"]),
        timeoutSec=int(req.timeoutSec or 12),
        exposeToMcp=1 if req.exposeToMcp else 0,
        enabled=1 if req.enabled else 0,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _toCustomToolResponse(row)


def updateCustomTool(db: Session, toolId: str, req: CustomToolUpdateRequest) -> CustomToolResponse:
    """更新用户自定义外部工具（若敏感请求头传空字符串或保留脱敏星号则保留原值）"""
    row = db.get(CustomToolConfig, toolId)
    if not row:
        raise ValueError(f"自定义工具不存在: {toolId}")

    if req.name is not None:
        row.name = req.name.strip()
    if req.category is not None:
        row.category = req.category
    if req.description is not None:
        row.description = req.description.strip()
    if req.method is not None:
        row.method = req.method
    if req.endpointUrl is not None:
        row.endpointUrl = _validateSafeHttpUrl(req.endpointUrl)
    if req.headersJson is not None:
        prevHeaders = dict(row.headersJson or {})
        merged: dict[str, str] = {}
        for rawK, rawV in req.headersJson.items():
            k = str(rawK).strip()
            if not k:
                continue
            v = str(rawV or "").strip()
            if "****" in v and k in prevHeaders:
                merged[k] = prevHeaders[k]
            else:
                merged[k] = v
        row.headersJson = merged
    if req.payloadTemplate is not None:
        row.payloadTemplate = req.payloadTemplate.strip()
    if req.triggerEvents is not None:
        row.triggerEvents = list(req.triggerEvents or ["manual"])
    if req.timeoutSec is not None:
        row.timeoutSec = int(req.timeoutSec)
    if req.exposeToMcp is not None:
        row.exposeToMcp = 1 if req.exposeToMcp else 0
    if req.enabled is not None:
        row.enabled = 1 if req.enabled else 0

    db.commit()
    db.refresh(row)
    return _toCustomToolResponse(row)


def deleteCustomTool(db: Session, toolId: str) -> bool:
    row = db.get(CustomToolConfig, toolId)
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def renderCustomToolPayload(templateText: str, variables: dict) -> str:
    """将双大括号变量 {{key}} 安全替换为真实上下文值（无任何 eval 风险）"""
    if not templateText.strip():
        return json.dumps(variables, ensure_ascii=False)

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1).strip()
        if key not in variables:
            return ""
        val = variables[key]
        # 若模板本身为 JSON，对字符串中双引号/换行做安全转义，避免破坏 JSON 语法
        rawStr = str(val)
        return rawStr.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

    return re.sub(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}", _replace, templateText)


async def invokeCustomTool(
    db: Session,
    toolIdOrKey: str,
    req: CustomToolInvokeRequest,
) -> CustomToolInvokeResponse:
    """在线测试或按变量调用用户自定义工具"""
    row = db.get(CustomToolConfig, toolIdOrKey)
    if not row:
        row = db.scalar(select(CustomToolConfig).where(CustomToolConfig.toolKey == toolIdOrKey))
    if not row:
        raise ValueError(f"自定义工具不存在: {toolIdOrKey}")

    # 纯离线模式下，阻止向非本机公网地址发包（允许 dryRun 与本机 127.0.0.1/localhost 联调）
    parsedUrl = urlparse(row.endpointUrl)
    isLocalhost = parsedUrl.hostname in {"127.0.0.1", "localhost", "::1"}
    if not req.dryRun and isOfflineOnlyMode(db) and not isLocalhost:
        return CustomToolInvokeResponse(
            ok=False,
            toolId=row.id,
            toolKey=row.toolKey,
            toolName=row.name,
            dryRun=False,
            message="当前已开启「纯离线隐私模式」，已阻止向外部公网端点发送请求（可关闭离线模式或改用演练 Dry-Run）",
        )

    defaultVars = {
        "event": "manual_test",
        "trackingCode": "MF-TEST",
        "videoVariantId": "vid_preview",
        "title": "MerchFlow 自定义工具连通性测试",
        "accountName": "测试带货账号",
        "videoUrl": "http://127.0.0.1:8000/media/renders/sample.mp4",
        "exportCount": 1,
        "query": "便携榨汁杯",
    }
    mergedVars = {**defaultVars, **(req.variables or {})}
    renderedPayload = renderCustomToolPayload(row.payloadTemplate or "", mergedVars)

    if req.dryRun:
        return CustomToolInvokeResponse(
            ok=True,
            toolId=row.id,
            toolKey=row.toolKey,
            toolName=row.name,
            dryRun=True,
            renderedPayload=renderedPayload,
            message="Dry-Run 演练成功：已完成模板变量渲染（未发送真实网络请求）",
        )

    headers = {str(k): str(v) for k, v in (row.headersJson or {}).items() if str(k).strip() and str(v).strip()}
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=float(row.timeoutSec or 12)) as client:
            if row.method.upper() == "GET":
                resp = await client.get(row.endpointUrl, headers=headers, params={k: str(v) for k, v in mergedVars.items()})
            else:
                try:
                    parsedJson = json.loads(renderedPayload)
                    resp = await client.request(row.method.upper(), row.endpointUrl, headers=headers, json=parsedJson)
                except json.JSONDecodeError:
                    resp = await client.request(
                        row.method.upper(),
                        row.endpointUrl,
                        headers=headers,
                        content=renderedPayload.encode("utf-8"),
                    )
        elapsedMs = int((time.perf_counter() - start) * 1000)
        ok = resp.status_code < 400
        preview = (resp.text or "")[:360]
        msg = f"HTTP {resp.status_code}（耗时 {elapsedMs}ms）" if ok else f"调用失败 HTTP {resp.status_code}: {preview[:120]}"

        row.lastTestStatus = "ok" if ok else "failed"
        row.lastTestMessage = msg[:280]
        row.lastTestedAt = _utcNow()
        db.commit()

        return CustomToolInvokeResponse(
            ok=ok,
            toolId=row.id,
            toolKey=row.toolKey,
            toolName=row.name,
            dryRun=False,
            httpStatus=resp.status_code,
            latencyMs=elapsedMs,
            renderedPayload=renderedPayload,
            responsePreview=preview,
            message=msg,
        )
    except Exception as exc:
        elapsedMs = int((time.perf_counter() - start) * 1000)
        errMsg = f"请求异常: {str(exc)[:220]}"
        row.lastTestStatus = "failed"
        row.lastTestMessage = errMsg
        row.lastTestedAt = _utcNow()
        db.commit()
        return CustomToolInvokeResponse(
            ok=False,
            toolId=row.id,
            toolKey=row.toolKey,
            toolName=row.name,
            dryRun=False,
            latencyMs=elapsedMs,
            renderedPayload=renderedPayload,
            message=errMsg,
        )


def dispatchCustomToolsForEventSync(db: Session, eventName: str, variables: dict) -> list[dict]:
    """业务事件发生时（如审片过审 / 排期导出）同步安全分发给已启用的自定义工具（容错不阻断主流程）"""
    tools = list(db.scalars(select(CustomToolConfig).where(CustomToolConfig.enabled == 1)).all())
    matched = [t for t in tools if eventName in (t.triggerEvents or [])]
    if not matched:
        return []

    offlineMode = isOfflineOnlyMode(db)
    results: list[dict] = []
    payloadVars = {**variables, "event": eventName}

    for tool in matched:
        parsedUrl = urlparse(tool.endpointUrl)
        isLocal = parsedUrl.hostname in {"127.0.0.1", "localhost", "::1"}
        if offlineMode and not isLocal:
            results.append({"toolId": tool.id, "ok": False, "message": "纯离线模式已跳过外网推送"})
            continue

        rendered = renderCustomToolPayload(tool.payloadTemplate or "", payloadVars)
        headers = {str(k): str(v) for k, v in (tool.headersJson or {}).items() if str(k).strip() and str(v).strip()}
        try:
            with httpx.Client(timeout=min(float(tool.timeoutSec or 8), 8.0)) as client:
                if tool.method.upper() == "GET":
                    resp = client.get(tool.endpointUrl, headers=headers, params={k: str(v) for k, v in payloadVars.items()})
                else:
                    try:
                        resp = client.request(tool.method.upper(), tool.endpointUrl, headers=headers, json=json.loads(rendered))
                    except json.JSONDecodeError:
                        resp = client.request(tool.method.upper(), tool.endpointUrl, headers=headers, content=rendered.encode("utf-8"))
            ok = resp.status_code < 400
            tool.lastTestStatus = "ok" if ok else "failed"
            tool.lastTestMessage = f"事件 {eventName} 回调 HTTP {resp.status_code}"
            tool.lastTestedAt = _utcNow()
            results.append({"toolId": tool.id, "ok": ok, "status": resp.status_code})
        except Exception as exc:
            tool.lastTestStatus = "failed"
            tool.lastTestMessage = f"事件 {eventName} 回调失败: {str(exc)[:180]}"
            tool.lastTestedAt = _utcNow()
            results.append({"toolId": tool.id, "ok": False, "message": str(exc)[:160]})
    db.commit()
    return results


# ===================== 4. 一键环境健康诊断 =====================


def _probeBinaryVersion(binName: str, args: list[str]) -> tuple[bool, str]:
    resolved = shutil.which(binName) or (binName if Path(binName).exists() else None)
    if not resolved:
        return False, f"未在 PATH 或指定路径找到可执行文件: {binName}"
    try:
        proc = subprocess.run([resolved, *args], capture_output=True, text=True, timeout=6)
        firstLine = (proc.stdout or proc.stderr or "").strip().splitlines()
        return proc.returncode == 0, (firstLine[0] if firstLine else resolved)
    except Exception as exc:
        return False, str(exc)


def runEnvironmentDiagnostics(db: Session) -> EnvironmentDiagnosticsResponse:
    """全面检查本机音视频环境、字体、磁盘与全部 7 类工具就绪状态"""
    from app.providers.characterSwapProvider import listCharacterSwapProviders
    from app.providers.llmProvider import resolveActiveLlmConfig
    from app.providers.searchProvider import listSearchProviders
    from app.providers.ttsProvider import resolveTtsProviderConfig
    from app.providers.videoProvider import resolveActiveVideoProvider
    from app.services.renderEngine import FONT_CANDIDATES, detectFfmpegCapabilities

    sysCfg = getSystemToolSettings(db)
    checks: list[DiagnosticCheckItem] = []

    # 1. FFmpeg
    ffOk, ffVer = _probeBinaryVersion(sysCfg.ffmpegBin, ["-version"])
    ffCaps = detectFfmpegCapabilities() if ffOk else {}
    checks.append(
        DiagnosticCheckItem(
            checkId="ffmpeg",
            name="FFmpeg 视频编译引擎",
            status="ok" if ffOk else "error",
            detail=ffVer if ffOk else ffVer,
            fixHint="" if ffOk else "请安装 FFmpeg（macOS: brew install ffmpeg）或在「工具链配置」填写正确路径。",
        )
    )

    # 2. ffprobe
    fpOk, fpVer = _probeBinaryVersion(sysCfg.ffprobeBin, ["-version"])
    checks.append(
        DiagnosticCheckItem(
            checkId="ffprobe",
            name="ffprobe 媒体质检探针",
            status="ok" if fpOk else "error",
            detail=fpVer,
            fixHint="" if fpOk else "请确保 ffprobe 与 FFmpeg 同目录安装，或手动填写绝对路径。",
        )
    )

    # 3. 中文字体（用于 Pillow 粗描边字幕与封面渲染）
    fontPath = next((cand for cand in FONT_CANDIDATES if Path(cand).exists()), None)
    checks.append(
        DiagnosticCheckItem(
            checkId="cjkFont",
            name="中文字体渲染支持",
            status="ok" if fontPath else "warn",
            detail=f"已检测到可用中文字体：{fontPath}" if fontPath else "未找到系统中文字体，字幕可能退化为默认位图字体",
            fixHint="" if fontPath else "Linux 请执行 sudo apt-get install -y fonts-wqy-zenhei。",
        )
    )

    # 4. 本机 Whisper CLI（可选离线转写）
    whOk, _whDetail = _probeBinaryVersion(sysCfg.whisperBin, ["--help"])
    checks.append(
        DiagnosticCheckItem(
            checkId="whisperCli",
            name="本机 Whisper 离线转写（可选）",
            status="ok" if whOk else "warn",
            detail="已安装本机 Whisper CLI，可完全离线拆解爆款视频" if whOk else "未安装本机 Whisper（可改用云端硅基流动 SenseVoice 或 OpenAI Whisper）",
            fixHint="" if whOk else "如需纯离线语音转写，可运行 pip install openai-whisper 并在下方指定 whisperBin。",
        )
    )

    # 5. 媒体目录磁盘剩余空间
    settings.ensureDirectories()
    diskUsage = shutil.disk_usage(settings.mediaDir)
    freeGb = round(diskUsage.free / (1024**3), 2)
    diskStatus = "ok" if freeGb >= 2.0 else ("warn" if freeGb >= 0.5 else "error")
    checks.append(
        DiagnosticCheckItem(
            checkId="diskSpace",
            name="媒体存储目录磁盘余量",
            status=diskStatus,
            detail=f"剩余 {freeGb} GB（路径：{settings.mediaDir}）",
            fixHint="" if diskStatus == "ok" else "磁盘空间偏紧，请清理 exports/renders 目录或更换外接存储路径。",
        )
    )

    # 6. 汇总全部 7 大工具引擎就绪状态
    activeLlm = resolveActiveLlmConfig(db=db)
    activeTts = resolveTtsProviderConfig(db=db)
    activeVid = resolveActiveVideoProvider(db=db)
    asrOv = listAsrHubProviders(db)
    swapOv = listCharacterSwapProviders(db)
    searchOv = listSearchProviders(db)
    customEnabled = listCustomTools(db, onlyEnabled=True)

    toolStack = [
        ToolStackStatusItem(
            toolType="llm",
            label="文本大模型（脚本与拆解）",
            activeEngine=f"{activeLlm.displayName} · {activeLlm.model}" if activeLlm else "内置本地规则基线（免 Key）",
            ready=True,
            modeHint="已接外部大模型" if activeLlm else "离线可用，配 Key 可提升文案质量",
        ),
        ToolStackStatusItem(
            toolType="tts",
            label="多厂商语音合成（TTS）",
            activeEngine=f"{activeTts.displayName} · {activeTts.voice}" if activeTts else "离线语音包兜底",
            ready=True,
            modeHint="支持账号级独立绑定不同语音厂商",
        ),
        ToolStackStatusItem(
            toolType="video",
            label="AI 视频生成大模型",
            activeEngine=f"{activeVid.displayName} · {activeVid.model}" if activeVid else "未配置（实拍分桶混剪可用）",
            ready=bool(activeVid),
            modeHint="配置后可直接文生/图生镜头入 5 桶",
        ),
        ToolStackStatusItem(
            toolType="asr",
            label="参考爆款语音转写（ASR）",
            activeEngine=f"{asrOv.activeDisplayName} · {asrOv.activeModel}",
            ready=asrOv.ready,
            modeHint="支持独立配 Key 或自动复用 AI 中心密钥",
        ),
        ToolStackStatusItem(
            toolType="characterSwap",
            label="视频换人与主播复刻",
            activeEngine=f"{swapOv['activeDisplayName']} · {swapOv['activeModel']}",
            ready=True,
            modeHint="内置免 Key 本地主播复刻与 ComfyUI/百炼/可灵扩展",
        ),
        ToolStackStatusItem(
            toolType="search",
            label="AI 联网爆品与痛点搜索",
            activeEngine=searchOv["activeDisplayName"],
            ready=bool(searchOv.get("ready")),
            modeHint="配博查/Tavily Key 联网搜索，未配时支持公开语料离线统计",
        ),
        ToolStackStatusItem(
            toolType="customTools",
            label="自定义外部工具 / Webhook",
            activeEngine=f"已启用 {len(customEnabled)} 个自定义工具",
            ready=len(customEnabled) > 0,
            modeHint="支持自由添加飞书/钉钉/n8n/自建 HTTP API 并暴露给 MCP",
        ),
    ]

    if any(c.status == "error" for c in checks):
        overall = "actionRequired"
    elif any(c.status == "warn" for c in checks):
        overall = "degraded"
    else:
        overall = "healthy"

    # 补充滤镜摘要到 ffmpeg 详情
    if ffOk and ffCaps:
        checks[0].detail = f"{ffVer}（x264={ffCaps.get('libx264', True)} / 字幕走 Pillow 无依赖渲染）"

    return EnvironmentDiagnosticsResponse(
        overallStatus=overall,
        offlineOnlyMode=sysCfg.featureFlags.enableOfflineOnlyMode,
        checkedAt=_utcNow().isoformat(),
        checks=checks,
        toolStack=toolStack,
        diskFreeGb=freeGb,
        customToolsEnabledCount=len(customEnabled),
    )


# ===================== 5. 脱敏配置导出 / 导入 =====================


def exportSafeConfigBundle(db: Session) -> ConfigExportBundle:
    """导出脱敏配置 JSON 清单（绝不含任何明文 API Key 或敏感 Header）"""
    from app.providers.characterSwapProvider import listCharacterSwapProviders
    from app.providers.llmProvider import resolveActiveLlmConfig
    from app.providers.searchProvider import listSearchProviders
    from app.providers.ttsProvider import resolveTtsProviderConfig
    from app.providers.videoProvider import resolveActiveVideoProvider

    sysCfg = getSystemToolSettings(db)
    activeLlm = resolveActiveLlmConfig(db=db)
    activeTts = resolveTtsProviderConfig(db=db)
    activeVid = resolveActiveVideoProvider(db=db)
    asrOv = listAsrHubProviders(db)
    swapOv = listCharacterSwapProviders(db)
    searchOv = listSearchProviders(db)
    customTools = listCustomTools(db)

    return ConfigExportBundle(
        exportedAt=_utcNow().isoformat(),
        systemSettings=sysCfg,
        activeProviders={
            "llm": {"providerId": activeLlm.providerId if activeLlm else "local", "model": activeLlm.model if activeLlm else "local"},
            "tts": {"providerId": activeTts.providerId if activeTts else "edgeTts", "model": activeTts.model if activeTts else "", "voice": activeTts.voice if activeTts else ""},
            "video": {"providerId": activeVid.providerId if activeVid else "", "model": activeVid.model if activeVid else ""},
            "asr": {"providerId": asrOv.activeProviderId, "model": asrOv.activeModel},
            "characterSwap": {"providerId": swapOv.get("activeProviderId"), "model": swapOv.get("activeModel")},
            "search": {"providerId": searchOv.get("activeProviderId")},
        },
        customTools=[
            {
                "toolKey": t.toolKey,
                "name": t.name,
                "category": t.category,
                "description": t.description,
                "method": t.method,
                "endpointUrl": t.endpointUrl,
                "headersJson": {
                    k: ("" if "****" in v else v)
                    for k, v in t.maskedHeaders.items()
                },
                "payloadTemplate": t.payloadTemplate,
                "triggerEvents": t.triggerEvents,
                "timeoutSec": t.timeoutSec,
                "exposeToMcp": t.exposeToMcp,
                "enabled": t.enabled,
            }
            for t in customTools
        ],
    )


def importSafeConfigBundle(db: Session, req: ConfigImportRequest) -> ConfigImportResponse:
    """从脱敏配置 JSON 恢复系统参数与自定义工具模板（不覆盖已有明文密钥）"""
    bundle = req.bundle or {}
    notes: list[str] = []
    updatedSys = False
    importedTools = 0
    skippedTools = 0

    rawSys = bundle.get("systemSettings")
    if isinstance(rawSys, dict):
        updatePayload = SystemToolSettingUpdateRequest.model_validate(
            {k: v for k, v in rawSys.items() if k != "updatedAt"}
        )
        updateSystemToolSettings(db, updatePayload)
        updatedSys = True
        notes.append("已导入系统运行参数、媒体工具链配置与模块开关")

    rawTools = bundle.get("customTools")
    if isinstance(rawTools, list):
        for item in rawTools:
            if not isinstance(item, dict) or not item.get("endpointUrl") or not item.get("name"):
                skippedTools += 1
                continue
            toolKey = str(item.get("toolKey") or "").strip()
            existed = (
                db.scalar(select(CustomToolConfig).where(CustomToolConfig.toolKey == toolKey))
                if toolKey
                else None
            )
            if existed and not req.overwriteExistingTools:
                skippedTools += 1
                continue
            if existed and req.overwriteExistingTools:
                updateCustomTool(
                    db,
                    existed.id,
                    CustomToolUpdateRequest(
                        name=item.get("name"),
                        category=item.get("category", "webhook"),
                        description=item.get("description", ""),
                        method=item.get("method", "POST"),
                        endpointUrl=item.get("endpointUrl"),
                        headersJson=item.get("headersJson") or {},
                        payloadTemplate=item.get("payloadTemplate", ""),
                        triggerEvents=item.get("triggerEvents") or ["manual"],
                        timeoutSec=int(item.get("timeoutSec", 12)),
                        exposeToMcp=bool(item.get("exposeToMcp", True)),
                        enabled=bool(item.get("enabled", True)),
                    ),
                )
                importedTools += 1
            else:
                createCustomTool(
                    db,
                    CustomToolCreateRequest(
                        name=item["name"],
                        toolKey=toolKey,
                        category=item.get("category", "webhook"),
                        description=item.get("description", ""),
                        method=item.get("method", "POST"),
                        endpointUrl=item["endpointUrl"],
                        headersJson=item.get("headersJson") or {},
                        payloadTemplate=item.get("payloadTemplate", ""),
                        triggerEvents=item.get("triggerEvents") or ["manual"],
                        timeoutSec=int(item.get("timeoutSec", 12)),
                        exposeToMcp=bool(item.get("exposeToMcp", True)),
                        enabled=bool(item.get("enabled", True)),
                    ),
                )
                importedTools += 1

    notes.append("出于安全保护，API Key 与敏感 Token 不会随配置包导入，请在各厂商卡片中按需补充。")
    return ConfigImportResponse(
        ok=True,
        updatedSystemSettings=updatedSys,
        importedCustomTools=importedTools,
        skippedCustomTools=skippedTools,
        notes=notes,
    )
