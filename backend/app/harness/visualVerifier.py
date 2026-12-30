"""升级 ①：第 7 维多模态视觉语义质检器（VLM + 本地确定性 CV 双引擎）

从成片均匀抽取 3 张关键帧（开场 Hook 帧、中段实测帧、尾帧转化帧）：
1. 若已配置支持视觉的多模态大模型（OpenAI / Gemini / 通义 VL / 智谱 VL / Claude / 硅基流动），
   直连多模态 API 评估：商品主体清晰度、文字遮挡程度、首帧吸睛度与画面构图；
2. 未配置视觉模型或外网异常时，使用纯 Pillow 确定性计算机视觉像素分析引擎（亮度动态范围、
   中部商品主展示区边缘锐度、色彩信息熵与构图安全区检验）输出真实可复现的视觉评分。
"""

import base64
import io
import json
import math
from pathlib import Path
import subprocess
import tempfile

import httpx
from PIL import Image, ImageFilter, ImageStat

from app.core.config import settings
from app.providers.llmProvider import ResolvedLlmConfig, extractJsonObject, resolveActiveLlmConfig


# 各主流厂商支持多模态视觉的默认模型映射
VISION_MODEL_MAP: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "qwen": "qwen-vl-max-latest",
    "zhipu": "glm-4v-flash",
    "claude": "claude-3-5-sonnet-latest",
    "siliconflow": "Qwen/Qwen2.5-VL-72B-Instruct",
}


def extractRepresentativeFrames(videoPath: Path, totalDurationSec: float, workDir: Path) -> list[tuple[str, Path]]:
    """使用 FFmpeg 均匀抽取开场、中段、尾帧 3 张关键帧"""
    dur = max(totalDurationSec, 2.0)
    timestamps = [
        ("opening", round(min(0.6, dur * 0.15), 2)),
        ("middle", round(dur * 0.5, 2)),
        ("ending", round(max(0.8, dur - 0.7), 2)),
    ]
    extracted: list[tuple[str, Path]] = []
    for label, ts in timestamps:
        outPath = workDir / f"frame_{label}.jpg"
        proc = subprocess.run(
            [
                settings.ffmpegBin,
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(videoPath),
                "-vframes",
                "1",
                "-q:v",
                "3",
                str(outPath),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode == 0 and outPath.exists() and outPath.stat().st_size > 512:
            extracted.append((label, outPath))
    return extracted


def _encodeResizedJpegB64(imgPath: Path, maxWidth: int = 420) -> str:
    """将帧缩放至合适尺寸并编码为 Base64 JPEG 以降低 VLM Token 消耗"""
    with Image.open(imgPath) as im:
        rgb = im.convert("RGB")
        if rgb.width > maxWidth:
            ratio = maxWidth / float(rgb.width)
            rgb = rgb.resize((maxWidth, max(1, int(rgb.height * ratio))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=78)
        return base64.b64encode(buf.getvalue()).decode("ascii")


def _analyzeFramesDeterministicCv(frames: list[tuple[str, Path]]) -> dict:
    """纯 Pillow 确定性计算机视觉质量分析（亮度均衡 / 对比度 / 中部主体锐度 / 色彩熵）"""
    if not frames:
        return {
            "engine": "cv-deterministic-v1",
            "visualScore100": 0.0,
            "subjectClarity": 0.0,
            "unobstructedScore": 0.0,
            "appealScore": 0.0,
            "issues": ["未能成功抽取关键帧"],
            "suggestions": ["检查视频编码完整性后重新渲染"],
            "frameMetrics": [],
        }

    frameMetrics: list[dict] = []
    clarityScores: list[float] = []
    unobstructedScores: list[float] = []
    appealScores: list[float] = []
    issues: list[str] = []

    for label, path in frames:
        with Image.open(path) as rawIm:
            rgb = rawIm.convert("RGB")
            w, h = rgb.size
            gray = rgb.convert("L")
            gStat = ImageStat.Stat(gray)
            meanLuma = float(gStat.mean[0])
            stdLuma = float(gStat.stddev[0])

            # 截取中部 20%~72% 商品主展示安全区，测量边缘锐度与信息熵
            centerBox = (int(w * 0.08), int(h * 0.20), int(w * 0.92), int(h * 0.72))
            centerCrop = rgb.crop(centerBox)
            centerGray = centerCrop.convert("L")
            edges = centerGray.filter(ImageFilter.FIND_EDGES)
            edgeMean = float(ImageStat.Stat(edges).mean[0])
            centerEntropy = float(centerCrop.entropy())
            centerMean = float(ImageStat.Stat(centerGray).mean[0])

            # 1. 清晰度/锐度分 (0-10)
            # 正常实拍/带纹理画面边缘能量通常 >= 10，纯单色块极低 (< 3)
            clarity = min(10.0, max(2.0, round((edgeMean / 18.0) * 8.5 + (min(stdLuma, 65.0) / 65.0) * 1.5, 1)))

            # 2. 中部核心展示区防遮挡与曝光合理性 (0-10)
            exposurePenalty = 0.0
            if centerMean < 24.0:
                exposurePenalty += 3.5
                issues.append(f"{label}帧中部画面过暗(亮度 {centerMean:.0f})")
            elif centerMean > 242.0:
                exposurePenalty += 2.5
                issues.append(f"{label}帧中部疑似过曝(亮度 {centerMean:.0f})")
            # 信息熵越高说明中部呈现的是丰富商品纹理/细节而非大块纯黑遮罩
            entropyBonus = min(4.0, max(0.0, (centerEntropy - 3.2) * 1.1))
            unobstructed = min(10.0, max(2.0, round(6.5 + entropyBonus - exposurePenalty, 1)))

            # 3. 色彩层次与吸睛度 (0-10)
            hsv = centerCrop.convert("HSV")
            satMean = float(ImageStat.Stat(hsv.split()[1]).mean[0])
            contrastPart = min(6.0, (stdLuma / 48.0) * 6.0)
            colorPart = min(4.0, (satMean / 90.0) * 4.0)
            appeal = min(10.0, max(3.0, round(contrastPart + colorPart, 1)))

            clarityScores.append(clarity)
            unobstructedScores.append(unobstructed)
            appealScores.append(appeal)
            frameMetrics.append(
                {
                    "frame": label,
                    "meanLuma": round(meanLuma, 1),
                    "contrastStd": round(stdLuma, 1),
                    "centerEdgeEnergy": round(edgeMean, 1),
                    "centerEntropy": round(centerEntropy, 2),
                    "clarity": clarity,
                    "unobstructed": unobstructed,
                    "appeal": appeal,
                }
            )

    avgClarity = round(sum(clarityScores) / len(clarityScores), 1)
    avgUnobstructed = round(sum(unobstructedScores) / len(unobstructedScores), 1)
    avgAppeal = round(sum(appealScores) / len(appealScores), 1)
    score100 = round((avgClarity * 0.35 + avgUnobstructed * 0.35 + avgAppeal * 0.30) * 10.0, 1)

    suggestions: list[str] = []
    if avgClarity < 6.0:
        suggestions.append("中部主体纹理锐度偏低，建议上传高清晰度实拍镜头替换纯背景画面")
    if avgUnobstructed < 6.5:
        suggestions.append("中部主展示区对比度或亮度不足，建议提亮并切换纯净全屏版式 cleanFullScreenV2")
    if avgAppeal < 6.0:
        suggestions.append("首帧色彩对比度偏平，建议增加饱和度扰动或使用高冲击力开场特写")

    return {
        "engine": "cv-deterministic-v1",
        "visualScore100": score100,
        "subjectClarity": avgClarity,
        "unobstructedScore": avgUnobstructed,
        "appealScore": avgAppeal,
        "issues": issues,
        "suggestions": suggestions,
        "frameMetrics": frameMetrics,
    }


def _tryCallExternalVlmSync(
    cfg: ResolvedLlmConfig,
    frames: list[tuple[str, Path]],
    productTitle: str,
) -> dict | None:
    """当已配置支持视觉的大模型厂商时，直连其原生多模态接口评估 3 张关键帧"""
    if cfg.providerId not in VISION_MODEL_MAP:
        return None
    visionModel = cfg.model if any(k in cfg.model.lower() for k in ("4o", "vision", "vl", "gemini", "claude", "4v")) else VISION_MODEL_MAP[cfg.providerId]

    encoded = [(label, _encodeResizedJpegB64(path)) for label, path in frames]
    prompt = (
        f"你是专业短视频电商视觉质检评审员。这是带货商品「{productTitle}」渲染成片的开场、中段、尾帧 3 张关键帧。"
        "请严格评估并只输出 JSON："
        "{\"subjectClarity\": 0-10数字, \"unobstructedScore\": 0-10数字(越高表示字幕和顶条越不遮挡中部商品), "
        "\"appealScore\": 0-10数字(首帧吸睛与画面质感), \"issues\": [\"问题短语\"], \"suggestions\": [\"可执行修改建议\"]}。"
    )

    try:
        if cfg.protocol == "anthropic":
            url = f"{cfg.apiBase.rstrip('/')}/messages"
            contentBlocks: list[dict] = [{"type": "text", "text": prompt}]
            for _, b64 in encoded:
                contentBlocks.append(
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/jpeg", "data": b64},
                    }
                )
            with httpx.Client(timeout=18.0) as client:
                resp = client.post(
                    url,
                    headers={
                        "x-api-key": cfg.apiKey,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json={"model": visionModel, "max_tokens": 500, "messages": [{"role": "user", "content": contentBlocks}]},
                )
                resp.raise_for_status()
                blocks = resp.json().get("content", [])
                rawText = "".join(str(b.get("text", "")) for b in blocks if b.get("type") == "text")
        else:
            url = f"{cfg.apiBase.rstrip('/')}/chat/completions"
            userParts: list[dict] = [{"type": "text", "text": prompt}]
            for _, b64 in encoded:
                userParts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
            with httpx.Client(timeout=18.0) as client:
                resp = client.post(
                    url,
                    headers={"Authorization": f"Bearer {cfg.apiKey}", "Content-Type": "application/json"},
                    json={
                        "model": visionModel,
                        "temperature": 0.2,
                        "max_tokens": 500,
                        "messages": [{"role": "user", "content": userParts}],
                    },
                )
                resp.raise_for_status()
                rawText = str(resp.json()["choices"][0]["message"]["content"])

        parsed = extractJsonObject(rawText)
        if not parsed:
            return None
        clarity = min(10.0, max(0.0, float(parsed.get("subjectClarity", 7.5))))
        unobstructed = min(10.0, max(0.0, float(parsed.get("unobstructedScore", 8.0))))
        appeal = min(10.0, max(0.0, float(parsed.get("appealScore", 7.5))))
        score100 = round((clarity * 0.35 + unobstructed * 0.35 + appeal * 0.30) * 10.0, 1)
        return {
            "engine": f"vlm:{cfg.providerId}/{visionModel}",
            "visualScore100": score100,
            "subjectClarity": round(clarity, 1),
            "unobstructedScore": round(unobstructed, 1),
            "appealScore": round(appeal, 1),
            "issues": [str(x) for x in parsed.get("issues", [])[:4]],
            "suggestions": [str(x) for x in parsed.get("suggestions", [])[:4]],
        }
    except Exception:
        return None


def evaluateVisualQuality(
    videoPath: Path,
    totalDurationSec: float,
    productTitle: str = "",
    allowExternalVlm: bool = True,
) -> dict:
    """执行第 7 维视觉语义与构图安全质检（优先外部 VLM + 本地确定性 CV 双引擎融合）"""
    with tempfile.TemporaryDirectory(prefix="merchflow_vlm_") as tmpDir:
        frames = extractRepresentativeFrames(videoPath, totalDurationSec, Path(tmpDir))
        cvRes = _analyzeFramesDeterministicCv(frames)

        vlmRes = None
        effectiveAllowVlm = allowExternalVlm
        if effectiveAllowVlm:
            try:
                from app.services.toolSettingsService import getSystemToolSettings

                sysCfg = getSystemToolSettings()
                if not sysCfg.enableVlmVisualCheck or sysCfg.featureFlags.enableOfflineOnlyMode:
                    effectiveAllowVlm = False
            except Exception:
                pass
        if effectiveAllowVlm and frames:
            cfg = resolveActiveLlmConfig()
            if cfg and cfg.providerId in VISION_MODEL_MAP:
                vlmRes = _tryCallExternalVlmSync(cfg, frames, productTitle)

        if vlmRes:
            # VLM 语义分 70% + 确定性像素 CV 分 30% 融合，避免单模型幻觉
            fused100 = round(vlmRes["visualScore100"] * 0.7 + cvRes["visualScore100"] * 0.3, 1)
            return {
                "engine": f"{vlmRes['engine']} + cv",
                "visualScore100": fused100,
                "subjectClarity": vlmRes["subjectClarity"],
                "unobstructedScore": vlmRes["unobstructedScore"],
                "appealScore": vlmRes["appealScore"],
                "issues": list(dict.fromkeys(vlmRes["issues"] + cvRes["issues"])),
                "suggestions": list(dict.fromkeys(vlmRes["suggestions"] + cvRes["suggestions"])),
                "frameCount": len(frames),
                "frameMetrics": cvRes["frameMetrics"],
            }

        cvRes["frameCount"] = len(frames)
        return cvRes
