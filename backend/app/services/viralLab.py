"""爆款拆解与 AI 脚本批量裂变服务

负责：
1. 参考爆款口播文本的四段式结构拆解（Hook / 痛点 / 实测演示 / 转化引导 CTA）
2. 基于商品卖点与参考结构批量裂变多风格带货脚本并生成声明式分镜 DSL
3. 广告法高频违禁词自动检测与合规替换
"""

import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Product, ReferenceBreakdown, RenderTask, ScriptVariant
from app.models.schemas import (
    AudioConfig,
    BreakdownRequest,
    PublishKitResponse,
    SceneItem,
    SceneOverlay,
    ScriptGenerateRequest,
    StoryboardDsl,
    VideoResolution,
)
from app.providers.llmProvider import llmRouter, resolveActiveLlmConfig
from app.services.strategyEngine import computeWinningGeneProfile


# 广告法极限词与高危词替换词典
COMPLIANCE_REPLACEMENTS: dict[str, str] = {
    "第一": "热销前列",
    "最便宜": "超值划算",
    "全网最低": "性价比拉满",
    "绝对": "确实",
    "100%": "高比例",
    "根治": "改善",
    "秒杀一切": "表现出色",
    "国家级": "高标准",
    "永久": "长效",
}

# 各风格对应的色彩面板与镜头转场配置
STYLE_VISUAL_PRESETS: dict[str, dict] = {
    "痛点反转": {
        "accent": "#EA580C",
        "palettes": [
            ["#1C1917", "#431407"],
            ["#1E1B4B", "#312E81"],
            ["#0F172A", "#1E293B"],
            ["#27272A", "#7C2D12"],
        ],
        "transition": "wipeleft",
    },
    "实测对比": {
        "accent": "#0284C7",
        "palettes": [
            ["#0F172A", "#0C4A6E"],
            ["#18181B", "#27272A"],
            ["#064E3B", "#0F172A"],
            ["#1E293B", "#0369A1"],
        ],
        "transition": "slideup",
    },
    "场景安利": {
        "accent": "#15803D",
        "palettes": [
            ["#14532D", "#1E293B"],
            ["#1F2937", "#374151"],
            ["#064E3B", "#115E59"],
            ["#18181B", "#14532D"],
        ],
        "transition": "fade",
    },
}


def sanitizeComplianceText(text: str) -> tuple[str, list[dict]]:
    """扫描广告法高危词汇并执行安全替换，返回清理后文本及修改记录"""
    fixes: list[dict] = []
    sanitized = text
    for forbidden, safeWord in COMPLIANCE_REPLACEMENTS.items():
        if forbidden in sanitized:
            sanitized = sanitized.replace(forbidden, safeWord)
            fixes.append({"original": forbidden, "replaced": safeWord})
    return sanitized, fixes


def _heuristicBreakdown(rawTranscript: str) -> dict:
    """本地确定性四段式爆款结构拆解器（无 LLM Key 时的可靠兜底）"""
    sentences = [s.strip() for s in re.split(r"[。！？!?；;\n]+", rawTranscript) if s.strip()]
    if not sentences:
        sentences = [rawTranscript.strip()]

    total = len(sentences)
    hookText = sentences[0]
    ctaText = sentences[-1] if total >= 2 else "点击下方同款链接趁优惠直接入手"
    middle = sentences[1:-1] if total >= 3 else sentences[1:]
    splitIdx = max(1, len(middle) // 2)
    painText = "，".join(middle[:splitIdx]) if middle else "传统方案又贵又占地方，日常使用太折腾"
    demoText = "，".join(middle[splitIdx:]) if len(middle) > splitIdx else "实测小巧高效，随手一用立见效果"

    return {
        "pacingSummary": "前3秒强反差提问留人 → 中段痛点与实测递进 → 尾帧价格锚点促单",
        "recommendedDurationSec": 14.0,
        "segments": [
            {
                "role": "hook",
                "label": "00:00-00:03 黄金钩子 Hook",
                "text": hookText,
                "visualHint": "特写强冲突开场画面 + 大字高亮标题",
            },
            {
                "role": "painPoint",
                "label": "00:03-00:07 痛点放大",
                "text": painText,
                "visualHint": "旧方案痛点对比镜头，节奏加快",
            },
            {
                "role": "demo",
                "label": "00:07-00:11 卖点实测演示",
                "text": demoText,
                "visualHint": "核心卖点近景操作展示 + 卖点卡片贴片",
            },
            {
                "role": "cta",
                "label": "00:11-00:14 价格锚点与转化 CTA",
                "text": ctaText,
                "visualHint": "价格角标弹窗 + 明确行动引导口播",
            },
        ],
    }


async def analyzeReferenceMaterial(db: Session, req: BreakdownRequest) -> ReferenceBreakdown:
    """拆解参考爆款素材并落库"""
    product = db.get(Product, req.productId)
    if not product:
        raise ValueError(f"商品不存在: {req.productId}")

    llmResult = await llmRouter.generateJson(
        systemPrompt=(
            "你是资深短视频带货分镜分析师。请将参考口播文本拆解为严格 JSON，"
            "包含字段 pacingSummary(字符串), recommendedDurationSec(数字), segments(包含4个对象数组，"
            "每个对象有 role[hook/painPoint/demo/cta], label, text, visualHint)。"
        ),
        userPrompt=f"目标商品：{product.title}\n参考口播：\n{req.rawTranscript}",
    )

    analysis = llmResult if (llmResult and isinstance(llmResult.get("segments"), list)) else _heuristicBreakdown(req.rawTranscript)

    record = ReferenceBreakdown(
        productId=req.productId,
        sourceLabel=req.sourceLabel,
        rawTranscript=req.rawTranscript,
        storyboardAnalysis=analysis,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def _detectVideoSceneCuts(videoPath: Path) -> tuple[float, list[float]]:
    """使用 ffprobe 与 FFmpeg scene 镜头变化滤镜提取真实视频总时长和切镜时间戳"""
    durationSec = 12.0
    ffprobePath = shutil.which(settings.ffprobeBin)
    if ffprobePath:
        try:
            probe = subprocess.run(
                [ffprobePath, "-v", "quiet", "-print_format", "json", "-show_format", str(videoPath)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if probe.returncode == 0 and probe.stdout:
                durationSec = max(2.0, round(float(json.loads(probe.stdout).get("format", {}).get("duration", 12.0)), 2))
        except Exception:
            pass

    cuts: list[float] = [0.0]
    try:
        res = subprocess.run(
            [
                settings.ffmpegBin,
                "-hide_banner",
                "-i",
                str(videoPath),
                "-vf",
                "select='gt(scene,0.28)',showinfo",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        for match in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", res.stderr):
            ts = round(float(match.group(1)), 2)
            if ts - cuts[-1] >= 1.2 and ts < durationSec - 0.5:
                cuts.append(ts)
            if len(cuts) >= 6:
                break
    except Exception:
        pass

    return durationSec, cuts


async def _tryTranscribeAudioViaApi(wavPath: Path) -> str | None:
    """若当前激活的模型厂商支持 OpenAI 兼容 Whisper 音频转写接口，则自动调用转写口播全文"""
    cfg = resolveActiveLlmConfig()
    if not cfg or cfg.protocol != "openai" or not wavPath.exists():
        return None
    # 仅向明确支持 /audio/transcriptions 的兼容接口尝试转写
    if cfg.providerId not in {"openai", "siliconflow", "custom"}:
        return None
    url = f"{cfg.apiBase.rstrip('/')}/audio/transcriptions"
    modelName = "FunAudioLLM/SenseVoiceSmall" if cfg.providerId == "siliconflow" else "whisper-1"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            with wavPath.open("rb") as f:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {cfg.apiKey}"},
                    data={"model": modelName},
                    files={"file": ("audio.wav", f, "audio/wav")},
                )
            if resp.status_code == 200:
                text = str(resp.json().get("text", "")).strip()
                if len(text) >= 6:
                    return text
    except Exception:
        return None
    return None


async def analyzeReferenceVideo(
    db: Session,
    productId: str,
    fileName: str,
    fileBytes: bytes,
    hintTranscript: str = "",
) -> ReferenceBreakdown:
    """上传参考爆款视频/音频，自动执行 FFmpeg 音轨抽取、镜头切点检测、ASR 转写与四段式拆解"""
    product = db.get(Product, productId)
    if not product:
        raise ValueError(f"商品不存在: {productId}")

    with tempfile.TemporaryDirectory(prefix="merchflow_ref_") as tmpDir:
        tmpPath = Path(tmpDir)
        ext = Path(fileName).suffix.lower() or ".mp4"
        mediaPath = tmpPath / f"reference{ext}"
        mediaPath.write_bytes(fileBytes)

        durationSec, sceneCuts = _detectVideoSceneCuts(mediaPath)

        # 提取 16kHz 单声道 WAV 音轨用于 ASR 转写
        wavPath = tmpPath / "extracted_audio.wav"
        subprocess.run(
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
                str(wavPath),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )

        asrText = await _tryTranscribeAudioViaApi(wavPath)
        finalTranscript = asrText or hintTranscript.strip()
        transcriptSource = "ASR 自动语音转写" if asrText else ("人工补充口播 + 视频镜头切点解析" if hintTranscript.strip() else "FFmpeg 镜头节奏自动拆解")

        if not finalTranscript:
            pointsText = "，".join((product.sellingPoints or ["轻巧高效", "性价比高"])[:2])
            finalTranscript = (
                f"前3秒强视觉切入展示{product.title[:12]}！告别旧款繁琐体验，实测{pointsText}，"
                f"今天限时只要¥{product.price:.1f}，点击下方链接直接入手！"
            )

        breakdown = await analyzeReferenceMaterial(
            db,
            BreakdownRequest(
                productId=productId,
                sourceLabel=f"{fileName}（{durationSec}s · {len(sceneCuts)}个镜头切点）",
                rawTranscript=finalTranscript,
            ),
        )
        # 补充真实视频解析出的时间轴镜头切点元数据
        analysis = dict(breakdown.storyboardAnalysis or {})
        analysis["videoMeta"] = {
            "fileName": fileName,
            "durationSec": durationSec,
            "detectedSceneCuts": sceneCuts,
            "transcriptSource": transcriptSource,
        }
        analysis["recommendedDurationSec"] = durationSec
        breakdown.storyboardAnalysis = analysis
        db.commit()
        db.refresh(breakdown)
        return breakdown


async def generatePublishKit(db: Session, renderTaskId: str) -> PublishKitResponse:
    """为已完成渲染的成片自动生成 3 组高点击发布标题、精准话题标签与挂品摘要"""
    task = db.get(RenderTask, renderTaskId)
    if not task:
        raise ValueError(f"渲染任务不存在: {renderTaskId}")
    product = db.get(Product, task.productId)
    script = db.get(ScriptVariant, task.scriptId)
    if not product or not script:
        raise ValueError("关联商品或脚本不存在")

    points = product.sellingPoints or ["高性价比", "实测好用"]
    shortName = product.title[:16]

    llmResult = await llmRouter.generateJson(
        systemPrompt=(
            "你是短视频电商运营专家。请输出严格 JSON："
            "{\"recommendedTitles\": [3条20-35字高点击带货标题], "
            "\"recommendedHashtags\": [5个不含#号的精准话题词], "
            "\"productAnchorSummary\": \"1句话挂品卖点卡片摘要\"}。"
        ),
        userPrompt=f"商品：{product.title}（¥{product.price:.1f}，佣金 {product.commissionRate}%），卖点：{', '.join(points)}，视频风格：{script.styleTag}",
    )

    if llmResult and isinstance(llmResult.get("recommendedTitles"), list) and len(llmResult["recommendedTitles"]) >= 2:
        titles = [str(t).strip() for t in llmResult["recommendedTitles"][:3] if str(t).strip()]
        tags = [str(t).replace("#", "").strip() for t in llmResult.get("recommendedHashtags", [])[:6] if str(t).strip()]
        anchor = str(llmResult.get("productAnchorSummary", "")).strip() or f"{shortName} · ¥{product.price:.1f}"
    else:
        titles = [
            f"早买早享受！¥{product.price:.1f}的{shortName}实测居然这么能打？",
            f"后悔没早点换！{points[0]}，{shortName}真实使用一周反馈",
            f"别再花冤枉钱了！这款{product.category}爆款{points[0]}，一杯奶茶钱带走",
        ]
        tags = [product.category, "好物推荐", "高性价比好物", script.styleTag, "居家必备"]
        anchor = f"{shortName} | 限时 ¥{product.price:.1f} | {points[0]}"

    return PublishKitResponse(
        renderTaskId=renderTaskId,
        productTitle=product.title,
        recommendedTitles=titles,
        recommendedHashtags=tags,
        productAnchorSummary=anchor,
    )


def _buildLocalScenesForStyle(product: Product, styleTag: str, index: int) -> list[dict]:
    """按不同带货风格生成四段式口播分镜（确保每条变体话术、节奏、卖点侧重存在明显差异）"""
    points = product.sellingPoints or ["轻巧好用", "高性价比", "上手即用"]
    p1 = points[0]
    p2 = points[1] if len(points) > 1 else points[0]
    p3 = points[2] if len(points) > 2 else f"只需 ¥{product.price:.1f} 轻松带走"
    shortTitle = product.title[:16]

    if styleTag == "痛点反转":
        return [
            {
                "role": "hook",
                "headline": f"别再踩坑买贵的 {shortTitle}",
                "badgeText": f"痛点反转 #{index + 1}",
                "narration": f"还在为老款占地方又难用发愁？看看这件 {shortTitle}，用一次直接真香！",
                "visualQuery": "痛点对比开场特写",
                "durationSec": 3.4,
            },
            {
                "role": "painPoint",
                "headline": "省心省力才是真刚需",
                "badgeText": "核心卖点 01",
                "narration": f"以前花大几百买的笨重工具总吃灰，换上它直接做到 {p1}，效率翻倍。",
                "visualQuery": "痛点痛击与功能演示",
                "durationSec": 3.6,
            },
            {
                "role": "demo",
                "headline": p2[:16],
                "badgeText": "实测亮点 02",
                "narration": f"而且细节拉满，支持 {p2}，还能 {p3}，难怪全网回购率这么高。",
                "visualQuery": "近景实测细节展示",
                "durationSec": 3.6,
            },
            {
                "role": "cta",
                "headline": f"限时福利价 ¥{product.price:.1f}",
                "badgeText": f"¥{product.price:.1f} 闭眼入",
                "narration": f"今天不要大几百，只要 ¥{product.price:.1f} 直接带回家，点左下角趁库存还在赶紧冲！",
                "visualQuery": "价格锚点卡片收尾",
                "durationSec": 3.4,
            },
        ]

    if styleTag == "实测对比":
        return [
            {
                "role": "hook",
                "headline": f"¥{product.price:.1f} 真能打过百元款？",
                "badgeText": f"硬核实测 #{index + 1}",
                "narration": f"花 ¥{product.price:.1f} 买回来的 {shortTitle}，实测对比完我彻底服了！",
                "visualQuery": "左右分屏价格对比开场",
                "durationSec": 3.4,
            },
            {
                "role": "painPoint",
                "headline": "先看最核心的体验差距",
                "badgeText": "实测维度 01",
                "narration": f"普通款经常半路掉链子，这款实测表现很稳，直接实现 {p1}。",
                "visualQuery": "细节参数实拍对比",
                "durationSec": 3.6,
            },
            {
                "role": "demo",
                "headline": p2[:16],
                "badgeText": "实测维度 02",
                "narration": f"更惊喜的是 {p2}，加上 {p3}，日常高频使用完全挑不出毛病。",
                "visualQuery": "连续使用过程实拍",
                "durationSec": 3.6,
            },
            {
                "role": "cta",
                "headline": f"高性价比实测通过 ¥{product.price:.1f}",
                "badgeText": f"评分 {product.shopRating:.2f}",
                "narration": f"店铺口碑高达 {product.shopRating:.2f} 分，同款 ¥{product.price:.1f} 放下方链接了，需要的直接拍。",
                "visualQuery": "口碑评分与链接引导",
                "durationSec": 3.4,
            },
        ]

    # 场景安利（默认第三风格）
    return [
        {
            "role": "hook",
            "headline": f"提升幸福感的 {product.category} 好物",
            "badgeText": f"自用安利 #{index + 1}",
            "narration": f"最近办公室和家里被问爆的 {shortTitle}，真的早买早享受！",
            "visualQuery": "高颜值生活场景开场",
            "durationSec": 3.4,
        },
        {
            "role": "painPoint",
            "headline": p1[:16],
            "badgeText": "日常场景 01",
            "narration": f"每天下班累到不想动，随手用它就能 {p1}，省下大把时间。",
            "visualQuery": "居家桌面实操画面",
            "durationSec": 3.6,
        },
        {
            "role": "demo",
            "headline": p2[:16],
            "badgeText": "细节加分 02",
            "narration": f"最戳我的设计是 {p2}，而且 {p3}，颜值和实用性同时在线。",
            "visualQuery": "细节特写慢动作",
            "durationSec": 3.6,
        },
        {
            "role": "cta",
            "headline": f"一杯奶茶钱搞定 ¥{product.price:.1f}",
            "badgeText": f"限时 ¥{product.price:.1f}",
            "narration": f"只要 ¥{product.price:.1f} 就能提升每天生活质感，链接挂在下方了，姐妹们按需入手！",
            "visualQuery": "温馨成品展示+价格标",
            "durationSec": 3.4,
        },
    ]


async def generateScriptVariants(db: Session, req: ScriptGenerateRequest) -> list[ScriptVariant]:
    """根据商品与参考拆解结果，批量裂变多条带货脚本与声明式分镜 DSL"""
    product = db.get(Product, req.productId)
    if not product:
        raise ValueError(f"商品不存在: {req.productId}")

    styles = list(req.styles or ["痛点反转", "实测对比", "场景安利"])
    geneProfile = computeWinningGeneProfile(db) if req.useWinningGene else None
    # 开启数据基因反哺时，自动把历史实盘 ROI 最高的风格前置优先排产
    if geneProfile and geneProfile.totalRecords > 0 and geneProfile.topStyleTag in styles:
        styles = [geneProfile.topStyleTag] + [s for s in styles if s != geneProfile.topStyleTag]

    created: list[ScriptVariant] = []

    for idx in range(req.count):
        styleTag = styles[idx % len(styles)]
        preset = STYLE_VISUAL_PRESETS.get(styleTag, STYLE_VISUAL_PRESETS["痛点反转"])

        # 尝试调用外部 LLM；若开启数据基因反哺，自动将历史高 ROI 钩子与风格注入 Prompt
        geneHint = (
            f"\n【历史投放高转化基因反哺】{geneProfile.promptInjectionPreview}"
            if (geneProfile and geneProfile.totalRecords > 0)
            else ""
        )
        llmScenes: list[dict] | None = None
        if llmRouter.isConfigured():
            llmResp = await llmRouter.generateJson(
                systemPrompt=(
                    "你是电商短视频带货编剧。输出 JSON：{\"scenes\": [4个分镜对象]}，"
                    "每个分镜包含 role(hook/painPoint/demo/cta), headline(<=16字), badgeText(<=10字), "
                    "narration(20-45字口播), visualQuery(镜头描述), durationSec(3.2-4.0)。"
                ),
                userPrompt=(
                    f"商品：{product.title}，售价 ¥{product.price:.1f}，卖点：{', '.join(product.sellingPoints)}。"
                    f"请生成第 {idx + 1} 条【{styleTag}】风格带货脚本，与前一条保持差异化。{geneHint}"
                ),
            )
            if llmResp and isinstance(llmResp.get("scenes"), list) and len(llmResp["scenes"]) >= 2:
                llmScenes = llmResp["scenes"]

        rawScenes = llmScenes or _buildLocalScenesForStyle(product, styleTag, idx)
        # 本地引擎模式下，若开启高转化基因反哺，在首条脚本角标标注“高ROI基因加持”
        if geneProfile and geneProfile.totalRecords > 0 and idx == 0 and rawScenes:
            rawScenes[0]["badgeText"] = f"高ROI基因·{styleTag}"

        allFixes: list[dict] = []
        dslScenes: list[SceneItem] = []
        totalDuration = 0.0

        for sIdx, scene in enumerate(rawScenes):
            narration = str(scene.get("narration", "")).strip()
            headline = str(scene.get("headline", "")).strip()
            if req.enableComplianceFilter:
                narration, nFixes = sanitizeComplianceText(narration)
                headline, hFixes = sanitizeComplianceText(headline)
                allFixes.extend(nFixes)
                allFixes.extend(hFixes)

            durationSec = float(scene.get("durationSec", 3.5))
            totalDuration += durationSec
            palette = preset["palettes"][sIdx % len(preset["palettes"])]
            role = scene.get("role", "demo")
            if role not in {"hook", "painPoint", "demo", "cta"}:
                role = "demo"

            dslScenes.append(
                SceneItem(
                    sceneId=f"scene_{sIdx + 1}",
                    role=role,
                    durationSec=durationSec,
                    narration=narration,
                    visualQuery=str(scene.get("visualQuery", "")),
                    bgPalette=palette,
                    overlay=SceneOverlay(
                        badgeText=str(scene.get("badgeText", "")),
                        headline=headline,
                        accentColor=preset["accent"],
                        subtitleStyle="boldHighlight" if req.templateId == "commerceHighlightV1" else "cleanBar",
                    ),
                    transitionOut=preset["transition"],
                )
            )

        dsl = StoryboardDsl(
            templateId=req.templateId,
            productTitle=product.title,
            priceLabel=f"¥{product.price:.1f}",
            resolution=VideoResolution(),
            audio=AudioConfig(),
            scenes=dslScenes,
        )

        variant = ScriptVariant(
            productId=product.id,
            breakdownId=req.breakdownId,
            title=f"{product.title[:14]} · {styleTag}版 #{idx + 1}",
            styleTag=styleTag,
            estimatedDurationSec=round(totalDuration, 1),
            scenesDsl=dsl.model_dump(),
            complianceStatus="fixed" if allFixes else "passed",
            complianceFixes=allFixes,
        )
        db.add(variant)
        created.append(variant)

    db.commit()
    for item in created:
        db.refresh(item)
    return created


def listBreakdowns(db: Session, productId: str | None = None) -> list[ReferenceBreakdown]:
    """查询爆款拆解历史记录"""
    stmt = select(ReferenceBreakdown)
    if productId:
        stmt = stmt.where(ReferenceBreakdown.productId == productId)
    stmt = stmt.order_by(desc(ReferenceBreakdown.createdAt))
    return list(db.scalars(stmt).all())


def listScripts(db: Session, productId: str | None = None) -> list[ScriptVariant]:
    """查询已生成的脚本变体"""
    stmt = select(ScriptVariant)
    if productId:
        stmt = stmt.where(ScriptVariant.productId == productId)
    stmt = stmt.order_by(desc(ScriptVariant.createdAt))
    return list(db.scalars(stmt).all())
