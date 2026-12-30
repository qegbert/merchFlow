"""升级 ③：多厂商爆款参考视频 ASR 语音转文字与四段式结构拆解服务

能力：
1. 自动调用 FFmpeg 从任意参考爆款 MP4/MOV/MP3/WAV 抽取标准 16kHz 单声道 WAV 音轨；
2. 复用 AI 模型中心已配置 API Key 的支持转写厂商（优先硅基流动 FunAudioLLM/SenseVoiceSmall、
   OpenAI whisper-1、自定义 OpenAI /v1/audio/transcriptions 兼容端点，以及本机 whisper CLI）；
3. 支持叠加用户手工粘贴的口播补充文案，输出完整四段式带货结构拆解（Hook / 痛点 / 实测演示 / CTA），
   并落库到 ReferenceBreakdown，可选同步执行 FFmpeg 自动场景切镜归入 5 桶镜头库！
"""

from pathlib import Path
import shutil
import subprocess
import tempfile

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    AsrProviderConfig,
    LlmProviderConfig,
    Product,
    ReferenceBreakdown,
    TtsProviderConfig,
)
from app.providers.llmProvider import llmRouter
from app.services.bucketStudio import autoSplitLongVideoToBuckets
from app.services.toolSettingsService import getSystemToolSettings, isOfflineOnlyMode
from app.services.viralLab import _heuristicBreakdown, sanitizeComplianceText


ASR_PROVIDER_SPECS: list[dict] = [
    {
        "providerId": "siliconflow",
        "displayName": "硅基流动 SenseVoiceSmall（推荐 · 免费/极低成本中文 ASR）",
        "endpoint": "https://api.siliconflow.cn/v1/audio/transcriptions",
        "model": "FunAudioLLM/SenseVoiceSmall",
        "reuseTables": ["llm:siliconflow", "tts:siliconflowTts"],
    },
    {
        "providerId": "openai",
        "displayName": "OpenAI Whisper-1（国际多语种高精度）",
        "endpoint": "https://api.openai.com/v1/audio/transcriptions",
        "model": "whisper-1",
        "reuseTables": ["llm:openai", "tts:openaiTts"],
    },
    {
        "providerId": "custom",
        "displayName": "自定义兼容 /v1/audio/transcriptions（本地 Faster-Whisper / 中转站）",
        "endpoint": "",
        "model": "whisper-1",
        "reuseTables": ["llm:custom", "tts:customTts"],
    },
]


def _resolveAsrCandidates(db: Session, preferredProviderId: str | None = None) -> list[dict]:
    """优先使用独立 ASR 工具配置，其次扫描已保存的 LLM / TTS 厂商密钥构建可用云端 ASR 端点列表"""
    if isOfflineOnlyMode(db):
        return []

    resolved: list[dict] = []

    # 1. 优先读取用户在「配置与工具中心」独立配置并激活的 ASR 引擎
    asrRows = {row.providerId: row for row in db.scalars(select(AsrProviderConfig)).all()}
    activeAsr = next((r for r in asrRows.values() if r.isActive == 1), None)
    if activeAsr and activeAsr.providerId == "localWhisperCli":
        return []
    if activeAsr and activeAsr.providerId not in {"autoReuse", "localWhisperCli"}:
        if (activeAsr.apiBase or "").strip() and ((activeAsr.apiKey or "").strip() or activeAsr.providerId == "customAsr"):
            resolved.append(
                {
                    "providerId": activeAsr.providerId,
                    "displayName": f"独立 ASR 配置 ({activeAsr.providerId})",
                    "endpoint": activeAsr.apiBase.strip(),
                    "model": (activeAsr.model or "whisper-1").strip(),
                    "language": (activeAsr.language or "zh").strip(),
                    "apiKey": (activeAsr.apiKey or "").strip(),
                }
            )

    llmMap = {row.providerId: row for row in db.scalars(select(LlmProviderConfig)).all()}
    ttsMap = {row.providerId: row for row in db.scalars(select(TtsProviderConfig)).all()}

    orderedSpecs = list(ASR_PROVIDER_SPECS)
    if preferredProviderId:
        orderedSpecs.sort(key=lambda s: 0 if s["providerId"] == preferredProviderId else 1)

    for spec in orderedSpecs:
        apiKey = ""
        apiBase = spec["endpoint"]
        for ref in spec["reuseTables"]:
            kind, pid = ref.split(":", 1)
            row = llmMap.get(pid) if kind == "llm" else ttsMap.get(pid)
            if row and (row.apiKey or "").strip():
                apiKey = row.apiKey.strip()
                if spec["providerId"] == "custom" and (row.apiBase or "").strip():
                    base = row.apiBase.strip().rstrip("/")
                    if base.endswith("/audio/speech"):
                        apiBase = base[: -len("/audio/speech")] + "/audio/transcriptions"
                    elif base.endswith("/audio/transcriptions"):
                        apiBase = base
                    else:
                        apiBase = f"{base}/audio/transcriptions"
                break
        if apiKey and apiBase:
            resolved.append(
                {
                    "providerId": spec["providerId"],
                    "displayName": spec["displayName"],
                    "endpoint": apiBase,
                    "model": spec["model"],
                    "language": "zh",
                    "apiKey": apiKey,
                }
            )
    return resolved


def getAsrProviderStatus(db: Session) -> dict:
    """返回当前可用的云端/本地 ASR 转写引擎状态（密钥严格不外泄）"""
    sysCfg = getSystemToolSettings(db)
    configured = _resolveAsrCandidates(db)
    localWhisperBin = shutil.which(sysCfg.whisperBin or "whisper")
    return {
        "ready": bool(configured or localWhisperBin),
        "activeEngine": (
            f"{configured[0]['providerId']}/{configured[0]['model']}"
            if configured
            else ("local-whisper-cli" if localWhisperBin else "manual-or-key-required")
        ),
        "configuredProviders": [
            {
                "providerId": c["providerId"],
                "displayName": c["displayName"],
                "model": c["model"],
            }
            for c in configured
        ],
        "localWhisperAvailable": bool(localWhisperBin),
        "hint": (
            "ASR 转写引擎已就绪，上传参考爆款视频即可自动语音转文字并拆解 4 段结构。"
            if (configured or localWhisperBin)
            else "可在「配置与工具中心 → ASR 语音转写」独立配置硅基流动/OpenAI/Groq/本地 Whisper，或未配 Key 时手动补充口播拆解。"
        ),
    }


def _extractAudio16kWav(mediaPath: Path, wavPath: Path) -> tuple[bool, float]:
    """调用 FFmpeg 将参考视频/音频抽离为 16kHz 单声道 WAV 并返回音频时长"""
    proc = subprocess.run(
        [
            settings.ffmpegBin,
            "-y",
            "-i",
            str(mediaPath),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "wav",
            str(wavPath),
        ],
        capture_output=True,
        text=True,
        timeout=40,
    )
    if proc.returncode != 0 or not wavPath.exists() or wavPath.stat().st_size < 1024:
        return False, 0.0

    durSec = 0.0
    try:
        p = subprocess.run(
            [
                settings.ffprobeBin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(wavPath),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if p.returncode == 0 and p.stdout.strip():
            durSec = round(float(p.stdout.strip()), 2)
    except Exception:
        pass
    return True, durSec


async def _transcribeWithCloudAsr(wavPath: Path, candidate: dict) -> str:
    """调用 OpenAI /v1/audio/transcriptions 兼容接口执行语音转文字"""
    headers: dict[str, str] = {}
    if candidate.get("apiKey"):
        headers["Authorization"] = f"Bearer {candidate['apiKey']}"
    async with httpx.AsyncClient(timeout=60.0) as client:
        with wavPath.open("rb") as fh:
            resp = await client.post(
                candidate["endpoint"],
                headers=headers,
                data={"model": candidate["model"], "language": candidate.get("language", "zh")},
                files={"file": (wavPath.name, fh, "audio/wav")},
            )
            resp.raise_for_status()
            body = resp.json()
            return str(body.get("text") or "").strip()


async def breakdownReferenceVideoWithAsr(
    db: Session,
    productId: str,
    originalFilename: str,
    mediaBytes: bytes,
    fallbackTranscript: str = "",
    alsoSplitToBuckets: bool = True,
    preferredAsrProvider: str | None = None,
) -> dict:
    """上传参考爆款视频/音频，完成：FFmpeg 抽音轨 → ASR 自动转写 → 4 段爆款结构拆解 → 可选自动切镜入 5 桶"""
    product = db.get(Product, productId)
    if not product:
        raise ValueError(f"商品不存在: {productId}")

    transcript = ""
    asrEngineUsed = "none"
    asrNote = ""
    audioDurationSec = 0.0
    hasAudioTrack = False

    with tempfile.TemporaryDirectory(prefix="merchflow_asr_") as tmpDir:
        tmpPath = Path(tmpDir)
        ext = Path(originalFilename).suffix.lower() or ".mp4"
        srcPath = tmpPath / f"ref{ext}"
        srcPath.write_bytes(mediaBytes)
        wavPath = tmpPath / "audio16k.wav"

        hasAudioTrack, audioDurationSec = _extractAudio16kWav(srcPath, wavPath)

        if hasAudioTrack:
            candidates = _resolveAsrCandidates(db, preferredProviderId=preferredAsrProvider)
            for cand in candidates:
                try:
                    text = await _transcribeWithCloudAsr(wavPath, cand)
                    if text:
                        transcript = text
                        asrEngineUsed = f"{cand['providerId']}/{cand['model']}"
                        break
                except Exception as exc:
                    asrNote = f"{cand['providerId']} 转写调用异常：{str(exc)[:100]}"

            # 若无云端结果，尝试本地 whisper CLI（读取用户自定义的 whisperBin 路径）
            if not transcript:
                sysCfg = getSystemToolSettings(db)
                whisperBin = shutil.which(sysCfg.whisperBin or "whisper")
                if whisperBin:
                    try:
                        wOutDir = tmpPath / "whisper_out"
                        wOutDir.mkdir(exist_ok=True)
                        wProc = subprocess.run(
                            [whisperBin, str(wavPath), "--language", "zh", "--output_format", "txt", "--output_dir", str(wOutDir)],
                            capture_output=True,
                            text=True,
                            timeout=90,
                        )
                        txtFile = wOutDir / f"{wavPath.stem}.txt"
                        if wProc.returncode == 0 and txtFile.exists():
                            transcript = txtFile.read_text(encoding="utf-8", errors="ignore").strip()
                            if transcript:
                                asrEngineUsed = "local-whisper-cli"
                    except Exception:
                        pass
        else:
            asrNote = "该视频未检测到有效音轨"

    # 若 ASR 未拿到逐字稿，优先使用用户同时填写的补充口播，绝不伪造虚构识别内容
    if not transcript and fallbackTranscript.strip():
        transcript = fallbackTranscript.strip()
        asrEngineUsed = "manualTranscript"
        if not asrNote:
            asrNote = "未配置云端 ASR Key，已基于补充口播文案执行结构拆解"
    elif not transcript:
        if not asrNote:
            asrNote = "已成功抽离音轨，但尚未配置硅基流动或 OpenAI API Key 执行云端 ASR；请配置 Key 或补充口播文案后重新拆解。"

    # 4 段爆款结构拆解（优先外部 LLM，其次确定性规则拆解）
    analysis: dict = {}
    if transcript:
        cleanText, _ = sanitizeComplianceText(transcript)
        if llmRouter.isConfigured():
            llmOut = await llmRouter.generateJson(
                systemPrompt=(
                    "你是电商爆款短视频拆解专家。请将参考视频口播拆解为 4 段结构并严格输出 JSON："
                    "{\"pacingSummary\": \"节奏总结\", \"recommendedDurationSec\": 15, "
                    "\"segments\": [{\"role\": \"hook|painPoint|demo|cta\", \"label\": \"阶段名\", "
                    "\"text\": \"对应原话或提炼句\", \"visualHint\": \"建议搭配画面\"}]}"
                ),
                userPrompt=f"商品：{product.title}\n参考爆款口播：{cleanText}",
            )
            if llmOut and isinstance(llmOut.get("segments"), list) and len(llmOut["segments"]) >= 2:
                analysis = llmOut
        if not analysis:
            analysis = _heuristicBreakdown(cleanText)

        breakdownRow = ReferenceBreakdown(
            productId=product.id,
            sourceLabel=f"视频ASR拆解 · {originalFilename}",
            rawTranscript=transcript,
            storyboardAnalysis=analysis,
        )
        db.add(breakdownRow)
        db.commit()
        db.refresh(breakdownRow)
        breakdownId = breakdownRow.id
    else:
        breakdownId = None

    # 可选同步将参考视频用 FFmpeg 自动切镜入 5 桶镜头库
    splitClips: list[dict] = []
    if alsoSplitToBuckets and Path(originalFilename).suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"}:
        try:
            clips = autoSplitLongVideoToBuckets(
                db=db,
                productId=product.id,
                originalFilename=originalFilename,
                videoBytes=mediaBytes,
                maxClips=6,
            )
            splitClips = [
                {
                    "id": c.id,
                    "bucketType": c.bucketType,
                    "fileName": c.fileName,
                    "durationSec": c.durationSec,
                    "mediaUrl": c.mediaUrl,
                    "thumbUrl": c.thumbUrl,
                }
                for c in clips
            ]
        except Exception as exc:
            asrNote = f"{asrNote}（切镜跳过：{exc}）".strip()

    return {
        "ok": bool(transcript or splitClips),
        "breakdownId": breakdownId,
        "productId": product.id,
        "fileName": originalFilename,
        "hasAudioTrack": hasAudioTrack,
        "audioDurationSec": audioDurationSec,
        "asrEngineUsed": asrEngineUsed,
        "transcript": transcript,
        "storyboardAnalysis": analysis,
        "splitClipCount": len(splitClips),
        "splitClips": splitClips,
        "note": asrNote or (f"已通过 {asrEngineUsed} 自动转写并完成 4 段爆款结构拆解" if transcript else ""),
    }
