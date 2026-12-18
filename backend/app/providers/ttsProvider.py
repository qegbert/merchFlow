"""多厂商可插拔语音合成中心（TTS Hub）

内置 6 大主流语音合成厂商预设（用户只需选厂商填 API Key 即用，也可自由按账号绑定不同语音厂商）：
1. mimo           ：小米 MiMo-TTS（预置音色 / 音色设计 voicedesign / 声音克隆 voiceclone）
2. openaiTts      ：OpenAI TTS（标准 /v1/audio/speech）
3. siliconflowTts ：硅基流动 SiliconFlow（CosyVoice2 / IndexTTS 等 OpenAI 兼容端点）
4. minimaxTts     ：MiniMax 海螺语音（/v1/t2a_v2，高拟真中文带货人声）
5. edgeTts        ：微软 Edge-TTS（免 Key 免费默认兜底）
6. customTts      ：自定义 OpenAI /v1/audio/speech 兼容接口（适配本地 GPT-SoVITS / Fish Speech）
"""

import asyncio
import base64
from dataclasses import dataclass
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import time
import uuid
import wave

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import TtsProviderConfig


# 小米 MiMo-TTS 模型与预置音色（兼容旧版导出）
MIMO_TTS_MODELS: list[dict] = [
    {
        "id": "mimo-v2.5-tts",
        "name": "MiMo 预置音色 (mimo-v2.5-tts)",
        "description": "官方精选预置人声（冰糖/茉莉/苏打/白桦等），开箱即用。",
    },
    {
        "id": "mimo-v2.5-tts-voicedesign",
        "name": "MiMo 音色设计 (mimo-v2.5-tts-voicedesign)",
        "description": "用一句话描述想要的主播人设声音，无需录音样本。",
    },
    {
        "id": "mimo-v2.5-tts-voiceclone",
        "name": "MiMo 声音克隆 (mimo-v2.5-tts-voiceclone)",
        "description": "上传 MP3/WAV 人声样本即可克隆专属带货主播声音。",
    },
]

MIMO_PRESET_VOICES: list[dict] = [
    {"id": "冰糖", "label": "冰糖（甜美活力女声）", "style": "种草安利"},
    {"id": "茉莉", "label": "茉莉（温婉知性女声）", "style": "居家好物"},
    {"id": "苏打", "label": "苏打（清爽元气青年）", "style": "爆款快节奏"},
    {"id": "白桦", "label": "白桦（沉稳专业男声）", "style": "硬核测评"},
    {"id": "mimo_default", "label": "MiMo 默认音色", "style": "通用口播"},
    {"id": "Mia", "label": "Mia（英文/跨境女声）", "style": "跨境带货"},
    {"id": "Chloe", "label": "Chloe（英文时尚女声）", "style": "美妆服饰"},
    {"id": "Milo", "label": "Milo（英文亲和男声）", "style": "跨境好物"},
    {"id": "Dean", "label": "Dean（英文沉稳男声）", "style": "数码测评"},
]

AVAILABLE_VOICES: list[dict] = [
    {"id": "zh-CN-XiaoxiaoNeural", "label": "晓晓（热情带货女声）", "style": "高转化口播"},
    {"id": "zh-CN-YunxiNeural", "label": "云希（阳光种草男声）", "style": "好物安利"},
    {"id": "zh-CN-XiaoyiNeural", "label": "晓伊（亲切闺蜜女声）", "style": "生活分享"},
    {"id": "zh-CN-YunjianNeural", "label": "云健（沉稳测评男声）", "style": "硬核对比"},
]

MIMO_VOICE_IDS = {item["id"] for item in MIMO_PRESET_VOICES}

# 多厂商语音合成中心（TTS Hub）统一预设目录
TTS_PROVIDER_PRESETS: list[dict] = [
    {
        "providerId": "mimo",
        "displayName": "小米 MiMo-TTS",
        "region": "国内主流",
        "protocol": "mimoChatAudio",
        "requiresApiKey": True,
        "supportsVoiceDesign": True,
        "supportsVoiceClone": True,
        "defaultBaseUrl": "https://api.xiaomimimo.com/v1/chat/completions",
        "defaultModel": "mimo-v2.5-tts",
        "models": MIMO_TTS_MODELS,
        "defaultVoice": "冰糖",
        "voices": MIMO_PRESET_VOICES,
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "支持预置音色、自然语言音色设计（voicedesign）与声音克隆（voiceclone）。",
    },
    {
        "providerId": "openaiTts",
        "displayName": "OpenAI TTS",
        "region": "国际主流",
        "protocol": "openaiSpeech",
        "requiresApiKey": True,
        "supportsVoiceDesign": False,
        "supportsVoiceClone": False,
        "defaultBaseUrl": "https://api.openai.com/v1/audio/speech",
        "defaultModel": "gpt-4o-mini-tts",
        "models": [
            {"id": "gpt-4o-mini-tts", "name": "GPT-4o Mini TTS", "description": "高表现力可控口播合成"},
            {"id": "tts-1", "name": "TTS-1（低延迟）", "description": "实时响应快、成本更低"},
            {"id": "tts-1-hd", "name": "TTS-1 HD（高清）", "description": "更高音质适合精细成片"},
        ],
        "defaultVoice": "coral",
        "voices": [
            {"id": "coral", "label": "Coral（自然活力女声）", "style": "带货种草"},
            {"id": "nova", "label": "Nova（明亮亲和女声）", "style": "通用口播"},
            {"id": "alloy", "label": "Alloy（中性平衡）", "style": "评测讲解"},
            {"id": "echo", "label": "Echo（磁性男声）", "style": "数码好物"},
            {"id": "shimmer", "label": "Shimmer（轻柔女声）", "style": "美妆家居"},
            {"id": "onyx", "label": "Onyx（沉稳低音男声）", "style": "权威对比"},
        ],
        "keyPlaceholder": "sk-proj-xxxxxxxxxxxxxxxx",
        "docHint": "使用 OpenAI 官方 /v1/audio/speech 标准接口，填 Key 即用。",
    },
    {
        "providerId": "siliconflowTts",
        "displayName": "硅基流动 CosyVoice",
        "region": "国内聚合",
        "protocol": "openaiSpeech",
        "requiresApiKey": True,
        "supportsVoiceDesign": False,
        "supportsVoiceClone": False,
        "defaultBaseUrl": "https://api.siliconflow.cn/v1/audio/speech",
        "defaultModel": "FunAudioLLM/CosyVoice2-0.5B",
        "models": [
            {
                "id": "FunAudioLLM/CosyVoice2-0.5B",
                "name": "CosyVoice2-0.5B",
                "description": "阿里开源高质量中文带货语音，极低成本",
            },
            {
                "id": "IndexTeam/IndexTTS-2",
                "name": "IndexTTS-2",
                "description": "强情感表现力中文口播模型",
            },
        ],
        "defaultVoice": "FunAudioLLM/CosyVoice2-0.5B:alex",
        "voices": [
            {"id": "FunAudioLLM/CosyVoice2-0.5B:anna", "label": "Anna（活泼女声）", "style": "好物安利"},
            {"id": "FunAudioLLM/CosyVoice2-0.5B:bella", "label": "Bella（甜美带货）", "style": "日用百货"},
            {"id": "FunAudioLLM/CosyVoice2-0.5B:alex", "label": "Alex（阳光男声）", "style": "实测测评"},
            {"id": "FunAudioLLM/CosyVoice2-0.5B:benjamin", "label": "Benjamin（沉稳男声）", "style": "避坑指南"},
        ],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "填入硅基流动 API Key，直连 CosyVoice2 等高性价比中文语音模型。",
    },
    {
        "providerId": "minimaxTts",
        "displayName": "MiniMax 海螺语音",
        "region": "国内主流",
        "protocol": "minimaxT2a",
        "requiresApiKey": True,
        "supportsVoiceDesign": False,
        "supportsVoiceClone": False,
        "defaultBaseUrl": "https://api.minimaxi.com/v1/t2a_v2",
        "defaultModel": "speech-02-turbo",
        "models": [
            {"id": "speech-02-turbo", "name": "Speech-02 Turbo", "description": "高拟真带货情绪，响应快"},
            {"id": "speech-02-hd", "name": "Speech-02 HD", "description": "棚拍级超清语音质感"},
        ],
        "defaultVoice": "female-shaonv",
        "voices": [
            {"id": "female-shaonv", "label": "元气少女（高频带货）", "style": "热卖爆款"},
            {"id": "female-yujie", "label": "知性御姐（品质安利）", "style": "护肤居家"},
            {"id": "male-qn-qingse", "label": "阳光青年（测评种草）", "style": "数码百货"},
            {"id": "presenter_male", "label": "专业主播男声", "style": "硬核实测"},
        ],
        "keyPlaceholder": "eyJhbGciOi...",
        "docHint": "填入 MiniMax 开放平台 API Key，支持原生 T2A v2 超拟真中文带货人声。",
    },
    {
        "providerId": "edgeTts",
        "displayName": "微软 Edge-TTS（免 Key）",
        "region": "免费默认",
        "protocol": "edgeTts",
        "requiresApiKey": False,
        "supportsVoiceDesign": False,
        "supportsVoiceClone": False,
        "defaultBaseUrl": "edge-tts://builtin",
        "defaultModel": "edge-neural",
        "models": [{"id": "edge-neural", "name": "Edge Neural TTS", "description": "免 API Key 免费中文神经网络语音"}],
        "defaultVoice": "zh-CN-XiaoxiaoNeural",
        "voices": AVAILABLE_VOICES,
        "keyPlaceholder": "无需填写 API Key",
        "docHint": "开箱免费使用，无需注册账号；若网络受限将自动兜底。",
    },
    {
        "providerId": "customTts",
        "displayName": "自定义 / 本地 GPT-SoVITS",
        "region": "自部署兼容",
        "protocol": "openaiSpeech",
        "requiresApiKey": False,
        "supportsVoiceDesign": False,
        "supportsVoiceClone": False,
        "defaultBaseUrl": "http://127.0.0.1:9880/v1/audio/speech",
        "defaultModel": "tts-1",
        "models": [{"id": "tts-1", "name": "OpenAI Speech 兼容模型", "description": "适配本地 GPT-SoVITS / Fish Speech / OneAPI"}],
        "defaultVoice": "default",
        "voices": [{"id": "default", "label": "自定义默认音色", "style": "本地/中转"}],
        "keyPlaceholder": "可选（本地部署可留空）",
        "docHint": "兼容任何实现 OpenAI /v1/audio/speech 协议的本地克隆或中转语音服务。",
    },
]

TTS_PRESET_MAP: dict[str, dict] = {item["providerId"]: item for item in TTS_PROVIDER_PRESETS}


@dataclass
class ResolvedTtsProviderConfig:
    """解析后的统一语音厂商调用配置"""

    providerId: str
    displayName: str
    protocol: str
    apiKey: str
    apiBase: str
    model: str
    voice: str
    voiceDesignPrompt: str
    voiceCloneSamplePath: str
    optimizeTextPreview: bool
    audioFormat: str


# 保持向后兼容别名
ResolvedMimoConfig = ResolvedTtsProviderConfig


@dataclass
class SynthesizedAudioResult:
    """分镜音频合成与时长对齐结果"""

    voiceTrackPath: Path
    sceneDurations: list[float]
    providerUsed: str
    voiceName: str


def getTtsPresetOrRaise(providerId: str) -> dict:
    """按 ID 获取语音厂商预设"""
    if providerId not in TTS_PRESET_MAP:
        raise ValueError(f"不支持的语音合成厂商: {providerId}")
    return TTS_PRESET_MAP[providerId]


def resolveTtsProviderConfig(
    providerId: str | None = None,
    db: Session | None = None,
) -> ResolvedTtsProviderConfig | None:
    """解析指定或当前激活的语音厂商配置

    - 指定 providerId 时直接查找该厂商配置（若需 Key 且未配置则返回 None）
    - 未指定 providerId 时优先返回数据库激活厂商，其次检查已配置 Key 的 MiMo，最后回退 Edge-TTS
    """
    ownSession = db is None
    session = db if db is not None else SessionLocal()
    try:
        if providerId:
            preset = TTS_PRESET_MAP.get(providerId)
            if not preset:
                return None
            row = session.get(TtsProviderConfig, providerId)
            key = (row.apiKey.strip() if row else "")
            if providerId == "mimo" and not key:
                key = settings.mimoApiKey.strip()
            if preset["requiresApiKey"] and not key:
                return None
            return ResolvedTtsProviderConfig(
                providerId=providerId,
                displayName=preset["displayName"],
                protocol=preset["protocol"],
                apiKey=key,
                apiBase=(row.apiBase if row and row.apiBase else preset["defaultBaseUrl"]).strip(),
                model=(row.model if row and row.model else preset["defaultModel"]).strip(),
                voice=(row.voice if row and row.voice else preset["defaultVoice"]).strip(),
                voiceDesignPrompt=(
                    row.voiceDesignPrompt
                    if row and row.voiceDesignPrompt
                    else "热情有感染力的年轻女性电商带货主播，语速轻快、情绪饱满、咬字清晰"
                ),
                voiceCloneSamplePath=(row.voiceCloneSamplePath if row else ""),
                optimizeTextPreview=bool(row.optimizeTextPreview) if row else False,
                audioFormat=(row.audioFormat if row and row.audioFormat else "wav"),
            )

        # 查找当前激活厂商
        activeRow = session.scalars(
            select(TtsProviderConfig).where(TtsProviderConfig.isActive == 1).limit(1)
        ).first()
        if activeRow and activeRow.providerId in TTS_PRESET_MAP:
            resolved = resolveTtsProviderConfig(activeRow.providerId, db=session)
            if resolved:
                return resolved

        # 若无显式激活记录但存在已填 Key 的厂商（优先 mimo），自动激活使用
        allRows = list(session.scalars(select(TtsProviderConfig)).all())
        for row in allRows:
            if row.apiKey.strip() and row.providerId in TTS_PRESET_MAP:
                resolved = resolveTtsProviderConfig(row.providerId, db=session)
                if resolved:
                    return resolved
    finally:
        if ownSession:
            session.close()

    # 环境变量 MiMo 兜底
    if settings.mimoApiKey.strip():
        return resolveTtsProviderConfig("mimo")
    return resolveTtsProviderConfig("edgeTts")


def resolveMimoTtsConfig(db: Session | None = None) -> ResolvedTtsProviderConfig | None:
    """兼容旧调用：解析小米 MiMo-TTS 配置"""
    return resolveTtsProviderConfig("mimo", db=db)


def buildMimoTtsPayload(
    text: str,
    model: str,
    voice: str = "冰糖",
    voiceDesignPrompt: str = "",
    voiceCloneSamplePath: str = "",
    optimizeTextPreview: bool = False,
    audioFormat: str = "wav",
) -> dict:
    """严格按小米 MiMo-TTS v2.5 OpenAI 兼容规范构造请求体"""
    audioObj: dict = {"format": audioFormat}
    messages: list[dict] = []

    if model == "mimo-v2.5-tts-voicedesign":
        designText = voiceDesignPrompt.strip() or "热情有感染力的年轻女性电商带货主播，语速轻快、情绪饱满、咬字清晰"
        messages.append({"role": "user", "content": designText})
        if text.strip():
            messages.append({"role": "assistant", "content": text.strip()})
        if optimizeTextPreview:
            audioObj["optimize_text_preview"] = True
    elif model == "mimo-v2.5-tts-voiceclone":
        sampleFile = Path(voiceCloneSamplePath) if voiceCloneSamplePath else None
        if not sampleFile or not sampleFile.exists():
            raise ValueError("使用 mimo-v2.5-tts-voiceclone 必须先上传 MP3 或 WAV 人声样本文件")
        sampleB64 = base64.b64encode(sampleFile.read_bytes()).decode("ascii")
        messages.append({"role": "assistant", "content": text.strip()})
        audioObj["voice"] = sampleB64
    else:
        messages.append({"role": "assistant", "content": text.strip()})
        selectedVoice = voice if voice in MIMO_VOICE_IDS else "冰糖"
        audioObj["voice"] = selectedVoice

    return {
        "model": model,
        "messages": messages,
        "audio": audioObj,
        "stream": False,
    }


def _probeAudioDuration(audioPath: Path) -> float:
    """使用 ffprobe 精确读取音频实际时长（秒）"""
    ffprobePath = shutil.which(settings.ffprobeBin)
    if not ffprobePath or not audioPath.exists():
        return 0.0
    try:
        res = subprocess.run(
            [ffprobePath, "-v", "quiet", "-print_format", "json", "-show_format", str(audioPath)],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if res.returncode == 0 and res.stdout:
            return float(json.loads(res.stdout).get("format", {}).get("duration", 0.0))
    except Exception:
        pass
    return 0.0


def _writeOfflineVoiceSegment(outPath: Path, durationSec: float) -> None:
    """生成单段离线模拟口播包络 WAV（断网或单元测试兜底）"""
    sampleRate = 44100
    totalSamples = int(sampleRate * durationSec)
    frames = bytearray()
    for i in range(totalSamples):
        t = i / sampleRate
        phrasePhase = t % 1.25
        gate = 1.0 if phrasePhase < 0.88 else 0.04
        syllable = 0.5 + 0.5 * math.sin(2 * math.pi * 4.4 * t)
        val = (
            math.sin(2 * math.pi * (235.0 + 32.0 * math.sin(2 * math.pi * 1.8 * t)) * t) * 0.24
            + math.sin(2 * math.pi * 470.0 * t) * 0.07
        ) * gate * syllable
        sample = max(-32767, min(32767, int(val * 32767)))
        frames.extend(struct.pack("<h", sample))

    with wave.open(str(outPath), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sampleRate)
        wf.writeframes(bytes(frames))


def _concatAudioSegmentsToWav(segmentFiles: list[Path], targetDurations: list[float], outputWavPath: Path) -> None:
    """使用 FFmpeg 将各分镜音频精确按分镜时长对齐并拼接为统一 44.1kHz WAV"""
    inputs: list[str] = []
    filters: list[str] = []
    concatInputs = ""

    for idx, (segPath, dur) in enumerate(zip(segmentFiles, targetDurations)):
        inputs.extend(["-i", str(segPath)])
        filters.append(
            f"[{idx}:a]aformat=sample_fmts=s16:sample_rates=44100:channel_layouts=mono,"
            f"apad,atrim=0:{dur:.3f}[s{idx}]"
        )
        concatInputs += f"[s{idx}]"

    filters.append(f"{concatInputs}concat=n={len(segmentFiles)}:v=0:a=1[outa]")
    cmd = [settings.ffmpegBin, "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[outa]", str(outputWavPath)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise RuntimeError(f"音频分镜对齐拼接失败: {proc.stderr[-300:]}")


async def _callUnifiedProviderSegment(
    client: httpx.AsyncClient,
    cfg: ResolvedTtsProviderConfig,
    text: str,
    outBaseNoExt: Path,
    overrideModel: str | None = None,
    overrideVoice: str | None = None,
    overrideDesignPrompt: str | None = None,
    overrideOptimize: bool | None = None,
    speechRate: float = 1.08,
) -> tuple[Path, str | None]:
    """根据厂商协议执行单段音频合成并落盘，返回 (音频路径, 可选润色文本)"""
    usedModel = overrideModel or cfg.model
    usedVoice = overrideVoice or cfg.voice

    if cfg.protocol == "mimoChatAudio":
        ext = "mp3" if cfg.audioFormat == "mp3" else "wav"
        outPath = outBaseNoExt.with_suffix(f".{ext}")
        payload = buildMimoTtsPayload(
            text=text,
            model=usedModel,
            voice=usedVoice,
            voiceDesignPrompt=(
                overrideDesignPrompt if overrideDesignPrompt is not None else cfg.voiceDesignPrompt
            ),
            voiceCloneSamplePath=cfg.voiceCloneSamplePath,
            optimizeTextPreview=(
                overrideOptimize if overrideOptimize is not None else cfg.optimizeTextPreview
            ),
            audioFormat=cfg.audioFormat,
        )
        resp = await client.post(
            cfg.apiBase,
            headers={"Authorization": f"Bearer {cfg.apiKey}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        b64 = (msg.get("audio") or {}).get("data", "")
        if not b64:
            raise RuntimeError("MiMo-TTS 响应缺少 audio.data")
        outPath.write_bytes(base64.b64decode(b64))
        return outPath, msg.get("final_text_preview")

    if cfg.protocol == "openaiSpeech":
        fmt = "mp3" if cfg.audioFormat == "mp3" else "wav"
        outPath = outBaseNoExt.with_suffix(f".{fmt}")
        headers = {"Content-Type": "application/json"}
        if cfg.apiKey:
            headers["Authorization"] = f"Bearer {cfg.apiKey}"
        payload = {
            "model": usedModel,
            "input": text,
            "voice": usedVoice,
            "response_format": fmt,
            "speed": round(min(max(speechRate, 0.5), 2.0), 2),
        }
        resp = await client.post(cfg.apiBase, headers=headers, json=payload)
        resp.raise_for_status()
        if len(resp.content) < 256:
            raise RuntimeError("OpenAI Speech 兼容接口返回音频为空")
        outPath.write_bytes(resp.content)
        return outPath, None

    if cfg.protocol == "minimaxT2a":
        outPath = outBaseNoExt.with_suffix(".mp3")
        payload = {
            "model": usedModel,
            "text": text,
            "stream": False,
            "voice_setting": {
                "voice_id": usedVoice,
                "speed": round(min(max(speechRate, 0.6), 1.8), 2),
                "vol": 1.0,
                "pitch": 0,
            },
            "audio_setting": {"sample_rate": 32000, "bitrate": 128000, "format": "mp3"},
        }
        resp = await client.post(
            cfg.apiBase,
            headers={"Authorization": f"Bearer {cfg.apiKey}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        hexAudio = (resp.json().get("data") or {}).get("audio", "")
        if not hexAudio:
            raise RuntimeError("MiniMax T2A 响应未包含音频十六进制数据")
        outPath.write_bytes(bytes.fromhex(hexAudio))
        return outPath, None

    if cfg.protocol == "edgeTts":
        import edge_tts  # type: ignore

        outPath = outBaseNoExt.with_suffix(".mp3")
        ratePercent = int(round((speechRate - 1.0) * 100))
        safeVoice = usedVoice if usedVoice.startswith("zh-") else "zh-CN-XiaoxiaoNeural"
        comm = edge_tts.Communicate(text=text, voice=safeVoice, rate=f"{ratePercent:+d}%")
        await comm.save(str(outPath))
        if not outPath.exists() or outPath.stat().st_size < 256:
            raise RuntimeError("Edge-TTS 合成失败")
        return outPath, None

    raise ValueError(f"未知语音合成协议: {cfg.protocol}")


async def synthesizeProviderPreview(
    text: str,
    cfg: ResolvedTtsProviderConfig,
    overrideModel: str | None = None,
    overrideVoice: str | None = None,
    overrideDesignPrompt: str | None = None,
    overrideOptimize: bool | None = None,
) -> dict:
    """为前端语音中心实时试听任意厂商（MiMo / OpenAI / 硅基流动 / MiniMax / Edge / 自定义）"""
    settings.ensureDirectories()
    previewBase = settings.mediaDir / "previews" / f"preview_{cfg.providerId}_{uuid.uuid4().hex[:8]}"
    usedModel = overrideModel or cfg.model
    usedVoice = overrideVoice or cfg.voice
    start = time.perf_counter()

    try:
        timeoutSec = 8.0 if cfg.protocol == "edgeTts" else 25.0
        async with httpx.AsyncClient(timeout=timeoutSec) as client:
            outPath, finalPreview = await asyncio.wait_for(
                _callUnifiedProviderSegment(
                    client=client,
                    cfg=cfg,
                    text=text,
                    outBaseNoExt=previewBase,
                    overrideModel=usedModel,
                    overrideVoice=usedVoice,
                    overrideDesignPrompt=overrideDesignPrompt,
                    overrideOptimize=overrideOptimize,
                ),
                timeout=timeoutSec,
            )
        elapsedMs = int((time.perf_counter() - start) * 1000)
        duration = round(_probeAudioDuration(outPath), 2)
        return {
            "ok": True,
            "providerUsed": cfg.providerId,
            "modelUsed": usedModel,
            "voiceLabel": usedVoice,
            "audioUrl": f"/media/previews/{outPath.name}",
            "durationSec": duration,
            "latencyMs": elapsedMs,
            "finalTextPreview": finalPreview,
            "message": f"{cfg.displayName} 试听合成成功（{duration}s，耗时 {elapsedMs}ms）",
        }
    except httpx.HTTPStatusError as exc:
        elapsedMs = int((time.perf_counter() - start) * 1000)
        return {
            "ok": False,
            "providerUsed": cfg.providerId,
            "modelUsed": usedModel,
            "voiceLabel": usedVoice,
            "audioUrl": None,
            "durationSec": 0.0,
            "latencyMs": elapsedMs,
            "finalTextPreview": None,
            "message": f"{cfg.displayName} 返回 HTTP {exc.response.status_code}: {exc.response.text[:160]}",
        }
    except Exception as exc:
        elapsedMs = int((time.perf_counter() - start) * 1000)
        return {
            "ok": False,
            "providerUsed": cfg.providerId,
            "modelUsed": usedModel,
            "voiceLabel": usedVoice,
            "audioUrl": None,
            "durationSec": 0.0,
            "latencyMs": elapsedMs,
            "finalTextPreview": None,
            "message": f"{cfg.displayName} 试听失败: {exc}",
        }


# 兼容旧函数名
synthesizeMimoPreview = synthesizeProviderPreview


async def _trySynthesizeScenesWithConfig(
    narrations: list[str],
    fallbackDurations: list[float],
    workDir: Path,
    cfg: ResolvedTtsProviderConfig,
    overrideModel: str | None = None,
    overrideVoice: str | None = None,
    overrideDesignPrompt: str | None = None,
    speechRate: float = 1.08,
) -> tuple[list[Path], list[float]] | None:
    """并发合成全部分镜音频并返回真实时长对齐数组"""
    totalTimeout = 5.0 if cfg.protocol == "edgeTts" else 35.0
    effectiveModel = overrideModel or cfg.model
    if (
        cfg.providerId == "mimo"
        and effectiveModel == "mimo-v2.5-tts-voiceclone"
        and not (cfg.voiceCloneSamplePath and Path(cfg.voiceCloneSamplePath).exists())
    ):
        effectiveModel = "mimo-v2.5-tts"

    async def _one(client: httpx.AsyncClient, idx: int, text: str) -> tuple[Path, float]:
        segPath, _ = await _callUnifiedProviderSegment(
            client=client,
            cfg=cfg,
            text=text,
            outBaseNoExt=workDir / f"tts_{cfg.providerId}_{idx}",
            overrideModel=effectiveModel,
            overrideVoice=overrideVoice,
            overrideDesignPrompt=overrideDesignPrompt,
            speechRate=speechRate,
        )
        realDur = _probeAudioDuration(segPath)
        alignedDur = round(max(realDur + 0.42, 2.2), 2) if realDur > 0.3 else fallbackDurations[idx]
        return segPath, alignedDur

    try:
        async with httpx.AsyncClient(timeout=28.0) as client:
            results = await asyncio.wait_for(
                asyncio.gather(*[_one(client, idx, text) for idx, text in enumerate(narrations)]),
                timeout=totalTimeout,
            )
        return [r[0] for r in results], [r[1] for r in results]
    except Exception:
        return None


def _runAsyncSafely(coro):
    """在同步工作线程中安全执行异步协程"""
    try:
        return asyncio.run(coro)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()


def synthesizeScenesVoiceTrack(
    narrations: list[str],
    defaultDurations: list[float],
    workDir: Path,
    provider: str = "auto",
    voiceName: str = "冰糖",
    speechRate: float = 1.1,
    mimoModel: str | None = None,
    voiceDesignPrompt: str | None = None,
) -> SynthesizedAudioResult:
    """多厂商统一语音路由：按账号指定厂商或当前全局激活厂商合成音轨并对齐分镜时长"""
    workDir.mkdir(parents=True, exist_ok=True)
    voiceOut = workDir / "voice_aligned.wav"

    if provider != "offlineSynth":
        # 兼容旧名称 mimoTts -> mimo
        normalizedProvider = "mimo" if provider == "mimoTts" else (None if provider == "auto" else provider)
        candidates: list[ResolvedTtsProviderConfig] = []

        primary = resolveTtsProviderConfig(normalizedProvider)
        if primary:
            candidates.append(primary)
        # 若主选非 edgeTts，追加免费 edgeTts 作为第二层网络兜底
        if not primary or primary.providerId != "edgeTts":
            edgeCfg = resolveTtsProviderConfig("edgeTts")
            if edgeCfg:
                candidates.append(edgeCfg)

        for idx, cfg in enumerate(candidates):
            useOverrideModel = mimoModel if idx == 0 else None
            useOverrideVoice = voiceName if idx == 0 else cfg.voice
            useOverrideDesign = voiceDesignPrompt if idx == 0 else None
            res = _runAsyncSafely(
                _trySynthesizeScenesWithConfig(
                    narrations=narrations,
                    fallbackDurations=defaultDurations,
                    workDir=workDir,
                    cfg=cfg,
                    overrideModel=useOverrideModel,
                    overrideVoice=useOverrideVoice,
                    overrideDesignPrompt=useOverrideDesign,
                    speechRate=speechRate,
                )
            )
            if res is not None:
                segFiles, alignedDurations = res
                _concatAudioSegmentsToWav(segFiles, alignedDurations, voiceOut)
                return SynthesizedAudioResult(
                    voiceTrackPath=voiceOut,
                    sceneDurations=alignedDurations,
                    providerUsed=f"{cfg.providerId}:{useOverrideModel or cfg.model}",
                    voiceName=useOverrideVoice or cfg.voice,
                )

    # 离线兜底路径
    offlineSegments: list[Path] = []
    for idx, dur in enumerate(defaultDurations):
        segWav = workDir / f"offline_seg_{idx}.wav"
        _writeOfflineVoiceSegment(segWav, dur)
        offlineSegments.append(segWav)

    _concatAudioSegmentsToWav(offlineSegments, defaultDurations, voiceOut)
    return SynthesizedAudioResult(
        voiceTrackPath=voiceOut,
        sceneDurations=list(defaultDurations),
        providerUsed="offlineSynth",
        voiceName="offline-envelope",
    )
