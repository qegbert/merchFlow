"""多厂商语音合成中心（TTS Hub）API 路由

同时兼容 V1 `/api/tts/config` 接口，并扩展多厂商统一管理 `/api/tts/hub/*`：
支持小米 MiMo-TTS、OpenAI TTS、硅基流动 CosyVoice、MiniMax 语音、免费 Edge-TTS 与自定义兼容接口。
"""

from pathlib import Path
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import getDb
from app.models.entities import TtsProviderConfig
from app.models.schemas import (
    TtsConfigResponse,
    TtsConfigSaveRequest,
    TtsPreviewRequest,
    TtsPreviewResponse,
)
from app.models.v2Schemas import (
    TtsHubOverviewResponse,
    TtsHubPreviewRequest,
    TtsHubProviderItem,
    TtsHubProviderSaveRequest,
)
from app.providers.llmProvider import maskApiKey
from app.providers.ttsProvider import (
    AVAILABLE_VOICES,
    MIMO_PRESET_VOICES,
    MIMO_TTS_MODELS,
    ResolvedTtsProviderConfig,
    TTS_PROVIDER_PRESETS,
    getTtsPresetOrRaise,
    resolveTtsProviderConfig,
    synthesizeProviderPreview,
)

router = APIRouter(prefix="/tts", tags=["多厂商语音合成中心 (TTS Hub)"])


def _getOrCreateRow(db: Session, providerId: str) -> TtsProviderConfig:
    """获取或初始化指定语音厂商的配置记录"""
    preset = getTtsPresetOrRaise(providerId)
    row = db.get(TtsProviderConfig, providerId)
    if row is None:
        row = TtsProviderConfig(
            providerId=providerId,
            apiBase=preset["defaultBaseUrl"],
            model=preset["defaultModel"],
            voice=preset["defaultVoice"],
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _buildHubOverview(db: Session) -> TtsHubOverviewResponse:
    """构造全部语音厂商脱敏状态与当前全局激活厂商"""
    rows = {r.providerId: r for r in db.scalars(select(TtsProviderConfig)).all()}
    activeCfg = resolveTtsProviderConfig(None, db=db)

    items: list[TtsHubProviderItem] = []
    for preset in TTS_PROVIDER_PRESETS:
        pid = preset["providerId"]
        row = rows.get(pid)
        key = row.apiKey.strip() if row else ""
        if pid == "mimo" and not key:
            key = settings.mimoApiKey.strip()
        sampleExists = bool(row and row.voiceCloneSamplePath and Path(row.voiceCloneSamplePath).exists())
        items.append(
            TtsHubProviderItem(
                providerId=pid,
                displayName=preset["displayName"],
                region=preset["region"],
                protocol=preset["protocol"],
                requiresApiKey=preset["requiresApiKey"],
                supportsVoiceDesign=preset["supportsVoiceDesign"],
                supportsVoiceClone=preset["supportsVoiceClone"],
                defaultBaseUrl=preset["defaultBaseUrl"],
                defaultModel=preset["defaultModel"],
                models=preset["models"],
                defaultVoice=preset["defaultVoice"],
                voices=preset["voices"],
                keyPlaceholder=preset["keyPlaceholder"],
                docHint=preset["docHint"],
                hasApiKey=(not preset["requiresApiKey"]) or bool(key),
                maskedApiKey=maskApiKey(key) if key else ("免 Key" if not preset["requiresApiKey"] else ""),
                configuredBaseUrl=(row.apiBase if row and row.apiBase else preset["defaultBaseUrl"]),
                configuredModel=(row.model if row and row.model else preset["defaultModel"]),
                configuredVoice=(row.voice if row and row.voice else preset["defaultVoice"]),
                voiceDesignPrompt=(
                    row.voiceDesignPrompt
                    if row and row.voiceDesignPrompt
                    else "热情有感染力的年轻女性电商带货主播，语速轻快、情绪饱满、咬字清晰"
                ),
                voiceCloneSampleName=(row.voiceCloneSampleName if (row and sampleExists) else ""),
                hasVoiceCloneSample=sampleExists,
                optimizeTextPreview=bool(row.optimizeTextPreview) if row else False,
                audioFormat=(row.audioFormat if row and row.audioFormat else "wav"),
                isActive=bool(activeCfg and activeCfg.providerId == pid),
            )
        )

    return TtsHubOverviewResponse(
        activeProviderId=activeCfg.providerId if activeCfg else "edgeTts",
        activeDisplayName=activeCfg.displayName if activeCfg else "微软 Edge-TTS（免 Key）",
        activeModel=activeCfg.model if activeCfg else "edge-neural",
        activeVoice=activeCfg.voice if activeCfg else "zh-CN-XiaoxiaoNeural",
        providers=items,
    )


# ===================== V2 多厂商统一语音中心接口 =====================


@router.get("/hub/providers", response_model=TtsHubOverviewResponse)
def listTtsHubProviders(db: Session = Depends(getDb)) -> TtsHubOverviewResponse:
    """获取全部内置主流语音合成厂商列表及脱敏配置状态"""
    return _buildHubOverview(db)


@router.put("/hub/config", response_model=TtsHubOverviewResponse)
def saveTtsHubProvider(
    req: TtsHubProviderSaveRequest,
    db: Session = Depends(getDb),
) -> TtsHubOverviewResponse:
    """保存并启用任意语音合成厂商（MiMo / OpenAI / 硅基流动 / MiniMax / Edge / 自定义）"""
    try:
        preset = getTtsPresetOrRaise(req.providerId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = _getOrCreateRow(db, req.providerId)
    incomingKey = req.apiKey.strip()
    if incomingKey:
        row.apiKey = incomingKey

    if preset["requiresApiKey"] and not row.apiKey.strip():
        if not (req.providerId == "mimo" and settings.mimoApiKey.strip()):
            raise HTTPException(status_code=400, detail=f"请先填写 {preset['displayName']} 的 API Key")

    if req.apiBase and req.apiBase.strip():
        row.apiBase = req.apiBase.strip()
    if req.model and req.model.strip():
        row.model = req.model.strip()
    if req.voice and req.voice.strip():
        row.voice = req.voice.strip()
    if req.voiceDesignPrompt is not None and req.voiceDesignPrompt.strip():
        row.voiceDesignPrompt = req.voiceDesignPrompt.strip()
    row.optimizeTextPreview = 1 if req.optimizeTextPreview else 0
    row.audioFormat = req.audioFormat

    if req.activate:
        db.execute(update(TtsProviderConfig).values(isActive=0))
        row.isActive = 1

    db.commit()
    return _buildHubOverview(db)


@router.post("/hub/activate/{providerId}", response_model=TtsHubOverviewResponse)
def activateTtsHubProvider(providerId: str, db: Session = Depends(getDb)) -> TtsHubOverviewResponse:
    """一键切换全局默认语音合成厂商"""
    try:
        preset = getTtsPresetOrRaise(providerId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = _getOrCreateRow(db, providerId)
    if preset["requiresApiKey"] and not row.apiKey.strip():
        if not (providerId == "mimo" and settings.mimoApiKey.strip()):
            raise HTTPException(status_code=400, detail=f"请先为 {preset['displayName']} 配置 API Key 再启用")

    db.execute(update(TtsProviderConfig).values(isActive=0))
    row.isActive = 1
    db.commit()
    return _buildHubOverview(db)


@router.delete("/hub/config/{providerId}", response_model=TtsHubOverviewResponse)
def clearTtsHubProviderKey(providerId: str, db: Session = Depends(getDb)) -> TtsHubOverviewResponse:
    """清除指定语音厂商保存的 API Key"""
    row = db.get(TtsProviderConfig, providerId)
    if row:
        row.apiKey = ""
        row.isActive = 0
        db.commit()
    return _buildHubOverview(db)


@router.post("/hub/preview", response_model=TtsPreviewResponse)
async def previewTtsHubProvider(
    req: TtsHubPreviewRequest,
    db: Session = Depends(getDb),
) -> TtsPreviewResponse:
    """实时试听任意语音合成厂商的指定模型与音色"""
    try:
        preset = getTtsPresetOrRaise(req.providerId)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = _getOrCreateRow(db, req.providerId)
    key = req.apiKey.strip() or row.apiKey.strip()
    if req.providerId == "mimo" and not key:
        key = settings.mimoApiKey.strip()
    if preset["requiresApiKey"] and not key:
        raise HTTPException(status_code=400, detail=f"请先填写 {preset['displayName']} 的 API Key 后再试听")

    cfg = ResolvedTtsProviderConfig(
        providerId=req.providerId,
        displayName=preset["displayName"],
        protocol=preset["protocol"],
        apiKey=key,
        apiBase=(req.apiBase or row.apiBase or preset["defaultBaseUrl"]).strip(),
        model=(req.model or row.model or preset["defaultModel"]).strip(),
        voice=(req.voice or row.voice or preset["defaultVoice"]).strip(),
        voiceDesignPrompt=(req.voiceDesignPrompt or row.voiceDesignPrompt),
        voiceCloneSamplePath=row.voiceCloneSamplePath or "",
        optimizeTextPreview=req.optimizeTextPreview,
        audioFormat=row.audioFormat or "wav",
    )
    res = await synthesizeProviderPreview(
        text=req.text,
        cfg=cfg,
        overrideModel=cfg.model,
        overrideVoice=cfg.voice,
        overrideDesignPrompt=cfg.voiceDesignPrompt,
        overrideOptimize=cfg.optimizeTextPreview,
    )
    return TtsPreviewResponse(**res)


# ===================== V1 兼容路由（确保既有调用与单测无损） =====================


def _buildLegacyMimoResponse(db: Session) -> TtsConfigResponse:
    row = _getOrCreateRow(db, "mimo")
    effectiveKey = row.apiKey.strip() or settings.mimoApiKey.strip()
    sampleExists = bool(row.voiceCloneSamplePath and Path(row.voiceCloneSamplePath).exists())
    return TtsConfigResponse(
        providerId="mimo",
        hasApiKey=bool(effectiveKey),
        maskedApiKey=maskApiKey(effectiveKey),
        apiBase=row.apiBase or settings.mimoApiBase,
        model=row.model or "mimo-v2.5-tts",
        voice=row.voice or "冰糖",
        voiceDesignPrompt=row.voiceDesignPrompt,
        voiceCloneSampleName=row.voiceCloneSampleName if sampleExists else "",
        hasVoiceCloneSample=sampleExists,
        optimizeTextPreview=bool(row.optimizeTextPreview),
        audioFormat=row.audioFormat or "wav",
        mimoModels=MIMO_TTS_MODELS,
        mimoVoices=MIMO_PRESET_VOICES,
        edgeVoices=AVAILABLE_VOICES,
    )


@router.get("/config", response_model=TtsConfigResponse)
def getTtsConfig(db: Session = Depends(getDb)) -> TtsConfigResponse:
    return _buildLegacyMimoResponse(db)


@router.put("/config", response_model=TtsConfigResponse)
def saveTtsConfig(req: TtsConfigSaveRequest, db: Session = Depends(getDb)) -> TtsConfigResponse:
    saveTtsHubProvider(
        TtsHubProviderSaveRequest(
            providerId="mimo",
            apiKey=req.apiKey,
            apiBase=req.apiBase,
            model=req.model,
            voice=req.voice,
            voiceDesignPrompt=req.voiceDesignPrompt,
            optimizeTextPreview=req.optimizeTextPreview,
            audioFormat=req.audioFormat,
            activate=True,
        ),
        db=db,
    )
    return _buildLegacyMimoResponse(db)


@router.delete("/config/key", response_model=TtsConfigResponse)
def clearTtsApiKey(db: Session = Depends(getDb)) -> TtsConfigResponse:
    clearTtsHubProviderKey("mimo", db=db)
    return _buildLegacyMimoResponse(db)


@router.post("/voiceCloneSample", response_model=TtsConfigResponse)
async def uploadVoiceCloneSample(
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> TtsConfigResponse:
    """上传用于声音克隆（如 MiMo voiceclone）的 MP3/WAV 人声样本文件"""
    originalName = file.filename or "sample.wav"
    ext = Path(originalName).suffix.lower()
    if ext not in {".mp3", ".wav"}:
        raise HTTPException(status_code=400, detail="声音克隆仅支持上传 .mp3 或 .wav 格式音频样本")

    rawBytes = await file.read()
    if not rawBytes:
        raise HTTPException(status_code=400, detail="音频样本不能为空")

    settings.ensureDirectories()
    sampleDir = settings.mediaDir / "voiceSamples"
    sampleDir.mkdir(parents=True, exist_ok=True)
    stored = sampleDir / f"clone_{uuid.uuid4().hex[:8]}{ext}"
    stored.write_bytes(rawBytes)

    row = _getOrCreateRow(db, "mimo")
    if row.voiceCloneSamplePath and Path(row.voiceCloneSamplePath).exists():
        Path(row.voiceCloneSamplePath).unlink(missing_ok=True)
    row.voiceCloneSamplePath = str(stored)
    row.voiceCloneSampleName = originalName
    db.commit()
    return _buildLegacyMimoResponse(db)


@router.post("/preview", response_model=TtsPreviewResponse)
async def previewMimoTts(
    req: TtsPreviewRequest,
    db: Session = Depends(getDb),
) -> TtsPreviewResponse:
    return await previewTtsHubProvider(
        TtsHubPreviewRequest(
            providerId="mimo",
            text=req.text,
            apiKey=req.apiKey,
            model=req.model,
            voice=req.voice,
            voiceDesignPrompt=req.voiceDesignPrompt,
            optimizeTextPreview=bool(req.optimizeTextPreview),
        ),
        db=db,
    )
