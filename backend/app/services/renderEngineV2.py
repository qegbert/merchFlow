"""V2 全屏无遮挡真带货渲染引擎 & 去重微扰动 FFmpeg 编译器

彻底告别旧版“屏幕中间糊大黑框卡片”的 PPT 观感，落地 3 套真实抖音/小红书高转化成片版式：
1. hookTopBarV2       ：顶部极简双行爆款吸睛钩子条 + 中部 78% 100% 全屏无遮挡实拍 + 底部无箱粗描边卡点黄字大字幕
2. cleanFullScreenV2  ：纯净全屏实拍无顶部栏 + 左下角轻量价格浮标 + 底部白色粗描边动态字幕
3. beforeAfterSplitV2 ：上下对比实拍分屏（上屏旧方案/痛点 + 下屏实测/新品）+ 底部动态卡点字幕

同时支持：
- 多厂商 TTS 语音路由（按账号绑定 MiMo / OpenAI / 硅基流动 / MiniMax / Edge）并按真实语音时长精准对齐分镜
- 矩阵防重微扰动（微变速、微缩放裁切、微调亮度和饱和度 eq 滤镜），确保矩阵多号不撞素材不限流
"""

from dataclasses import dataclass
from pathlib import Path
import subprocess
import time

from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from app.core.config import settings
from app.providers.ttsProvider import synthesizeScenesVoiceTrack
from app.services.renderEngine import (
    _generateSceneBackground,
    _hexToRgb,
    _loadChineseFont,
    _splitCaptionPhrases,
    _synthesizeBgmTrack,
    _wrapChineseText,
    extractCoverFrame,
    probeVideoQuality,
)


V2_TEMPLATES: list[dict] = [
    {
        "id": "hookTopBarV2",
        "name": "爆款顶部钩子条 + 全屏实拍（推荐）",
        "description": "顶部极简吸睛双行大标题，中间 78% 区域 100% 全屏展示商品不遮挡，底部粗描边动态卡点字幕。",
        "badge": "主推高转化",
    },
    {
        "id": "cleanFullScreenV2",
        "name": "纯净种草全屏无遮挡版",
        "description": "取消顶部标题条，最大化原生实拍质感，仅保留轻量价格小角标与干净描边动态字幕。",
        "badge": "自然流友好",
    },
    {
        "id": "beforeAfterSplitV2",
        "name": "上下实拍对比分屏版",
        "description": "上屏痛点/旧款对比，下屏新款实测特写，适合强对比测评与避坑类带货账号。",
        "badge": "高完播测评",
    },
]


@dataclass
class V2CompiledPlan:
    """V2 矩阵渲染执行计划"""

    command: list[str]
    commandDisplay: str
    filterComplex: str
    outputVideoPath: Path
    outputCoverPath: Path
    totalDurationSec: float
    voiceProviderUsed: str
    realClipCount: int


def _drawStrokedText(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font,
    fill: tuple[int, int, int, int],
    strokeFill: tuple[int, int, int, int] = (10, 10, 14, 245),
    strokeWidth: int = 4,
) -> None:
    """绘制抖音爆款同款高对比度粗描边文字（无厚重黑箱遮挡画面）"""
    draw.text(
        xy,
        text,
        font=font,
        fill=fill,
        stroke_width=strokeWidth,
        stroke_fill=strokeFill,
    )


def _renderTopChromeOverlay(
    outputPath: Path,
    width: int,
    height: int,
    templateId: str,
    headline: str,
    priceLabel: str,
    badgeText: str,
    accentHex: str,
) -> None:
    """渲染 V2 全屏无遮挡顶部钩子条与左下角轻量价格小浮标（画面中部完全透明零遮挡！）"""
    scale = width / 1080.0
    accentRgb = _hexToRgb(accentHex)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    padX = int(56 * scale)
    contentW = width - padX * 2

    # 1. hookTopBarV2：顶部安全区紧凑吸睛大标题条（不侵占中部实拍主画面）
    if templateId == "hookTopBarV2":
        fontTitle = _loadChineseFont(max(24, int(54 * scale)))
        lines = _wrapChineseText(draw, headline, fontTitle, contentW - int(48 * scale))[:2]
        lineH = int(68 * scale)
        boxH = len(lines) * lineH + int(34 * scale)
        boxTop = int(118 * scale)

        # 经典高点击白底黑字 / 橙色强调左边框，极度清爽
        draw.rounded_rectangle(
            [padX, boxTop, padX + contentW, boxTop + boxH],
            radius=int(20 * scale),
            fill=(255, 255, 255, 232),
            outline=(accentRgb[0], accentRgb[1], accentRgb[2], 240),
            width=max(2, int(4 * scale)),
        )
        currY = boxTop + int(16 * scale)
        for line in lines:
            lBox = draw.textbbox((0, 0), line, font=fontTitle)
            lX = (width - (lBox[2] - lBox[0])) // 2
            draw.text((lX, currY), line, font=fontTitle, fill=(20, 20, 19, 255))
            currY += lineH

    elif templateId == "beforeAfterSplitV2":
        # 上下对比分屏中线与轻角标
        midY = height // 2
        draw.line([(0, midY), (width, midY)], fill=(255, 255, 255, 230), width=max(2, int(4 * scale)))
        fontTag = _loadChineseFont(max(18, int(34 * scale)))
        # 上屏标签
        draw.rounded_rectangle(
            [padX, int(120 * scale), padX + int(220 * scale), int(182 * scale)],
            radius=int(12 * scale),
            fill=(20, 20, 24, 210),
        )
        draw.text((padX + int(24 * scale), int(132 * scale)), "痛点 / 对比", font=fontTag, fill=(255, 255, 255, 255))
        # 下屏标签
        draw.rounded_rectangle(
            [padX, midY + int(24 * scale), padX + int(240 * scale), midY + int(86 * scale)],
            radius=int(12 * scale),
            fill=(accentRgb[0], accentRgb[1], accentRgb[2], 235),
        )
        draw.text((padX + int(24 * scale), midY + int(36 * scale)), "爆款实测款", font=fontTag, fill=(255, 255, 255, 255))

    # 2. 左下角极简轻量价格胶囊（避开抖音右侧点赞栏与底部账号文案区）
    fontPrice = _loadChineseFont(max(20, int(38 * scale)))
    priceTagText = f"{badgeText} · {priceLabel}" if badgeText else f"限时 {priceLabel}"
    pBox = draw.textbbox((0, 0), priceTagText, font=fontPrice)
    pW = (pBox[2] - pBox[0]) + int(40 * scale)
    pH = (pBox[3] - pBox[1]) + int(22 * scale)
    pY = height - int(490 * scale)
    draw.rounded_rectangle(
        [padX, pY, padX + pW, pY + pH],
        radius=int(14 * scale),
        fill=(accentRgb[0], accentRgb[1], accentRgb[2], 228),
    )
    draw.text((padX + int(20 * scale), pY + int(9 * scale)), priceTagText, font=fontPrice, fill=(255, 255, 255, 255))

    canvas.save(outputPath, format="PNG")


def _renderCleanStrokeSubtitle(
    outputPath: Path,
    width: int,
    height: int,
    phraseText: str,
    isHighlightYellow: bool = True,
) -> None:
    """渲染无厚重黑箱遮挡的抖音爆款粗描边逐句卡点大字幕"""
    scale = width / 1080.0
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    padX = int(58 * scale)
    maxW = width - padX * 2
    fontSub = _loadChineseFont(max(26, int(58 * scale)))
    lines = _wrapChineseText(draw, phraseText, fontSub, maxW)[:2]
    lineH = int(76 * scale)
    totalH = len(lines) * lineH
    startY = height - int(355 * scale) - totalH // 2

    textColor = (254, 240, 138, 255) if isHighlightYellow else (255, 255, 255, 255)
    strokeW = max(3, int(6 * scale))

    currY = startY
    for line in lines:
        lBox = draw.textbbox((0, 0), line, font=fontSub)
        lX = (width - (lBox[2] - lBox[0])) // 2
        _drawStrokedText(
            draw,
            (lX, currY),
            line,
            font=fontSub,
            fill=textColor,
            strokeFill=(12, 12, 16, 245),
            strokeWidth=strokeW,
        )
        currY += lineH

    canvas.save(outputPath, format="PNG")


def _preparePhotoForFullScreen(sourcePath: Path, outPath: Path, width: int, height: int, zoomFactor: float) -> None:
    """将真实商品实拍图保持高亮度清晰度等比填满竖屏（不再压暗成发灰背景！）"""
    bgW = int(width * max(1.06, zoomFactor + 0.06))
    bgH = int(height * max(1.06, zoomFactor + 0.06))
    with Image.open(sourcePath) as rawImg:
        fitted = ImageOps.fit(rawImg.convert("RGB"), (bgW, bgH), method=Image.Resampling.LANCZOS)
        # 轻度微提对比度增强商品质感
        crisp = ImageEnhance.Contrast(fitted).enhance(1.05)
        crisp.save(outPath, format="PNG")


def compileV2MatrixVideo(
    scenes: list[dict],
    productTitle: str,
    priceLabel: str,
    templateId: str,
    workDir: Path,
    outputVideoPath: Path,
    outputCoverPath: Path,
    ttsProviderId: str = "mimo",
    ttsModel: str = "mimo-v2.5-tts",
    ttsVoice: str = "冰糖",
    ttsDesignPrompt: str = "",
    bgmTone: str = "upbeat",
    bgmTrackPath: Path | None = None,
    bgmTrackLabel: str = "",
    perturbConfig: dict | None = None,
    fastPreview: bool = True,
) -> V2CompiledPlan:
    """将 V2 分桶镜头序列与人设口播编译为全屏无遮挡真带货 FFmpeg 滤镜图"""
    workDir.mkdir(parents=True, exist_ok=True)
    width = 540 if fastPreview else 1080
    height = 960 if fastPreview else 1920
    fps = 24 if fastPreview else 30

    perturb = perturbConfig or {}
    speedFactor = float(perturb.get("speedFactor", 1.0))
    zoomFactor = float(perturb.get("zoomFactor", 1.04))
    brightness = float(perturb.get("brightness", 0.0))
    saturation = float(perturb.get("saturation", 1.04))
    accentHex = str(perturb.get("accentColor", "#EA580C"))

    # 1. 多厂商 TTS 并发合成口播并按实际时长对齐每个分镜
    audioRes = synthesizeScenesVoiceTrack(
        narrations=[str(s["narration"]) for s in scenes],
        defaultDurations=[float(s.get("durationSec", 3.2)) for s in scenes],
        workDir=workDir,
        provider=ttsProviderId,
        voiceName=ttsVoice,
        speechRate=1.08,
        mimoModel=ttsModel,
        voiceDesignPrompt=ttsDesignPrompt,
    )
    alignedDurations = audioRes.sceneDurations
    sceneCount = len(scenes)
    transitionSec = 0.38 if sceneCount > 1 else 0.0
    totalDurationSec = max(1.6, sum(alignedDurations) - transitionSec * max(sceneCount - 1, 0))

    inputs: list[str] = []
    filterParts: list[str] = []
    nextIdx = 0
    realClipCount = 0
    totalCaptions = 0

    for idx, (scene, sceneDur) in enumerate(zip(scenes, alignedDurations)):
        clipPathStr = str(scene.get("clipFilePath") or "")
        clipType = str(scene.get("clipAssetType") or "")
        clipExists = bool(clipPathStr and Path(clipPathStr).exists())
        if clipExists:
            realClipCount += 1

        # A. 准备全屏实拍底层视频流（支持 beforeAfterSplitV2 上下分屏或全屏无遮挡）
        bgLabel = f"[bg{idx}]"
        if templateId == "beforeAfterSplitV2":
            # 上半屏 + 下半屏独立裁切拼接
            halfH = height // 2
            topIdx = nextIdx
            nextIdx += 1
            if clipExists and clipType == "video":
                srcReadDur = sceneDur * max(speedFactor, 1.0) + 1.0
                inputs.extend(["-stream_loop", "-1", "-t", f"{srcReadDur:.3f}", "-i", clipPathStr])
                filterParts.append(
                    f"[{topIdx}:v]setpts=(PTS-STARTPTS)/{speedFactor:.3f},fps={fps},"
                    f"scale={width}:{halfH}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{halfH},eq=brightness={brightness:.3f}:saturation={saturation:.2f},"
                    f"tpad=stop_mode=clone:stop_duration=1.0,trim=duration={sceneDur:.3f},setpts=PTS-STARTPTS,setsar=1[top{idx}]"
                )
            else:
                topPng = workDir / f"split_top_{idx}.png"
                if clipExists and clipType == "image":
                    _preparePhotoForFullScreen(Path(clipPathStr), topPng, width, halfH, zoomFactor)
                else:
                    _generateSceneBackground(topPng, width, halfH, ["#1C1917", "#292524"], accentHex, idx)
                inputs.extend(["-loop", "1", "-t", f"{sceneDur:.3f}", "-i", str(topPng)])
                filterParts.append(
                    f"[{topIdx}:v]fps={fps},crop={width}:{halfH}:x='(iw-{width})/2':y='(ih-{halfH})/2',"
                    f"trim=duration={sceneDur:.3f},setpts=PTS-STARTPTS,setsar=1[top{idx}]"
                )

            # 下半屏优先取对比镜头（如果绑定了 secondaryClipFilePath）否则用同镜头放大特写
            botPathStr = str(scene.get("secondaryClipFilePath") or clipPathStr)
            botType = str(scene.get("secondaryClipAssetType") or clipType)
            botExists = bool(botPathStr and Path(botPathStr).exists())
            botIdx = nextIdx
            nextIdx += 1
            if botExists and botType == "video":
                srcReadDur = sceneDur * max(speedFactor, 1.0) + 1.0
                inputs.extend(["-stream_loop", "-1", "-t", f"{srcReadDur:.3f}", "-i", botPathStr])
                filterParts.append(
                    f"[{botIdx}:v]setpts=(PTS-STARTPTS)/{speedFactor:.3f},fps={fps},"
                    f"scale={int(width * 1.1)}:{int(halfH * 1.1)}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{halfH},tpad=stop_mode=clone:stop_duration=1.0,"
                    f"trim=duration={sceneDur:.3f},setpts=PTS-STARTPTS,setsar=1[bot{idx}]"
                )
            else:
                botPng = workDir / f"split_bot_{idx}.png"
                if botExists and botType == "image":
                    _preparePhotoForFullScreen(Path(botPathStr), botPng, width, halfH, zoomFactor + 0.08)
                else:
                    _generateSceneBackground(botPng, width, halfH, ["#0F172A", "#1E293B"], accentHex, idx + 2)
                inputs.extend(["-loop", "1", "-t", f"{sceneDur:.3f}", "-i", str(botPng)])
                filterParts.append(
                    f"[{botIdx}:v]fps={fps},crop={width}:{halfH}:x='(iw-{width})/2':y='(ih-{halfH})/2',"
                    f"trim=duration={sceneDur:.3f},setpts=PTS-STARTPTS,setsar=1[bot{idx}]"
                )
            filterParts.append(f"[top{idx}][bot{idx}]vstack=inputs=2{bgLabel}")
        else:
            srcIdx = nextIdx
            nextIdx += 1
            if clipExists and clipType == "video":
                # 真实实拍视频 + 矩阵去重微扰动（先按变速补偿预读，再精裁至精确分镜时长，防止 xfade 偏移截断）
                scaledW = int(width * zoomFactor)
                scaledH = int(height * zoomFactor)
                srcReadDur = sceneDur * max(speedFactor, 1.0) + 1.0
                inputs.extend(["-stream_loop", "-1", "-t", f"{srcReadDur:.3f}", "-i", clipPathStr])
                filterParts.append(
                    f"[{srcIdx}:v]setpts=(PTS-STARTPTS)/{speedFactor:.3f},fps={fps},"
                    f"scale={scaledW}:{scaledH}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{height}:x='(iw-{width})/2':y='(ih-{height})/2',"
                    f"eq=brightness={brightness:.3f}:saturation={saturation:.2f},"
                    f"tpad=stop_mode=clone:stop_duration=1.0,trim=duration={sceneDur:.3f},setpts=PTS-STARTPTS,setsar=1{bgLabel}"
                )
            else:
                bgPng = workDir / f"full_bg_{idx}.png"
                if clipExists and clipType == "image":
                    _preparePhotoForFullScreen(Path(clipPathStr), bgPng, width, height, zoomFactor)
                else:
                    palette = scene.get("bgPalette") or ["#18181B", "#27272A"]
                    _generateSceneBackground(bgPng, width, height, palette, accentHex, idx)
                inputs.extend(["-loop", "1", "-t", f"{sceneDur:.3f}", "-i", str(bgPng)])
                driftX = f"(iw-{width})/2 + ((iw-{width})/3)*sin(t*0.65+{idx})"
                driftY = f"(ih-{height})/2 + ((ih-{height})/3)*cos(t*0.5+{idx})"
                filterParts.append(
                    f"[{srcIdx}:v]fps={fps},crop={width}:{height}:x='{driftX}':y='{driftY}',"
                    f"eq=brightness={brightness:.3f}:saturation={saturation:.2f},"
                    f"trim=duration={sceneDur:.3f},setpts=PTS-STARTPTS,setsar=1{bgLabel}"
                )

        # B. 叠加顶部无遮挡钩子条与轻量价格微标
        chromePng = workDir / f"chrome_{idx}.png"
        _renderTopChromeOverlay(
            outputPath=chromePng,
            width=width,
            height=height,
            templateId=templateId,
            headline=str(scene.get("headline") or productTitle[:16]),
            priceLabel=priceLabel,
            badgeText=str(scene.get("badgeText") or ""),
            accentHex=accentHex,
        )
        chromeIdx = nextIdx
        nextIdx += 1
        inputs.extend(["-loop", "1", "-t", f"{sceneDur:.3f}", "-i", str(chromePng)])
        currStream = f"[ch{idx}]"
        filterParts.append(f"{bgLabel}[{chromeIdx}:v]overlay=0:0:shortest=1{currStream}")

        # C. 逐句粗描边无黑箱动态卡点字幕
        phrases = _splitCaptionPhrases(str(scene["narration"]))
        totalChars = sum(max(len(p), 1) for p in phrases)
        cursorT = 0.0
        for pIdx, phrase in enumerate(phrases):
            subPng = workDir / f"subv2_{idx}_{pIdx}.png"
            _renderCleanStrokeSubtitle(
                outputPath=subPng,
                width=width,
                height=height,
                phraseText=phrase,
                isHighlightYellow=(templateId != "cleanFullScreenV2"),
            )
            subIdx = nextIdx
            nextIdx += 1
            inputs.extend(["-loop", "1", "-t", f"{sceneDur:.3f}", "-i", str(subPng)])

            segSpan = sceneDur * (max(len(phrase), 1) / totalChars)
            tStart = cursorT
            tEnd = sceneDur if pIdx == len(phrases) - 1 else min(sceneDur, cursorT + segSpan)
            cursorT = tEnd

            isLast = pIdx == len(phrases) - 1
            nextStream = f"[v{idx}]" if isLast else f"[sv2_{idx}_{pIdx}]"
            fmtSuffix = ",format=yuv420p" if isLast else ""
            filterParts.append(
                f"{currStream}[{subIdx}:v]overlay=0:0:shortest=1:"
                f"enable='between(t,{tStart:.2f},{tEnd:.2f})'{fmtSuffix}{nextStream}"
            )
            currStream = nextStream
            totalCaptions += 1

    # 2. 多镜头 xfade 转场串联
    if sceneCount == 1:
        finalVideoLabel = "[v0]"
    else:
        prevLabel = "[v0]"
        elapsed = alignedDurations[0]
        for idx in range(1, sceneCount):
            offset = max(0.2, elapsed - transitionSec)
            trans = str(scenes[idx - 1].get("transitionOut") or "fade")
            outLabel = f"[xf{idx}]"
            filterParts.append(
                f"{prevLabel}[v{idx}]xfade=transition={trans}:duration={transitionSec:.2f}:offset={offset:.2f}{outLabel}"
            )
            prevLabel = outLabel
            elapsed = offset + alignedDurations[idx]
        finalVideoLabel = prevLabel

    # 3. 音频闪避混音与响度标准化（优先使用曲库真实 BGM 音频，未上传时兜底内置合成节拍）
    voiceIdx = nextIdx
    bgmIdx = nextIdx + 1
    useRealBgm = bool(bgmTrackPath and bgmTrackPath.exists())
    if useRealBgm:
        inputs.extend(
            [
                "-i",
                str(audioRes.voiceTrackPath),
                "-stream_loop",
                "-1",
                "-t",
                f"{totalDurationSec + 0.5:.2f}",
                "-i",
                str(bgmTrackPath),
            ]
        )
        bgmDisplay = bgmTrackLabel or bgmTrackPath.name
        bgmPreFilter = f"[{bgmIdx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=0.35[bgm_norm]"
        bgmInputLabel = "[bgm_norm]"
    else:
        bgmPath = workDir / "bgm_v2.wav"
        _synthesizeBgmTrack(bgmPath, totalDurationSec + 0.5, bgmTone)
        inputs.extend(["-i", str(audioRes.voiceTrackPath), "-i", str(bgmPath)])
        bgmDisplay = f"synth:{bgmTone}"
        bgmPreFilter = ""
        bgmInputLabel = f"[{bgmIdx}:a]"

    filterParts.append(f"[{voiceIdx}:a]asplit=2[voice_main][voice_sc]")
    if bgmPreFilter:
        filterParts.append(bgmPreFilter)
    filterParts.append(
        f"{bgmInputLabel}[voice_sc]sidechaincompress=threshold=0.05:ratio=6:attack=25:release=240[bgm_ducked]"
    )
    filterParts.append(
        "[voice_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2,"
        "loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
    )

    filterComplex = ";\n".join(filterParts)
    command = [
        settings.ffmpegBin,
        "-y",
        *inputs,
        "-filter_complex",
        filterComplex,
        "-map",
        finalVideoLabel,
        "-map",
        "[aout]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "22",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        "-t",
        f"{totalDurationSec:.2f}",
        str(outputVideoPath),
    ]

    display = (
        f"ffmpeg -y [V2无遮挡:{templateId} | 实拍镜头x{realClipCount} | {totalCaptions}句粗描边动态字幕 | "
        f"BGM:{bgmDisplay} | 去重:{speedFactor:.2f}x/{zoomFactor:.2f}x | 语音:{audioRes.providerUsed}] -> {outputVideoPath.name}"
    )

    return V2CompiledPlan(
        command=command,
        commandDisplay=display,
        filterComplex=filterComplex,
        outputVideoPath=outputVideoPath,
        outputCoverPath=outputCoverPath,
        totalDurationSec=round(totalDurationSec, 2),
        voiceProviderUsed=audioRes.providerUsed,
        realClipCount=realClipCount,
    )


def executeV2RenderPlan(plan: V2CompiledPlan) -> tuple[int, dict]:
    """执行 V2 矩阵渲染并完成封面抽取与 ffprobe 成片质检"""
    start = time.perf_counter()
    proc = subprocess.run(plan.command, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        errTail = "\n".join(proc.stderr.splitlines()[-12:])
        raise RuntimeError(f"FFmpeg V2 渲染失败 (code={proc.returncode}): {errTail}")

    extractCoverFrame(plan.outputVideoPath, plan.outputCoverPath)
    qc = probeVideoQuality(
        plan.outputVideoPath,
        voiceProvider=plan.voiceProviderUsed,
        realAssetCount=plan.realClipCount,
    )
    elapsedMs = int((time.perf_counter() - start) * 1000)
    return elapsedMs, qc
