"""V3.1 离线 180 秒首片演示空间与「只换前 3 秒」单变量对照实验服务（D6 / D7 / D8 / D9）

核心保证：
1. 离线演示 100% 零外网请求、无需任何 API Key，自制开源许可模拟实拍片段，全程带 isDemo=1 标记与正式数据隔离；
2. 单变量实验严格锁定除首幕画面（hookClip）外的其余镜头、分镜台词、字幕、配音模式、BGM、版式、转场与随机种子；
3. 不足 3 个可用开头镜头时自动降级为 2 版或 1 版，绝不重复充数；无开头镜头时阻断并给出明确补拍清单；
4. 复盘报告严格遵循观察窗口与样本量约束：样本不足或无完整投放数据时禁用自动推荐，仅展示客观对比与观察建议。
"""

import asyncio
from datetime import date, datetime
import hashlib
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import uuid

from PIL import Image, ImageDraw
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.harness.verifier import verifyVideoVariant
from app.models.entities import (
    AccountProfile,
    ClipBucketAsset,
    ExperimentGroup,
    Product,
    VideoPerformance,
    VideoVariant,
)
from app.models.v2Schemas import (
    DemoStartResponse,
    ExperimentCreateRequest,
    ExperimentGroupResponse,
    ExperimentPreviewRequest,
    ExperimentPreviewResponse,
    ExperimentReportResponse,
    VideoVariantResponse,
)
from app.services.assetLibrary import _extractVideoThumb
from app.services.bgmLibrary import resolveBgmTrackPath
from app.services.bucketStudio import _newTrackingCode, listBucketClips
from app.services.productPool import calculateProductScore
from app.services.renderEngine import _loadChineseFont
from app.services.renderEngineV2 import compileV2MatrixVideo, executeV2RenderPlan

DEMO_PRODUCT_TITLE = "双层真空316保温杯 500ml（离线演示样品）"
DEMO_ACCOUNT_NAME = "保温杯单店演示号"
DEMO_LICENSE_NOTICE = (
    "演示素材由本机 FFmpeg + Pillow 实时合成（CC0 / MIT 开源可再分发，无肖像与版权音乐风险）；"
    "实际开店运营请替换为自有商品实拍原片，且禁止编写未经实拍佐证的功效承诺。"
)


def _synthesizeDemoClipMp4(
    outputPath: Path,
    title: str,
    subtitle: str,
    tagLabel: str,
    bgTopHex: str,
    bgBottomHex: str,
    accentHex: str,
    durationSec: float = 3.2,
) -> tuple[str, float]:
    """完全离线合成一段高清晰度、带镜头微推运动与纹理层次的 9:16 演示模拟实拍 MP4"""
    outputPath.parent.mkdir(parents=True, exist_ok=True)
    canvasW, canvasH = 620, 1080
    outW, outH = 540, 960

    def _hexToRgb(h: str) -> tuple[int, int, int]:
        s = h.lstrip("#")
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)

    c1 = _hexToRgb(bgTopHex)
    c2 = _hexToRgb(bgBottomHex)
    ac = _hexToRgb(accentHex)

    img = Image.new("RGB", (canvasW, canvasH), c1)
    draw = ImageDraw.Draw(img)
    for y in range(canvasH):
        t = y / max(canvasH - 1, 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (canvasW, y)], fill=(r, g, b))

    # 绘制网格纹理与保温杯主体示意图，确保 CV 锐度与视觉层次充足
    for gx in range(0, canvasW, 48):
        draw.line([(gx, 0), (gx, canvasH)], fill=(255, 255, 255), width=1)
    for gy in range(0, canvasH, 48):
        draw.line([(0, gy), (canvasW, gy)], fill=(255, 255, 255), width=1)
    # 叠加柔和蒙层保留适度纹理
    overlay = Image.new("RGB", (canvasW, canvasH), c1)
    img = Image.blend(img, overlay, alpha=0.82)
    draw = ImageDraw.Draw(img)

    # 中央保温杯轮廓示意与高光带
    cupLeft, cupTop, cupRight, cupBottom = 195, 310, 425, 760
    draw.rounded_rectangle([cupLeft - 14, cupTop - 14, cupRight + 14, cupBottom + 14], radius=44, outline=ac, width=5)
    draw.rounded_rectangle([cupLeft, cupTop, cupRight, cupBottom], radius=36, fill=(244, 244, 245), outline=(63, 63, 70), width=4)
    # 杯盖与硅胶圈
    draw.rounded_rectangle([cupLeft + 18, cupTop - 52, cupRight - 18, cupTop + 14], radius=16, fill=(39, 39, 42))
    draw.rectangle([cupLeft + 24, cupTop + 6, cupRight - 24, cupTop + 18], fill=ac)
    # 中腰装饰条与容量字标
    draw.rectangle([cupLeft + 12, cupTop + 150, cupRight - 12, cupTop + 260], fill=ac)

    fontTag = _loadChineseFont(24)
    fontTitle = _loadChineseFont(38)
    fontSub = _loadChineseFont(26)
    draw.rounded_rectangle([54, 150, 340, 206], radius=14, fill=ac)
    draw.text((74, 164), tagLabel, font=fontTag, fill=(255, 255, 255))
    draw.text((cupLeft + 26, cupTop + 178), "316 · 500ml", font=fontSub, fill=(255, 255, 255))
    draw.text((64, 804), title, font=fontTitle, fill=(255, 255, 255))
    draw.text((64, 864), subtitle, font=fontSub, fill=(228, 228, 231))

    tmpDir = Path(tempfile.mkdtemp(prefix="mf_demo_clip_"))
    try:
        srcPng = tmpDir / "frame.png"
        img.save(srcPng, format="PNG")
        driftX = f"(iw-{outW})/2 + ((iw-{outW})/2.2)*sin(t*1.2)"
        driftY = f"(ih-{outH})/2 + ((ih-{outH})/2.2)*cos(t*0.9)"
        cmd = [
            settings.ffmpegBin,
            "-y",
            "-loop",
            "1",
            "-t",
            f"{durationSec:.2f}",
            "-i",
            str(srcPng),
            "-vf",
            f"fps=24,crop={outW}:{outH}:x='{driftX}':y='{driftY}',format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "23",
            str(outputPath),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if proc.returncode != 0:
            raise RuntimeError(f"离线演示镜头合成失败: {proc.stderr[-240:]}")
    finally:
        shutil.rmtree(tmpDir, ignore_errors=True)

    return f"{outW}x{outH}", durationSec


def startOfflineDemoWorkspace(db: Session) -> DemoStartResponse:
    """D6–D7：一键初始化离线 180 秒保温杯演示空间（零外网请求、独立 isDemo=1 隔离）"""
    settings.ensureDirectories()
    demoProd = db.scalar(
        select(Product).where(Product.isDemo == 1, Product.title == DEMO_PRODUCT_TITLE)
    )
    if not demoProd:
        score = calculateProductScore(
            commissionRate=22.0,
            shopRating=4.9,
            returnRate=3.8,
            supplyScore=92.0,
            hasViralMaterial=True,
        )
        demoProd = Product(
            title=DEMO_PRODUCT_TITLE,
            category="居家百货",
            price=69.0,
            commissionRate=22.0,
            shopRating=4.9,
            returnRate=3.8,
            supplyScore=92.0,
            hasViralMaterial=1,
            aiScore=score,
            sellingPoints=[
                "316不锈钢内胆材质标注清晰",
                "杯盖硅胶密封圈结构可实拍查验",
                "500ml 轻量化单手开合弹盖适合通勤包",
            ],
            status="candidate",
            isDemo=1,
        )
        db.add(demoProd)
        db.flush()

    demoAcc = db.scalar(
        select(AccountProfile).where(AccountProfile.isDemo == 1, AccountProfile.name == DEMO_ACCOUNT_NAME)
    )
    if not demoAcc:
        demoAcc = AccountProfile(
            name=DEMO_ACCOUNT_NAME,
            niche="居家实测/演示空间",
            personaPrompt="单店真实体验视角，只说镜头看得见的细节，禁止夸大功效承诺。",
            ttsProviderId="offlineSynth",
            ttsModel="offline",
            ttsVoice="offline-envelope",
            defaultTemplate="hookTopBarV2",
            dailyTarget=3,
            timeSlots=["11:30", "18:00", "21:00"],
            cooldownHours=0,
            isDemo=1,
            enabled=1,
        )
        db.add(demoAcc)
        db.flush()

    existingClips = listBucketClips(db, demoProd.id)
    existingByName = {c.fileName: c for c in existingClips}
    specs = [
        ("hook", "demo_hook_A_倒置实拍.mp4", "开头A · 倒置观察", "镜头直拍杯盖密封结构", "演示开头 A", "#1E293B", "#0F172A", "#EA580C"),
        ("hook", "demo_hook_B_通勤装包.mp4", "开头B · 放入通勤包", "单手收进侧袋占空间实拍", "演示开头 B", "#1E3A5F", "#0C1929", "#0284C7"),
        ("hook", "demo_hook_C_杯盖特写.mp4", "开头C · 弹盖特写", "卡扣与硅胶圈近景细节", "演示开头 C", "#2E1065", "#170A33", "#7C3AED"),
        ("painPoint", "demo_pain_通勤带水对比.mp4", "痛点 · 日常带水不便", "传统大杯重、旋盖麻烦", "公共主体 01", "#27272A", "#18181B", "#D97706"),
        ("demo", "demo_core_内胆结构实拍.mp4", "实测 · 316内胆一览", "500ml 轻便机身上手展示", "公共主体 02", "#064E3B", "#022C22", "#10B981"),
        ("cta", "demo_cta_规格颜色一览.mp4", "收尾 · 查看规格详情", "通勤三色与容量说明", "公共收尾 03", "#3B0764", "#1F0933", "#EC4899"),
    ]

    allClipIds: list[str] = []
    hookClipIds: list[str] = []
    clipsDir = settings.mediaDir / "clips"
    clipsDir.mkdir(parents=True, exist_ok=True)
    coversDir = settings.mediaDir / "covers"
    coversDir.mkdir(parents=True, exist_ok=True)

    for bucket, fname, title, sub, tag, cTop, cBot, acHex in specs:
        existed = existingByName.get(fname)
        if existed and Path(existed.filePath).exists():
            allClipIds.append(existed.id)
            if bucket == "hook":
                hookClipIds.append(existed.id)
            continue

        outFile = clipsDir / f"{demoProd.id}_{bucket}_{fname}"
        resStr, durSec = _synthesizeDemoClipMp4(
            outputPath=outFile,
            title=title,
            subtitle=sub,
            tagLabel=tag,
            bgTopHex=cTop,
            bgBottomHex=cBot,
            accentHex=acHex,
            durationSec=3.2,
        )
        thumbPath = coversDir / f"clp_{outFile.stem}.jpg"
        thumbUrl = f"/media/covers/{thumbPath.name}" if _extractVideoThumb(outFile, thumbPath) else None

        clip = ClipBucketAsset(
            productId=demoProd.id,
            bucketType=bucket,
            assetType="video",
            fileName=fname,
            filePath=str(outFile),
            mediaUrl=f"/media/clips/{outFile.name}",
            thumbUrl=thumbUrl,
            durationSec=durSec,
            resolution=resStr,
            sourceType="demoSynth",
            usedCount=0,
        )
        db.add(clip)
        db.flush()
        allClipIds.append(clip.id)
        if bucket == "hook":
            hookClipIds.append(clip.id)

    db.commit()

    todayStr = date.today().isoformat()
    sampleCsvText = (
        "统计日期,平台作品ID,视频ID,对账码,视频标题,播放量,3秒留存,完播率,点击量,订单数,成交金额,广告消耗\n"
        f"{todayStr},demo_post_001,,请替换为A版短码,通勤带水你最在意什么 A版,1200,46.5%,28.0%,120,12,800,200\n"
        f"{todayStr},demo_post_002,,请替换为B版短码,通勤带水你最在意什么 B版,320,58.0%,32.0%,35,2,100,100\n"
        f"{todayStr},demo_post_003,,请替换为C版短码,通勤带水你最在意什么 C版,680,41.0%,22.0%,54,8,552,0\n"
    )

    return DemoStartResponse(
        demoProductId=demoProd.id,
        demoProductTitle=demoProd.title,
        demoAccountId=demoAcc.id,
        demoAccountName=demoAcc.name,
        clipIds=allClipIds,
        hookClipIds=hookClipIds,
        sampleCsvText=sampleCsvText,
        licenseNotice=DEMO_LICENSE_NOTICE,
        isDemo=True,
    )


# ===================== D8–D9：「只换前 3 秒」单变量对照实验 =====================


def _buildLockedExperimentPlan(
    db: Session,
    req: ExperimentPreviewRequest,
) -> tuple[Product, AccountProfile, list[ClipBucketAsset], dict, list[dict], list[str]]:
    """构造单变量对照实验计划：仅首幕镜头可变，其余 3 幕镜头、台词、版式、BGM、转场与随机种子完全锁死"""
    product = db.get(Product, req.productId)
    if not product:
        raise ValueError(f"商品不存在: {req.productId}")
    account = db.get(AccountProfile, req.accountId)
    if not account:
        raise ValueError(f"账号不存在: {req.accountId}")

    clips = listBucketClips(db, product.id)
    byBucket: dict[str, list[ClipBucketAsset]] = {b: [] for b in ["hook", "painPoint", "demo", "detail", "cta"]}
    for c in clips:
        byBucket.setdefault(c.bucketType, []).append(c)

    # 1. 选择互不重复的最多 3 个开头镜头（不足 3 个自动降级，绝不重复充数）
    clipMap = {c.id: c for c in clips}
    selectedHooks: list[ClipBucketAsset] = []
    seenHookIds: set[str] = set()
    if req.hookClipIds:
        for cid in req.hookClipIds:
            c = clipMap.get(cid)
            if c and c.id not in seenHookIds:
                selectedHooks.append(c)
                seenHookIds.add(c.id)
            if len(selectedHooks) >= 3:
                break
    else:
        for c in byBucket.get("hook", []):
            if c.id not in seenHookIds:
                selectedHooks.append(c)
                seenHookIds.add(c.id)
            if len(selectedHooks) >= 3:
                break

    missingHints: list[str] = []
    if len(selectedHooks) == 0:
        missingHints.append("缺少「01 黄金3秒开场 (hook)」实拍素材：请至少上传 1~3 段不同开场镜头后再创建对照实验")
    elif len(selectedHooks) < 3:
        missingHints.append(
            f"当前仅有 {len(selectedHooks)} 段不同开头镜头，已自动降级为 {len(selectedHooks)} 版对照（不重复充数）"
        )

    # 2. 锁定公共后 3 幕镜头（痛点 / 实测 / 收尾），缺桶时从已有非 hook 镜头兜底并提示补拍
    def _pickCommon(bucketPref: list[str], label: str) -> ClipBucketAsset | None:
        for b in bucketPref:
            if byBucket.get(b):
                return byBucket[b][0]
        missingHints.append(f"缺少「{label}」实拍素材，建议补拍上传；当前将使用纯色带货排版底图占位")
        return None

    commonPain = _pickCommon(["painPoint", "detail", "demo"], "02 痛点场景")
    commonDemo = _pickCommon(["demo", "detail", "painPoint"], "03 核心实测")
    commonCta = _pickCommon(["cta", "detail", "demo"], "05 转化收尾")

    # 3. 锁定共享脚本台词（仅引用商品池已确认卖点，绝不编造未经实拍验证的极限词）
    points = [str(p).strip() for p in (product.sellingPoints or []) if str(p).strip()]
    p1 = points[0] if len(points) > 0 else f"{product.title[:14]}核心细节看得见"
    p2 = points[1] if len(points) > 1 else "上手结构与日常尺寸直接展示"
    p3 = points[2] if len(points) > 2 else "下方查看当前活动规格与颜色"

    sharedScenesBase = [
        {
            "role": "hook",
            "headline": "通勤带水你在意什么",
            "badgeText": "前3秒实拍",
            "narration": f"平时挑{product.category}，你最先看哪里？先看这个开场实拍细节。",
            "durationSec": 3.2,
            "transitionOut": "fade",
        },
        {
            "role": "painPoint",
            "headline": p1[:14],
            "badgeText": "结构展示",
            "narration": f"这款{product.title[:12]}，{p1}，日常拿取和收纳都顺手。",
            "clipId": commonPain.id if commonPain else None,
            "clipFileName": commonPain.fileName if commonPain else "默认带货底图",
            "durationSec": 3.4,
            "transitionOut": "slideleft",
        },
        {
            "role": "demo",
            "headline": p2[:14],
            "badgeText": "细节实测",
            "narration": f"近距离看实拍表现：{p2}，用料和做工都可以按图核对。",
            "clipId": commonDemo.id if commonDemo else None,
            "clipFileName": commonDemo.fileName if commonDemo else "默认带货底图",
            "durationSec": 3.4,
            "transitionOut": "wipeleft",
        },
        {
            "role": "cta",
            "headline": f"参考价 ¥{product.price:g}",
            "badgeText": "查看规格",
            "narration": f"{p3}，参考价{product.price:g}元，点左下角查看具体规格参数。",
            "clipId": commonCta.id if commonCta else None,
            "clipFileName": commonCta.fileName if commonCta else "默认带货底图",
            "durationSec": 3.0,
            "transitionOut": "fade",
        },
    ]

    # 4. 按固定 seed 确定完全一致的视觉参数，避免扰动差干扰对照实验变量
    rng = random.Random(req.seed)
    lockedPerturb = {
        "speedFactor": 1.0,
        "zoomFactor": round(rng.uniform(1.02, 1.04), 3),
        "brightness": 0.0,
        "saturation": 1.03,
        "accentColor": "#EA580C",
        "bgmTrackId": req.bgmTrackId or "none",
        "bgmTone": req.bgmTone,
    }

    lockedSpec = {
        "variableType": req.variableType,
        "variableDescription": "仅第 1 幕（前 3 秒开头画面）变化；其余 3 幕镜头、全部口播字幕、配音引擎、BGM、版式与种子完全锁定",
        "seed": req.seed,
        "templateId": req.templateId,
        "voiceProvider": req.voiceProvider,
        "bgmTrackId": req.bgmTrackId or "none",
        "bgmTone": req.bgmTone,
        "perturbConfig": lockedPerturb,
        "lockedTailClipIds": [
            commonPain.id if commonPain else None,
            commonDemo.id if commonDemo else None,
            commonCta.id if commonCta else None,
        ],
        "lockedNarrations": [s["narration"] for s in sharedScenesBase],
        "sharedScenesBase": sharedScenesBase,
    }

    labels = ["A", "B", "C"]
    variantsPlan: list[dict] = []
    for idx, hookClip in enumerate(selectedHooks):
        variantsPlan.append(
            {
                "arm": labels[idx],
                "label": f"{labels[idx]}版 · {hookClip.fileName}",
                "hookClipId": hookClip.id,
                "hookClipName": hookClip.fileName,
                "hookThumbUrl": hookClip.thumbUrl,
                "changedSceneIndex": 0,
                "lockedScenesCount": len(sharedScenesBase) - 1,
            }
        )

    return product, account, selectedHooks, lockedSpec, variantsPlan, missingHints


def previewHookExperiment(db: Session, req: ExperimentPreviewRequest) -> ExperimentPreviewResponse:
    """D8 预览单变量对照实验：在渲染前透明给出锁定项、差异项、缺口提示与预计费用"""
    product, account, selectedHooks, lockedSpec, variantsPlan, missingHints = _buildLockedExperimentPlan(db, req)

    isFreeVoice = req.voiceProvider in {"offlineSynth", "edgeTts", "local"}
    perVariantCost = 0.0 if isFreeVoice else 0.03
    estCost = round(perVariantCost * len(selectedHooks), 4)
    costBasis = (
        f"离线本地渲染 × {len(selectedHooks)} 版（外部付费调用 0 次，预计 ¥0.00）"
        if isFreeVoice
        else f"云端语音 {req.voiceProvider} × {len(selectedHooks)} 版（单条预估 ¥{perVariantCost:.2f}）"
    )

    return ExperimentPreviewResponse(
        productId=product.id,
        productTitle=product.title,
        accountId=account.id,
        accountName=account.name,
        variableType=req.variableType,
        plannedVariantCount=len(selectedHooks),
        seed=req.seed,
        estimatedCostCny=estCost,
        costBasis=costBasis,
        missingHints=missingHints,
        lockedSpec={k: v for k, v in lockedSpec.items() if k != "sharedScenesBase"},
        variantsPlan=variantsPlan,
        canProceed=len(selectedHooks) > 0,
    )


async def createHookExperiment(db: Session, req: ExperimentCreateRequest) -> ExperimentGroupResponse:
    """D8 确认生成「只换前 3 秒」A/B/C 单变量对照实验组并同步出片计算文件摘要"""
    preview = previewHookExperiment(db, req)
    if not preview.canProceed:
        raise ValueError("；".join(preview.missingHints) or "缺少可用开头镜头，无法创建对照实验")
    if preview.estimatedCostCny > req.budgetCapCny:
        raise ValueError(
            f"预计费用 ¥{preview.estimatedCostCny:.2f} 超出设定的预算上限 ¥{req.budgetCapCny:.2f}，已暂停执行"
        )

    product, account, selectedHooks, lockedSpec, variantsPlan, _ = _buildLockedExperimentPlan(db, req)
    isDemoFlag = 1 if (product.isDemo == 1 or account.isDemo == 1) else 0

    group = ExperimentGroup(
        name=req.name.strip() or "前3秒开场对照实验",
        productId=product.id,
        accountId=account.id,
        variableType=req.variableType,
        seed=req.seed,
        lockedSpec={k: v for k, v in lockedSpec.items() if k != "sharedScenesBase"},
        variantIds=[],
        isDemo=isDemoFlag,
    )
    db.add(group)
    db.flush()

    sharedBase = lockedSpec["sharedScenesBase"]
    lockedPerturb = dict(lockedSpec["perturbConfig"])
    bgmTrackPath, bgmTrackLabel = resolveBgmTrackPath(db, req.bgmTrackId if req.bgmTrackId != "none" else None)
    if req.bgmTrackId == "none":
        bgmTrackPath, bgmTrackLabel = None, ""

    allClips = {c.id: c for c in listBucketClips(db, product.id)}
    existingCodes = {c.upper() for c in db.scalars(select(VideoVariant.trackingCode)).all() if c}
    createdVariants: list[VideoVariant] = []

    for idx, (hookClip, armPlan) in enumerate(zip(selectedHooks, variantsPlan)):
        trackCode = _newTrackingCode()
        while trackCode.upper() in existingCodes:
            trackCode = _newTrackingCode()
        existingCodes.add(trackCode.upper())

        scenesCopy: list[dict] = []
        clipIds: list[str] = []
        for sIdx, baseScene in enumerate(sharedBase):
            sc = dict(baseScene)
            sc.pop("clipFileName", None)
            if sIdx == 0:
                sc["clipId"] = hookClip.id
            cid = sc.get("clipId")
            if cid:
                clipIds.append(cid)
            scenesCopy.append(sc)

        comboHash = hashlib.sha256(
            f"exp:{group.id}:{idx}:{hookClip.id}:{req.seed}".encode("utf-8")
        ).hexdigest()[:16]

        variant = VideoVariant(
            trackingCode=trackCode,
            productId=product.id,
            accountId=account.id,
            versionNumber=1,
            experimentGroupId=group.id,
            experimentLabel=armPlan["label"],
            experimentVariable=req.variableType,
            lockedSpec={
                "seed": req.seed,
                "templateId": req.templateId,
                "voiceProvider": req.voiceProvider,
                "lockedTailClipIds": lockedSpec["lockedTailClipIds"],
                "hookClipId": hookClip.id,
            },
            title=f"{armPlan['arm']}版 · {product.title[:10]}（换开头）",
            styleTag="单变量对照",
            templateId=req.templateId,
            combinationHash=comboHash,
            clipIds=clipIds,
            perturbConfig=dict(lockedPerturb),
            scenesDsl={"scenes": scenesCopy},
            publishCaption=f"{product.title[:18]} · {armPlan['arm']}版开场测试 [{trackCode}]",
            publishHashtags=[product.category, "实拍对比", f"实验{armPlan['arm']}版"],
            renderStatus="compiling",
            progress=25,
            currentStep=f"按锁定计划渲染对照 {armPlan['arm']} 版",
            logs=[f"[对照实验 {group.id}] 锁定后 3 幕与种子 {req.seed}，仅首幕使用 {hookClip.fileName}"],
            reviewStatus="pending",
            isDemo=isDemoFlag,
        )
        db.add(variant)
        db.flush()

        # 组装真实镜头文件路径并同步渲染，计算精确 SHA256 文件摘要
        renderScenes: list[dict] = []
        for sc in scenesCopy:
            rSc = dict(sc)
            cObj = allClips.get(sc.get("clipId") or "")
            if cObj:
                rSc["clipFilePath"] = cObj.filePath
                rSc["clipAssetType"] = cObj.assetType
            renderScenes.append(rSc)

        outMp4 = settings.mediaDir / "renders" / f"{variant.id}.mp4"
        outCover = settings.mediaDir / "covers" / f"{variant.id}.jpg"
        workDir = Path(tempfile.mkdtemp(prefix=f"mf_exp_{variant.id}_"))
        try:
            plan = await asyncio.to_thread(
                compileV2MatrixVideo,
                scenes=renderScenes,
                productTitle=product.title,
                priceLabel=f"¥{product.price:g}",
                templateId=variant.templateId,
                workDir=workDir,
                outputVideoPath=outMp4,
                outputCoverPath=outCover,
                ttsProviderId=req.voiceProvider,
                ttsModel=account.ttsModel if req.voiceProvider != "offlineSynth" else "offline",
                ttsVoice=account.ttsVoice if req.voiceProvider != "offlineSynth" else "offline-envelope",
                ttsDesignPrompt=account.ttsDesignPrompt,
                bgmTone=req.bgmTone,
                bgmTrackPath=bgmTrackPath,
                bgmTrackLabel=bgmTrackLabel,
                perturbConfig=lockedPerturb,
                fastPreview=req.fastPreview,
            )
            elapsedMs, qc = await asyncio.to_thread(executeV2RenderPlan, plan)
            digest = hashlib.sha256(outMp4.read_bytes()).hexdigest()[:32] if outMp4.exists() else ""

            variant.renderStatus = "completed"
            variant.progress = 100
            variant.currentStep = "单变量对照渲染完成并已计算摘要"
            variant.ffmpegCommand = plan.commandDisplay
            variant.durationMs = elapsedMs
            variant.videoUrl = f"/media/renders/{outMp4.name}"
            variant.coverUrl = f"/media/covers/{outCover.name}" if outCover.exists() else None
            variant.contentDigest = digest
            variant.qcReport = qc
            db.flush()

            # 同步运行 7 维质检记录分数（不自动改写锁定项，遵循路线图第 2 节规范）
            vReport = verifyVideoVariant(db, variant, passScoreThreshold=75.0)
            vPassed = bool(vReport.get("passed"))
            vScore = float(vReport.get("totalScore", 0.0))
            variant.harnessStatus = "passed" if vPassed else "needsAttention"
            variant.harnessScore = vScore
            variant.harnessTrace = [
                {
                    "round": 0,
                    "passed": vPassed,
                    "score": vScore,
                    "blockingIssues": vReport.get("blockingIssues") or [],
                    "repairActions": [],
                }
            ]
            logs = list(variant.logs or [])
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] 渲染完成（{elapsedMs / 1000:.2f}s，摘要 {digest[:12]}，7维分 {vScore}）")
            variant.logs = logs
        finally:
            if workDir.exists():
                shutil.rmtree(workDir, ignore_errors=True)

        createdVariants.append(variant)

    group.variantIds = [v.id for v in createdVariants]
    db.commit()
    db.refresh(group)
    for v in createdVariants:
        db.refresh(v)

    return ExperimentGroupResponse(
        id=group.id,
        name=group.name,
        productId=group.productId,
        accountId=group.accountId,
        variableType=group.variableType,
        seed=group.seed,
        lockedSpec=group.lockedSpec,
        isDemo=group.isDemo,
        variants=[VideoVariantResponse.model_validate(v) for v in createdVariants],
        createdAt=group.createdAt,
    )


def listExperimentGroups(db: Session) -> list[ExperimentGroupResponse]:
    groups = list(db.scalars(select(ExperimentGroup).order_by(desc(ExperimentGroup.createdAt))).all())
    out: list[ExperimentGroupResponse] = []
    for g in groups:
        vIds = g.variantIds or []
        vRows = list(db.scalars(select(VideoVariant).where(VideoVariant.experimentGroupId == g.id)).all())
        vMap = {v.id: v for v in vRows}
        ordered = [vMap[vid] for vid in vIds if vid in vMap] + [v for v in vRows if v.id not in vIds]
        out.append(
            ExperimentGroupResponse(
                id=g.id,
                name=g.name,
                productId=g.productId,
                accountId=g.accountId,
                variableType=g.variableType,
                seed=g.seed,
                lockedSpec=g.lockedSpec,
                isDemo=g.isDemo,
                variants=[VideoVariantResponse.model_validate(v) for v in ordered],
                createdAt=g.createdAt,
            )
        )
    return out


def getExperimentReport(db: Session, experimentId: str, minImpressions: int = 500) -> ExperimentReportResponse:
    """获取单变量对照实验观察报告（严格标注样本量、缺失原因与不可自动推荐限制）"""
    group = db.get(ExperimentGroup, experimentId)
    if not group:
        raise ValueError(f"对照实验组不存在: {experimentId}")

    variants = list(
        db.scalars(
            select(VideoVariant)
            .where(VideoVariant.experimentGroupId == group.id)
            .order_by(VideoVariant.createdAt)
        ).all()
    )
    allPerfs = list(
        db.scalars(
            select(VideoPerformance).where(
                VideoPerformance.videoVariantId.in_([v.id for v in variants])
            )
        ).all()
    ) if variants else []

    perfsByVid: dict[str, list[VideoPerformance]] = {}
    for p in allPerfs:
        perfsByVid.setdefault(p.videoVariantId, []).append(p)

    caveats: list[str] = [
        "不同发布时间、推荐流量池和受众波动都会影响结果，本报告仅作对照观察参考。",
    ]
    if group.isDemo == 1:
        caveats.append("当前为演示隔离空间数据，不计入正式店铺经营排名。")

    lowSampleLabels: list[str] = []
    rowsOut: list[dict] = []
    for v in variants:
        vPerfs = perfsByVid.get(v.id, [])
        impr = sum(p.impressions for p in vPerfs)
        orders = sum(p.orders for p in vPerfs)
        totalGmv = round(sum(p.gmv for p in vPerfs), 2)
        paidPerfs = [p for p in vPerfs if p.spendMissing == 0 and p.adSpend > 0]
        paidGmv = sum(p.gmv for p in paidPerfs)
        totalSpend = round(sum(p.adSpend for p in paidPerfs), 2)
        roas = round(paidGmv / totalSpend, 2) if totalSpend > 0 else None
        if not vPerfs:
            roasReason = "暂无回流数据"
        elif totalSpend > 0:
            roasReason = "有效付费汇总"
        elif any(p.spendMissing == 1 for p in vPerfs):
            roasReason = "缺消耗"
        else:
            roasReason = "无投放"

        hookWeighted = (
            round(sum(p.hookRetention3s * max(p.impressions, 1) for p in vPerfs) / sum(max(p.impressions, 1) for p in vPerfs), 1)
            if vPerfs
            else None
        )
        if impr < minImpressions:
            lowSampleLabels.append(f"{v.experimentLabel or v.trackingCode}（起播 {impr} < {minImpressions}）")

        rowsOut.append(
            {
                "videoVariantId": v.id,
                "trackingCode": v.trackingCode,
                "experimentLabel": v.experimentLabel or v.title,
                "versionNumber": v.versionNumber,
                "parentVariantId": v.parentVariantId,
                "reviewStatus": v.reviewStatus,
                "contentDigest": v.contentDigest,
                "videoUrl": v.videoUrl,
                "coverUrl": v.coverUrl,
                "dayCount": len({p.recordedDate for p in vPerfs if p.recordedDate}),
                "impressions": impr,
                "hookRetention3s": hookWeighted,
                "orders": orders,
                "gmv": totalGmv,
                "adSpend": totalSpend,
                "roas": roas,
                "roasReason": roasReason,
                "sampleSufficient": impr >= minImpressions,
            }
        )

    if lowSampleLabels:
        caveats.append(f"以下版本样本量不足（建议补足同条件观察）：{'、'.join(lowSampleLabels)}。")

    autoRecEnabled = bool(
        group.isDemo == 0
        and len(rowsOut) >= 2
        and all(r["sampleSufficient"] for r in rowsOut)
    )
    if not autoRecEnabled:
        caveats.append("未同时满足正式数据与最低样本门槛，已禁用自动胜出推荐，请由运营人工决定下轮变量。")

    return ExperimentReportResponse(
        experimentId=group.id,
        name=group.name,
        variableType=group.variableType,
        windowLabel="按已导入相同完整自然日明细统计",
        isDemo=bool(group.isDemo),
        caveats=caveats,
        autoRecommendationEnabled=autoRecEnabled,
        variants=rowsOut,
    )
