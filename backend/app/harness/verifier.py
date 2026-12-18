"""模块 A1：7 维确定性与多模态工程质检器（Deterministic + VLM Video Verifier）

全部基于真机 FFmpeg / ffprobe 滤镜、确定性规则与多模态关键帧视觉分析执行，绝不伪造分数（总分 100）：
1. mediaIntegrity       （16 分，阻断项）：视频/音频双流、9:16 竖屏分辨率、体积、时长合理区间
2. audioVideoSync       （14 分，阻断项）：ffprobe 精确比对视频流与音频流时长偏差
3. blackAndFreezeFrames （16 分，阻断项）：FFmpeg blackdetect + freezedetect 实测黑屏与死帧
4. loudnessCompliance   （14 分，阻断项）：FFmpeg volumedetect 实测静音/爆音与口播响度区间
5. scriptCompliance     （14 分，阻断项）：广告法极限违禁词扫描 + 空口播 + 字幕长度溢出风险
6. matrixDeduplication  （12 分，阻断项）：同商品矩阵组合 Hash 撞车检测与微扰动安全区间校验
7. visualQualityVlm     （14 分，多模态）：3 关键帧 VLM + CV 融合评估商品清晰度、中部防遮挡与首帧吸睛度
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.harness.visualVerifier import evaluateVisualQuality
from app.models.entities import Product, VideoVariant
from app.services.viralLab import COMPLIANCE_REPLACEMENTS


def _resolveVideoDiskPath(variant: VideoVariant) -> Path | None:
    """根据 VideoVariant.videoUrl 解析本地磁盘绝对路径"""
    if not variant.videoUrl:
        return None
    rel = variant.videoUrl.lstrip("/")
    if rel.startswith("media/"):
        candidate = settings.mediaDir / rel[len("media/") :]
        if candidate.exists():
            return candidate
    direct = Path(variant.videoUrl)
    if direct.exists():
        return direct
    fallback = settings.mediaDir / "renders" / f"{variant.id}.mp4"
    return fallback if fallback.exists() else None


def _probeStreams(videoPath: Path) -> dict:
    """使用 ffprobe 解析容器与音视频流元数据"""
    proc = subprocess.run(
        [
            settings.ffprobeBin,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(videoPath),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}
    try:
        return json.loads(proc.stdout)
    except Exception:
        return {}


def _detectBlackAndFreeze(videoPath: Path, totalDurationSec: float) -> dict:
    """使用真机 FFmpeg blackdetect + freezedetect 滤镜扫描全片黑屏与异常静止帧"""
    proc = subprocess.run(
        [
            settings.ffmpegBin,
            "-hide_banner",
            "-i",
            str(videoPath),
            "-vf",
            "blackdetect=d=0.4:pix_th=0.08,freezedetect=n=0.002:d=2.2",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=45,
    )
    stderr = proc.stderr or ""

    blackDurations = [float(m.group(1)) for m in re.finditer(r"black_duration:([0-9]+(?:\.[0-9]+)?)", stderr)]
    freezeDurations = [float(m.group(1)) for m in re.finditer(r"freeze_duration:([0-9]+(?:\.[0-9]+)?)", stderr)]

    # 处理黑屏或死帧一直持续到视频结尾（只输出了 start 没有 end/duration）的情况
    blackStarts = [float(m.group(1)) for m in re.finditer(r"black_start:([0-9]+(?:\.[0-9]+)?)", stderr)]
    if len(blackStarts) > len(blackDurations) and totalDurationSec > 0:
        tailBlack = max(0.0, totalDurationSec - blackStarts[-1])
        if tailBlack > 0.1:
            blackDurations.append(tailBlack)

    freezeStarts = [float(m.group(1)) for m in re.finditer(r"freeze_start:([0-9]+(?:\.[0-9]+)?)", stderr)]
    if len(freezeStarts) > len(freezeDurations) and totalDurationSec > 0:
        tailFreeze = max(0.0, totalDurationSec - freezeStarts[-1])
        if tailFreeze > 0.1:
            freezeDurations.append(tailFreeze)

    return {
        "blackIntervals": len(blackDurations),
        "totalBlackSec": round(sum(blackDurations), 2),
        "freezeIntervals": len(freezeDurations),
        "totalFreezeSec": round(sum(freezeDurations), 2),
    }


def _detectLoudness(videoPath: Path) -> dict:
    """使用真机 FFmpeg volumedetect 滤镜检测音频平均响度与峰值响度"""
    proc = subprocess.run(
        [
            settings.ffmpegBin,
            "-hide_banner",
            "-i",
            str(videoPath),
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    stderr = proc.stderr or ""
    meanMatch = re.search(r"mean_volume:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dB", stderr)
    maxMatch = re.search(r"max_volume:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dB", stderr)
    return {
        "meanVolumeDb": float(meanMatch.group(1)) if meanMatch else None,
        "maxVolumeDb": float(maxMatch.group(1)) if maxMatch else None,
    }


def verifyVideoVariant(
    db: Session,
    variant: VideoVariant,
    passScoreThreshold: float = 80.0,
) -> dict:
    """对单条 VideoVariant 执行完整的 6 维确定性工程质检并返回结构化报告"""
    videoPath = _resolveVideoDiskPath(variant)
    checks: list[dict] = []
    blockingFailures: list[str] = []
    warningIssues: list[str] = []

    probeInfo: dict = {}
    vStream: dict | None = None
    aStream: dict | None = None
    totalDurationSec = 0.0
    fileSizeKb = 0.0

    # ---------- 1. mediaIntegrity（16 分，阻断项） ----------
    if not videoPath or not videoPath.exists():
        checks.append(
            {
                "checkId": "mediaIntegrity",
                "name": "成片媒体完整性",
                "weight": 16.0,
                "score": 0.0,
                "passed": False,
                "blocking": True,
                "detail": "未找到渲染输出的 MP4 文件",
                "metrics": {"exists": False},
                "suggestions": ["触发完整 FFmpeg 重新渲染生成有效成片"],
            }
        )
        blockingFailures.append("mediaIntegrity: 缺少有效 MP4 文件")
    else:
        fileSizeKb = round(videoPath.stat().st_size / 1024, 1)
        probeInfo = _probeStreams(videoPath)
        streams = probeInfo.get("streams", [])
        fmt = probeInfo.get("format", {})
        vStream = next((s for s in streams if s.get("codec_type") == "video"), None)
        aStream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        totalDurationSec = round(float(fmt.get("duration") or 0.0), 2)
        width = int(vStream.get("width") or 0) if vStream else 0
        height = int(vStream.get("height") or 0) if vStream else 0

        issues: list[str] = []
        if not vStream:
            issues.append("缺少视频流")
        if not aStream:
            issues.append("缺少音频流")
        if fileSizeKb < 10.0:
            issues.append(f"成片体积过小 ({fileSizeKb} KB)")
        if totalDurationSec < 3.0 or totalDurationSec > 95.0:
            issues.append(f"成片时长异常 ({totalDurationSec}s)")
        if width <= 0 or height <= 0 or height < width:
            issues.append(f"非 9:16 竖屏规格 ({width}x{height})")

        passed = len(issues) == 0
        score = 16.0 if passed else max(0.0, round(16.0 - len(issues) * 5.0, 1))
        if not passed:
            blockingFailures.append(f"mediaIntegrity: {'；'.join(issues)}")
        checks.append(
            {
                "checkId": "mediaIntegrity",
                "name": "成片媒体完整性",
                "weight": 16.0,
                "score": score,
                "passed": passed,
                "blocking": not passed,
                "detail": (
                    f"{width}x{height} · {totalDurationSec}s · {fileSizeKb} KB · 音视频双流完备"
                    if passed
                    else "；".join(issues)
                ),
                "metrics": {
                    "resolution": f"{width}x{height}",
                    "durationSec": totalDurationSec,
                    "fileSizeKb": fileSizeKb,
                    "hasVideo": bool(vStream),
                    "hasAudio": bool(aStream),
                },
                "suggestions": [] if passed else ["清理损坏缓存并以安全参数重新执行 FFmpeg 渲染"],
            }
        )

    # ---------- 2. audioVideoSync（14 分，阻断项） ----------
    if vStream and aStream:
        vDur = float(vStream.get("duration") or totalDurationSec)
        aDur = float(aStream.get("duration") or totalDurationSec)
        diffSec = round(abs(vDur - aDur), 3)
        if diffSec <= 0.45:
            score, passed, blocking = 14.0, True, False
            detail = f"音画精准同步（视频 {vDur:.2f}s / 音频 {aDur:.2f}s，差值 {diffSec:.3f}s）"
            suggestions: list[str] = []
        elif diffSec <= 0.90:
            score, passed, blocking = 10.0, True, False
            detail = f"音画轻微偏移 {diffSec:.2f}s（建议 ≤0.45s）"
            warningIssues.append(f"audioVideoSync: 偏差 {diffSec:.2f}s")
            suggestions = ["微调分镜转场重叠时长以收紧音画对齐误差"]
        else:
            score, passed, blocking = 3.0, False, True
            detail = f"音画严重脱节：视频 {vDur:.2f}s 与音频 {aDur:.2f}s 差值 {diffSec:.2f}s"
            blockingFailures.append(f"audioVideoSync: 音画脱节 {diffSec:.2f}s")
            suggestions = ["重新按语音时长对齐各分镜并重渲音视频轨"]
        checks.append(
            {
                "checkId": "audioVideoSync",
                "name": "音画时长同步精度",
                "weight": 14.0,
                "score": score,
                "passed": passed,
                "blocking": blocking,
                "detail": detail,
                "metrics": {"videoDurationSec": round(vDur, 2), "audioDurationSec": round(aDur, 2), "diffSec": diffSec},
                "suggestions": suggestions,
            }
        )
    else:
        checks.append(
            {
                "checkId": "audioVideoSync",
                "name": "音画时长同步精度",
                "weight": 14.0,
                "score": 0.0,
                "passed": False,
                "blocking": True,
                "detail": "因缺少视频或音频流，无法计算音画同步误差",
                "metrics": {},
                "suggestions": ["检查音频合成与 FFmpeg 混流配置"],
            }
        )
        blockingFailures.append("audioVideoSync: 缺少音视频双流")

    # ---------- 3. blackAndFreezeFrames（16 分，阻断项） ----------
    if videoPath and videoPath.exists() and vStream:
        bf = _detectBlackAndFreeze(videoPath, totalDurationSec)
        blackLimit = max(0.8, round(totalDurationSec * 0.12, 2))
        freezeLimit = max(4.5, round(totalDurationSec * 0.55, 2))
        bfIssues: list[str] = []
        if bf["totalBlackSec"] > blackLimit:
            bfIssues.append(f"异常黑屏累计 {bf['totalBlackSec']}s（阈值 ≤{blackLimit}s）")
        if bf["totalFreezeSec"] > freezeLimit:
            bfIssues.append(f"异常死帧/静帧累计 {bf['totalFreezeSec']}s（阈值 ≤{freezeLimit}s）")

        if not bfIssues:
            minorPenalty = 0.0
            if bf["totalBlackSec"] > 0.0:
                minorPenalty += 1.5
            if bf["totalFreezeSec"] > 2.2:
                minorPenalty += 1.5
            score = max(12.0, round(16.0 - minorPenalty, 1))
            passed, blocking = True, False
            detail = (
                f"无异常黑屏与死帧（黑帧 {bf['totalBlackSec']}s / 静帧 {bf['totalFreezeSec']}s）"
                if minorPenalty == 0
                else f"整体画面流畅，存在轻微暗/静帧（黑帧 {bf['totalBlackSec']}s / 静帧 {bf['totalFreezeSec']}s）"
            )
            suggestions = []
        else:
            score, passed, blocking = 3.0, False, True
            detail = "；".join(bfIssues)
            blockingFailures.append(f"blackAndFreezeFrames: {detail}")
            suggestions = ["提升 eq 亮度补偿、加大 Ken Burns 微缩放动态运镜并轮换高动态实拍镜头"]

        checks.append(
            {
                "checkId": "blackAndFreezeFrames",
                "name": "黑帧与死帧视觉检测",
                "weight": 16.0,
                "score": score,
                "passed": passed,
                "blocking": blocking,
                "detail": detail,
                "metrics": bf,
                "suggestions": suggestions,
            }
        )
    else:
        checks.append(
            {
                "checkId": "blackAndFreezeFrames",
                "name": "黑帧与死帧视觉检测",
                "weight": 16.0,
                "score": 0.0,
                "passed": False,
                "blocking": True,
                "detail": "无有效视频流，跳过视觉检测",
                "metrics": {},
                "suggestions": ["先恢复有效视频输出"],
            }
        )

    # ---------- 4. loudnessCompliance（14 分，阻断项） ----------
    if videoPath and videoPath.exists() and aStream:
        vol = _detectLoudness(videoPath)
        meanDb = vol["meanVolumeDb"]
        maxDb = vol["maxVolumeDb"]
        if meanDb is None:
            score, passed, blocking = 5.0, False, True
            detail = "未能读取有效音频响度数据"
            blockingFailures.append("loudnessCompliance: 无法读取响度")
            suggestions = ["检查 TTS 音频轨道与 loudnorm 滤镜链"]
        elif meanDb <= -45.0:
            score, passed, blocking = 2.0, False, True
            detail = f"检测到异常静音轨（平均响度 {meanDb} dB ≤ -45 dB）"
            blockingFailures.append(f"loudnessCompliance: 静音轨 ({meanDb} dB)")
            suggestions = ["切换可用语音引擎或启用内置兜底语音并重新混音"]
        elif -26.0 <= meanDb <= -8.0 and (maxDb is None or maxDb <= 0.0):
            score, passed, blocking = 14.0, True, False
            detail = f"带货口播响度达标（平均 {meanDb} dB，峰值 {maxDb} dB）"
            suggestions = []
        else:
            score, passed, blocking = 10.5, True, False
            detail = f"响度略偏离理想带货区间（平均 {meanDb} dB，峰值 {maxDb} dB）"
            warningIssues.append(f"loudnessCompliance: 平均响度 {meanDb} dB")
            suggestions = ["保持 EBU R128 loudnorm=-16 LUFS 标准化参数"]
        checks.append(
            {
                "checkId": "loudnessCompliance",
                "name": "口播响度与防静音校验",
                "weight": 14.0,
                "score": score,
                "passed": passed,
                "blocking": blocking,
                "detail": detail,
                "metrics": vol,
                "suggestions": suggestions,
            }
        )
    else:
        checks.append(
            {
                "checkId": "loudnessCompliance",
                "name": "口播响度与防静音校验",
                "weight": 14.0,
                "score": 0.0,
                "passed": False,
                "blocking": True,
                "detail": "缺少音频流，无法完成响度检测",
                "metrics": {},
                "suggestions": ["检查音频合成轨道"],
            }
        )

    # ---------- 5. scriptCompliance（14 分，阻断项） ----------
    scenes = list((variant.scenesDsl or {}).get("scenes", []))
    forbiddenHits: list[dict] = []
    emptyScenes: list[int] = []
    overflowIssues: list[str] = []

    caption = str(variant.publishCaption or "")
    for badWord in COMPLIANCE_REPLACEMENTS:
        if badWord in caption:
            forbiddenHits.append({"location": "publishCaption", "word": badWord})

    if not scenes:
        emptyScenes.append(0)
    for idx, sc in enumerate(scenes):
        headline = str(sc.get("headline") or "").strip()
        narration = str(sc.get("narration") or "").strip()
        badge = str(sc.get("badgeText") or "").strip()
        if len(narration) < 4:
            emptyScenes.append(idx + 1)
        if len(headline) > 22:
            overflowIssues.append(f"分镜{idx + 1}标题过长({len(headline)}字)")
        if len(narration) > 72:
            overflowIssues.append(f"分镜{idx + 1}口播过长({len(narration)}字)")
        for fieldName, val in [("headline", headline), ("narration", narration), ("badgeText", badge)]:
            for badWord in COMPLIANCE_REPLACEMENTS:
                if badWord in val:
                    forbiddenHits.append({"location": f"scene_{idx + 1}.{fieldName}", "word": badWord})

    if forbiddenHits or emptyScenes:
        parts = []
        if forbiddenHits:
            words = sorted({item["word"] for item in forbiddenHits})
            parts.append(f"命中广告法高危词: {', '.join(words)}")
        if emptyScenes:
            parts.append(f"存在空口播分镜: {emptyScenes}")
        if overflowIssues:
            parts.append("；".join(overflowIssues))
        score, passed, blocking = 3.0, False, True
        detail = "；".join(parts)
        blockingFailures.append(f"scriptCompliance: {detail}")
        suggestions = ["自动替换全部极限违禁词、补齐空口播并收敛超长字幕至安全字数"]
    elif overflowIssues:
        score, passed, blocking = 10.5, True, False
        detail = f"无违禁词，但存在字幕溢出风险：{'；'.join(overflowIssues)}"
        warningIssues.append(f"scriptCompliance: {'; '.join(overflowIssues)}")
        suggestions = ["适当精简标题（≤18字）与单幕口播（≤55字）"]
    else:
        score, passed, blocking = 14.0, True, False
        detail = f"全部 {len(scenes)} 幕口播与发布标题均通过广告法词库及防溢出校验"
        suggestions = []

    checks.append(
        {
            "checkId": "scriptCompliance",
            "name": "文案合规与字幕防溢出",
            "weight": 14.0,
            "score": score,
            "passed": passed,
            "blocking": blocking,
            "detail": detail,
            "metrics": {
                "sceneCount": len(scenes),
                "forbiddenHitCount": len(forbiddenHits),
                "forbiddenHits": forbiddenHits,
                "overflowIssues": overflowIssues,
            },
            "suggestions": suggestions,
        }
    )

    # ---------- 6. matrixDeduplication（12 分，阻断项） ----------
    dupIds: list[str] = []
    if variant.combinationHash:
        dupIds = [
            vid
            for vid in db.scalars(
                select(VideoVariant.id).where(
                    VideoVariant.productId == variant.productId,
                    VideoVariant.combinationHash == variant.combinationHash,
                    VideoVariant.id != variant.id,
                )
            ).all()
        ]
    perturb = dict(variant.perturbConfig or {})
    speed = float(perturb.get("speedFactor", 1.0))
    zoom = float(perturb.get("zoomFactor", 1.02))
    bright = float(perturb.get("brightness", 0.0))

    dedupIssues: list[str] = []
    if dupIds:
        dedupIssues.append(f"镜头组合指纹 {variant.combinationHash[:8]} 与 {len(dupIds)} 条已有视频撞车")
    if not (0.94 <= speed <= 1.12):
        dedupIssues.append(f"变速系数越界 ({speed}x)")
    if not (1.0 <= zoom <= 1.15):
        dedupIssues.append(f"微缩放系数越界 ({zoom}x)")
    if not (-0.15 <= bright <= 0.15):
        dedupIssues.append(f"亮度扰动越界 ({bright})")

    if dedupIssues:
        score, passed, blocking = 3.0, False, True
        detail = "；".join(dedupIssues)
        blockingFailures.append(f"matrixDeduplication: {detail}")
        suggestions = ["重洗 5 桶镜头组合指纹并将防重微扰动收敛至安全区间"]
    else:
        realClipUsed = len(variant.clipIds or [])
        score = 12.0 if realClipUsed > 0 else 10.5
        passed, blocking = True, False
        detail = (
            f"矩阵指纹 {variant.combinationHash[:8] or 'unique'} 无撞车，使用 {realClipUsed} 段实拍分桶镜头"
            if realClipUsed > 0
            else f"矩阵指纹 {variant.combinationHash[:8] or 'unique'} 无撞车（当前使用内置视觉兜底，上传实拍可满血提分）"
        )
        suggestions = [] if realClipUsed > 0 else ["建议为该商品上传 5 桶实拍素材进一步提升原生质感"]

    checks.append(
        {
            "checkId": "matrixDeduplication",
            "name": "矩阵防重指纹与微扰动安全",
            "weight": 12.0,
            "score": score,
            "passed": passed,
            "blocking": blocking,
            "detail": detail,
            "metrics": {
                "combinationHash": variant.combinationHash,
                "duplicateCount": len(dupIds),
                "realClipCount": len(variant.clipIds or []),
                "speedFactor": speed,
                "zoomFactor": zoom,
                "brightness": bright,
            },
            "suggestions": suggestions,
        }
    )

    # ---------- 7. visualQualityVlm（14 分，第 7 维多模态视觉语义质检） ----------
    if videoPath and videoPath.exists() and vStream:
        prod = db.get(Product, variant.productId)
        vis = evaluateVisualQuality(
            videoPath=videoPath,
            totalDurationSec=totalDurationSec,
            productTitle=prod.title if prod else variant.title,
            allowExternalVlm=True,
        )
        raw100 = float(vis.get("visualScore100", 0.0))
        visScore = round((raw100 / 100.0) * 14.0, 1)
        visPassed = raw100 >= 50.0
        visBlocking = raw100 < 35.0
        if visBlocking:
            blockingFailures.append(
                f"visualQualityVlm: 视觉清晰度或防遮挡严重不足（{raw100}/100，引擎 {vis.get('engine')}）"
            )
        elif not visPassed:
            warningIssues.append(f"visualQualityVlm: 视觉得分偏低 ({raw100}/100)")

        visDetail = (
            f"[{vis.get('engine')}] 清晰度 {vis.get('subjectClarity')}/10 · "
            f"防遮挡 {vis.get('unobstructedScore')}/10 · 吸睛度 {vis.get('appealScore')}/10"
        )
        if vis.get("issues"):
            visDetail += f"（{'；'.join(vis['issues'][:2])}）"

        checks.append(
            {
                "checkId": "visualQualityVlm",
                "name": "多模态视觉与防遮挡",
                "weight": 14.0,
                "score": visScore,
                "passed": visPassed,
                "blocking": visBlocking,
                "detail": visDetail,
                "metrics": vis,
                "suggestions": list(vis.get("suggestions") or []),
            }
        )
    else:
        checks.append(
            {
                "checkId": "visualQualityVlm",
                "name": "多模态视觉与防遮挡",
                "weight": 14.0,
                "score": 0.0,
                "passed": False,
                "blocking": False,
                "detail": "无有效视频流，跳过多模态关键帧视觉评估",
                "metrics": {},
                "suggestions": ["先生成有效视频后再执行关键帧视觉质检"],
            }
        )

    totalScore = round(sum(float(c["score"]) for c in checks), 1)
    overallPassed = (len(blockingFailures) == 0) and (totalScore >= passScoreThreshold)

    return {
        "videoVariantId": variant.id,
        "passed": overallPassed,
        "totalScore": totalScore,
        "passScoreThreshold": passScoreThreshold,
        "blockingFailures": blockingFailures,
        "warningIssues": warningIssues,
        "checks": checks,
        "checkedAt": datetime.now(timezone.utc).isoformat(),
    }
