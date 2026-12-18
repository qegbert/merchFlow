"""模块 C：多模型端到端自动化评测基座（Eval Harness）

固定同一款商品、账号人设与 5 桶镜头，端到端横向评测多套
「文本大模型 × 语音合成引擎 × V2 无遮挡版式」组合，实测输出：
- 脚本耗时、渲染耗时、质检耗时与总耗时
- 基于公开标价表的透明单条预估成本（人民币）
- Pass@1（首轮一次过检率）、Pass@K（Harness 自愈后通过率）与 6 维确定性质检得分
- 真机渲染样片链接（可直接回放对比）与结构化 Markdown 基准评测报告
"""

from datetime import datetime
import hashlib
import math
import random
import time
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.harness.repairLoop import runHarnessClosedLoop
from app.models.entities import (
    AccountProfile,
    ClipBucketAsset,
    EvalBenchmarkRun,
    LlmProviderConfig,
    Product,
    TtsProviderConfig,
    VideoVariant,
)
from app.models.harnessSchemas import EvalCandidateSpec, EvalRunRequest, EvalSuiteRequest
from app.providers.llmProvider import (
    LLM_PROVIDER_PRESETS,
    llmRouter,
    resolveActiveLlmConfig,
    resolveLlmConfigByProvider,
)
from app.providers.ttsProvider import TTS_PROVIDER_PRESETS, resolveTtsProviderConfig
from app.services.bucketStudio import BUCKET_ORDER, TRANSITION_POOL, _pickUniqueBucketClips
from app.services.viralLab import COMPLIANCE_REPLACEMENTS


# 公开参考单价表（人民币元）：用于透明估算单条成片 API 成本
LLM_COST_PER_1K_TOKENS_CNY: dict[str, float] = {
    "local": 0.0,
    "deepseek": 0.002,
    "qwen": 0.004,
    "doubao": 0.003,
    "zhipu": 0.001,
    "moonshot": 0.012,
    "siliconflow": 0.002,
    "openai": 0.005,
    "gemini": 0.003,
    "claude": 0.025,
    "custom": 0.003,
}

TTS_COST_PER_1K_CHARS_CNY: dict[str, float] = {
    "local": 0.0,
    "edgeTts": 0.0,
    "mimo": 0.015,
    "openaiTts": 0.11,
    "siliconflowTts": 0.02,
    "minimaxTts": 0.08,
    "customTts": 0.01,
}


def _countComplianceHits(scenes: list[dict], caption: str) -> int:
    """统计原始脚本与标题中命中的广告法违禁词或空口播数"""
    hits = 0
    for bad in COMPLIANCE_REPLACEMENTS:
        if bad in caption:
            hits += 1
    for sc in scenes:
        nar = str(sc.get("narration") or "")
        hl = str(sc.get("headline") or "")
        if len(nar.strip()) < 4:
            hits += 1
        for bad in COMPLIANCE_REPLACEMENTS:
            if bad in nar:
                hits += 1
            if bad in hl:
                hits += 1
    return hits


def _buildDeterministicScenes(product: Product, account: AccountProfile, seedIdx: int) -> tuple[list[dict], str, list[str]]:
    """构建无外部 LLM 依赖的本地规则基准分镜"""
    points = product.sellingPoints or ["高性价比", "实测好用", "轻巧便携"]
    p1 = points[0]
    p2 = points[1] if len(points) > 1 else points[0]
    p3 = points[2] if len(points) > 2 else f"到手只要¥{product.price:.1f}"
    shortName = product.title[:12]

    hooks = [
        f"别再乱买贵的{shortName}了！看看这个实测真香替代！",
        f"同样是{product.category}，为什么这款¥{product.price:.1f}能成为口碑黑马？",
        f"连续实测两周，今天说句大实话：这款{shortName}早买早省心！",
    ]
    scenes = [
        {
            "role": "hook",
            "headline": f"实测推荐：{shortName}",
            "badgeText": "爆款实测",
            "narration": hooks[seedIdx % len(hooks)],
            "durationSec": 3.1,
        },
        {
            "role": "painPoint",
            "headline": f"痛点解决：{p1[:10]}",
            "badgeText": "省心升级",
            "narration": f"传统笨重款式又占地方又难打理，这款把{p1}做到位，省下不少折腾时间。",
            "durationSec": 3.2,
        },
        {
            "role": "demo",
            "headline": p2[:14],
            "badgeText": "细节特写",
            "narration": f"细节更抗打，不仅支持{p2}，而且{p3}，店铺实测好评稳定在{product.shopRating:.2f}分。",
            "durationSec": 3.3,
        },
        {
            "role": "cta",
            "headline": f"限时福利 ¥{product.price:.1f}",
            "badgeText": "左下角同款",
            "narration": f"今天限时福利价只要¥{product.price:.1f}，点左下角同款链接趁库存充足赶紧入手。",
            "durationSec": 3.0,
        },
    ]
    caption = f"【Eval评测】{shortName}真实实测：{p1}"
    hashtags = [product.category, "实测好物", "高性价比"]
    return scenes, caption, hashtags


async def _generateCandidateScript(
    db: Session,
    spec: EvalCandidateSpec,
    product: Product,
    account: AccountProfile,
    seedIdx: int,
) -> tuple[list[dict], str, list[str], str, int, int, str]:
    """按候选规格生成脚本。

    返回 (scenes, caption, hashtags, llmUsedLabel, scriptLatencyMs, estimatedTokens, note)
    """
    t0 = time.perf_counter()
    points = product.sellingPoints or ["高性价比", "实测好用", "省心耐用"]
    shortName = product.title[:14]

    if spec.llmProviderId == "local":
        scenes, caption, hashtags = _buildDeterministicScenes(product, account, seedIdx)
        ms = int((time.perf_counter() - t0) * 1000)
        return scenes, caption, hashtags, "本地规则基线 (Local)", ms, 0, ""

    cfg = resolveLlmConfigByProvider(spec.llmProviderId, modelOverride=spec.llmModel, db=db)
    if not cfg:
        scenes, caption, hashtags = _buildDeterministicScenes(product, account, seedIdx)
        ms = int((time.perf_counter() - t0) * 1000)
        return (
            scenes,
            caption,
            hashtags,
            f"本地规则回退（{spec.llmProviderId} 未配Key）",
            ms,
            0,
            f"未检测到 {spec.llmProviderId} API Key，已自动回退本地确定性基线",
        )

    sysPrompt = (
        "你是顶级短视频电商带货编剧。严格输出 JSON："
        "{\"caption\": \"22字内标题\", \"hashtags\": [\"3个无#话题\"], "
        "\"scenes\": [4个分镜，role依次为hook,painPoint,demo,cta，"
        "每项含 headline(<=14字), badgeText(<=8字), narration(16-38字口播)]}。"
    )
    userPrompt = (
        f"目标账号：{account.name}（{account.niche}），人设：{account.personaPrompt}\n"
        f"商品：{product.title}（¥{product.price:.1f}，卖点：{', '.join(points)}）\n"
        f"请输出自然真实、无广告法违禁词的带货分镜脚本。"
    )
    llmRes = await llmRouter.generateJsonWithConfig(cfg, sysPrompt, userPrompt)
    ms = int((time.perf_counter() - t0) * 1000)

    if llmRes and isinstance(llmRes.get("scenes"), list) and len(llmRes["scenes"]) >= 2:
        scenes = []
        for s in llmRes["scenes"][:4]:
            scenes.append(
                {
                    "role": str(s.get("role") or "demo"),
                    "headline": str(s.get("headline") or shortName).strip(),
                    "badgeText": str(s.get("badgeText") or "实测亮点").strip()[:10],
                    "narration": str(s.get("narration") or f"实测这款{shortName}，{points[0]}").strip(),
                    "durationSec": 3.2,
                }
            )
        caption = str(llmRes.get("caption") or f"{shortName}实测分享").strip()
        tags = [str(t).replace("#", "").strip() for t in llmRes.get("hashtags", [])[:5] if str(t).strip()]
        promptChars = len(sysPrompt) + len(userPrompt)
        outputChars = len(caption) + sum(len(s["headline"]) + len(s["narration"]) for s in scenes)
        estTokens = int((promptChars + outputChars) * 1.3)
        return (
            scenes,
            caption,
            tags or [product.category, "好物实测"],
            f"{cfg.displayName.split('（')[0]} ({cfg.model})",
            ms,
            estTokens,
            "",
        )

    scenes, caption, hashtags = _buildDeterministicScenes(product, account, seedIdx)
    return (
        scenes,
        caption,
        hashtags,
        f"{cfg.displayName.split('（')[0]} 调用失败→本地回退",
        ms,
        0,
        f"外部模型 {cfg.providerId}/{cfg.model} 调用超时或返回非 JSON，已回退本地基线",
    )


def getEvalPresets(db: Session) -> dict:
    """根据当前已配置的真实模型 Key 动态生成多模型对比评测预设与选项目录"""
    activeLlm = resolveActiveLlmConfig(db=db)
    activeTts = resolveTtsProviderConfig(db=db)
    activeTtsProviderId = activeTts.providerId if activeTts else "local"
    activeTtsModel = activeTts.model if activeTts else "offline-synth"
    activeTtsVoice = activeTts.voice if activeTts else "default"
    activeTtsHasKey = bool(activeTts and activeTts.apiKey)

    configuredLlms = [
        {"providerId": row.providerId, "model": row.model, "isActive": bool(row.isActive)}
        for row in db.scalars(select(LlmProviderConfig)).all()
        if (row.apiKey or "").strip()
    ]
    configuredTts = [
        {
            "providerId": row.providerId,
            "model": row.model,
            "voice": row.voice,
            "isActive": bool(row.isActive),
        }
        for row in db.scalars(select(TtsProviderConfig)).all()
        if (row.apiKey or "").strip() or row.providerId == "edgeTts"
    ]

    # 构建默认 3 组开箱即跑、真实可对比的评测矩阵
    defaultCandidates: list[dict] = []

    if activeLlm:
        defaultCandidates.append(
            {
                "label": f"已激活组合：{activeLlm.providerId} + {activeTtsProviderId} (顶部钩子版)",
                "llmProviderId": activeLlm.providerId,
                "llmModel": activeLlm.model,
                "ttsProviderId": activeTtsProviderId,
                "ttsModel": activeTtsModel,
                "ttsVoice": activeTtsVoice,
                "templateId": "hookTopBarV2",
            }
        )
    else:
        defaultCandidates.append(
            {
                "label": f"基线 A：本地脚本 + {activeTtsProviderId} (爆款顶部钩子版)",
                "llmProviderId": "local",
                "llmModel": None,
                "ttsProviderId": activeTtsProviderId if activeTtsProviderId != "mimo" or activeTtsHasKey else "local",
                "ttsModel": activeTtsModel,
                "ttsVoice": activeTtsVoice,
                "templateId": "hookTopBarV2",
            }
        )

    defaultCandidates.append(
        {
            "label": "基线 B：本地脚本 + 离线快速语音 (纯净全屏版)",
            "llmProviderId": "local",
            "llmModel": None,
            "ttsProviderId": "local",
            "ttsModel": "offline-synth",
            "ttsVoice": "default",
            "templateId": "cleanFullScreenV2",
        }
    )

    defaultCandidates.append(
        {
            "label": "基线 C：本地脚本 + 离线快速语音 (上下对比分屏版)",
            "llmProviderId": "local",
            "llmModel": None,
            "ttsProviderId": "local",
            "ttsModel": "offline-synth",
            "ttsVoice": "default",
            "templateId": "beforeAfterSplitV2",
        }
    )

    return {
        "defaultCandidates": defaultCandidates,
        "configuredLlms": configuredLlms,
        "configuredTts": configuredTts,
        "availableLlmProviders": [
            {"providerId": "local", "displayName": "本地确定性规则基线（免费）", "defaultModel": "rule-v2"}
        ]
        + [
            {
                "providerId": p["providerId"],
                "displayName": p["displayName"],
                "defaultModel": p["defaultModel"],
            }
            for p in LLM_PROVIDER_PRESETS
        ],
        "availableTtsProviders": [
            {"providerId": "local", "displayName": "离线快速合成轨（零网络延迟）", "defaultVoice": "default"}
        ]
        + [
            {
                "providerId": p["providerId"],
                "displayName": p["displayName"],
                "defaultVoice": p["defaultVoice"],
            }
            for p in TTS_PROVIDER_PRESETS
        ],
        "templates": ["hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"],
    }


def _buildMarkdownReport(
    runName: str,
    productTitle: str,
    passScoreThreshold: float,
    includeRepairLoop: bool,
    results: list[dict],
    winnerLabel: str,
) -> str:
    """生成可直接粘贴进 GitHub README 与简历的 Markdown 自动化评测报告"""
    lines = [
        f"# MerchFlow Eval Harness 评测报告 — {runName}",
        "",
        f"- **评测商品**：{productTitle}",
        f"- **质检阈值**：`{passScoreThreshold}/100`（6 维确定性 Verifier：完整性 / 音画同步 / 黑帧死帧 / 响度 / 违禁词 / 防重指纹）",
        f"- **自愈闭环**：{'开启（Generate → Verify → Repair）' if includeRepairLoop else '仅首轮质检（Pass@1）'}",
        f"- **推荐冠军组合**：**{winnerLabel}**",
        "",
        "| 排名 | 候选组合 | 文本引擎 | 语音引擎 | 版式 | Pass@1 | 最终状态 | 质检分 (初→终) | 自愈轮数 | 总耗时 | 预估成本 | 成片规格 |",
        "| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for r in results:
        p1 = "✅" if r["passAt1"] else "❌"
        stMap = {"passed": "✅ 一次通过", "repaired": "🔧 自愈达标", "failed": "❌ 未达标", "skipped": "⏭ 跳过"}
        st = stMap.get(r["status"], r["status"])
        lines.append(
            f"| #{r['rank']} | {r['label']} | {r['llmUsedLabel']} | {r['ttsUsedLabel']} | `{r['templateId']}` "
            f"| {p1} | {st} | {r['initialScore']} → **{r['finalScore']}** | {r['repairAttempts']} "
            f"| {r['totalLatencyMs'] / 1000:.2f}s | ¥{r['estimatedCostCny']:.5f} "
            f"| {r['outputDurationSec']}s / {r['fileSizeKb']}KB |"
        )
    lines.append("")
    lines.append(f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · 由 MerchFlow Agent Harness 真机实测输出")
    return "\n".join(lines)


async def runEvalBenchmark(db: Session, req: EvalRunRequest) -> EvalBenchmarkRun:
    """执行一次端到端多模型自动化对比评测并持久化结构化报告"""
    benchStart = time.perf_counter()

    product = (
        db.get(Product, req.productId)
        if req.productId
        else db.scalars(select(Product).order_by(desc(Product.aiScore)).limit(1)).first()
    )
    if not product:
        raise ValueError("商品池为空，无法启动 Eval 评测")

    account = (
        db.get(AccountProfile, req.accountId)
        if req.accountId
        else db.scalars(select(AccountProfile).where(AccountProfile.enabled == 1).limit(1)).first()
    )
    if not account:
        account = db.scalars(select(AccountProfile).limit(1)).first()
    if not account:
        raise ValueError("账号矩阵为空，请先创建至少一个带货账号")

    candidates = list(req.candidates)
    if not candidates:
        presets = getEvalPresets(db)["defaultCandidates"]
        candidates = [EvalCandidateSpec(**item) for item in presets]

    clips = list(
        db.scalars(select(ClipBucketAsset).where(ClipBucketAsset.productId == product.id)).all()
    )
    clipsByBucket: dict[str, list[ClipBucketAsset]] = {b: [] for b in BUCKET_ORDER}
    for c in clips:
        clipsByBucket.setdefault(c.bucketType, []).append(c)

    existingHashes = {h for h in db.scalars(select(VideoVariant.combinationHash)).all() if h}
    runName = (req.name or "").strip() or f"{product.title[:14]} · {len(candidates)} 组模型对比评测"
    results: list[dict] = []

    for idx, spec in enumerate(candidates):
        candStart = time.perf_counter()
        scenes, caption, hashtags, llmUsedLabel, scriptMs, estTokens, note = await _generateCandidateScript(
            db=db,
            spec=spec,
            product=product,
            account=account,
            seedIdx=idx,
        )
        complianceHits = _countComplianceHits(scenes, caption)

        # 抽样 5 桶镜头并分配独立指纹
        pickedClips, comboHash = _pickUniqueBucketClips(
            clipsByBucket=clipsByBucket,
            usedHashes=existingHashes,
            accountId=f"eval_{account.id}_{uuid.uuid4().hex[:4]}",
            variantIdx=idx,
        )
        clipIds: list[str] = []
        for sIdx, sc in enumerate(scenes):
            cObj = pickedClips[sIdx] if sIdx < len(pickedClips) else None
            sc["clipId"] = cObj.id if cObj else None
            sc["transitionOut"] = TRANSITION_POOL[(idx + sIdx) % len(TRANSITION_POOL)]
            if cObj:
                clipIds.append(cObj.id)

        rng = random.Random(comboHash)
        perturb = {
            "speedFactor": round(rng.uniform(1.01, 1.05), 3),
            "zoomFactor": round(rng.uniform(1.03, 1.07), 3),
            "brightness": round(rng.uniform(0.0, 0.03), 3),
            "saturation": round(rng.uniform(1.02, 1.07), 2),
            "accentColor": "#EA580C",
        }
        trackCode = f"EV-{uuid.uuid4().hex[:4].upper()}"

        # 创建隔离的评测变体（reviewStatus="discarded" 不干扰运营待审列表）
        variant = VideoVariant(
            trackingCode=trackCode,
            productId=product.id,
            accountId=account.id,
            title=f"[Eval] {spec.label[:60]}",
            styleTag="Eval评测",
            templateId=spec.templateId,
            combinationHash=comboHash,
            clipIds=clipIds,
            perturbConfig=perturb,
            scenesDsl={"scenes": scenes},
            publishCaption=f"{caption} [{trackCode}]",
            publishHashtags=hashtags,
            renderStatus="queued",
            progress=5,
            currentStep="Eval Harness 评测任务初始化",
            logs=[f"[Eval] 启动候选组合评测：{spec.label}"],
            reviewStatus="discarded",
            reviewNote="Eval Harness 自动化评测样片",
        )
        db.add(variant)
        db.commit()
        db.refresh(variant)

        # 执行端到端真机渲染 + 6 维确定性质检 + 可选自愈闭环
        harnessRun = await runHarnessClosedLoop(
            db=db,
            variantId=variant.id,
            maxRepairRounds=req.maxRepairRounds if req.includeRepairLoop else 0,
            passScoreThreshold=req.passScoreThreshold,
            fastPreview=req.fastPreview,
            bgmTone="upbeat",
            triggerSource="evalBenchmark",
            forceRerenderFirst=True,
            ttsProviderOverride=spec.ttsProviderId,
            ttsModelOverride=spec.ttsModel,
            ttsVoiceOverride=spec.ttsVoice,
        )
        db.refresh(variant)

        trace = list(harnessRun.trace or [])
        renderMs = sum(int(step.get("renderMs") or 0) for step in trace)
        verifyMs = sum(int(step.get("verifyMs") or 0) for step in trace)
        totalMs = int((time.perf_counter() - candStart) * 1000)

        passAt1 = bool(trace and trace[0].get("passed"))
        passFinal = harnessRun.finalStatus in {"passed", "repaired"}
        status = (
            "passed"
            if harnessRun.finalStatus == "passed"
            else ("repaired" if harnessRun.finalStatus == "repaired" else "failed")
        )

        # 透明成本计算
        ttsChars = sum(len(str(s.get("narration") or "")) for s in scenes)
        llmUnit = LLM_COST_PER_1K_TOKENS_CNY.get(spec.llmProviderId, 0.003)
        ttsUnit = TTS_COST_PER_1K_CHARS_CNY.get(spec.ttsProviderId, 0.0)
        llmCost = (estTokens / 1000.0) * llmUnit if estTokens > 0 else 0.0
        ttsCost = (ttsChars / 1000.0) * ttsUnit
        estCostCny = round(llmCost + ttsCost, 5)
        costBasis = f"LLM ~{estTokens} tok (¥{llmCost:.5f}) + TTS {ttsChars} 字 (¥{ttsCost:.5f})"

        qc = dict(variant.qcReport or {})
        ttsUsedLabel = f"{spec.ttsProviderId}" + (f"/{spec.ttsVoice}" if spec.ttsVoice else "")
        audioSyncStr = str(qc.get("audioSync") or "")
        if "语音引擎:" in audioSyncStr:
            ttsUsedLabel = audioSyncStr.split("·")[0].replace("语音引擎:", "").strip()

        lastChecks = [
            {
                "checkId": c.get("checkId"),
                "name": c.get("name"),
                "score": c.get("score"),
                "weight": c.get("weight"),
                "passed": c.get("passed"),
            }
            for c in (trace[-1].get("checks", []) if trace else [])
        ]

        results.append(
            {
                "rank": 0,
                "label": spec.label,
                "llmProviderId": spec.llmProviderId,
                "llmUsedLabel": llmUsedLabel,
                "ttsProviderId": spec.ttsProviderId,
                "ttsUsedLabel": ttsUsedLabel,
                "templateId": spec.templateId,
                "status": status,
                "passAt1": passAt1,
                "passFinal": passFinal,
                "initialScore": harnessRun.initialScore,
                "finalScore": harnessRun.finalScore,
                "repairAttempts": max(0, harnessRun.attemptCount - 1),
                "scriptLatencyMs": scriptMs,
                "renderLatencyMs": renderMs,
                "verifyLatencyMs": verifyMs,
                "totalLatencyMs": totalMs,
                "estimatedCostCny": estCostCny,
                "costBasis": costBasis,
                "complianceIssuesFound": complianceHits,
                "outputDurationSec": float(qc.get("durationSec") or 0.0),
                "fileSizeKb": float(qc.get("fileSizeKb") or 0.0),
                "sampleVideoUrl": variant.videoUrl,
                "sampleCoverUrl": variant.coverUrl,
                "variantId": variant.id,
                "checksSummary": lastChecks,
                "note": note,
            }
        )

    # 综合排序：最终通过 > Pass@1 > 最终质检分 > 耗时短 > 成本低
    results.sort(
        key=lambda r: (
            1 if r["passFinal"] else 0,
            1 if r["passAt1"] else 0,
            float(r["finalScore"]),
            -int(r["totalLatencyMs"]),
            -float(r["estimatedCostCny"]),
        ),
        reverse=True,
    )
    for rankIdx, item in enumerate(results, start=1):
        item["rank"] = rankIdx

    winnerLabel = results[0]["label"] if results else "-"
    mdReport = _buildMarkdownReport(
        runName=runName,
        productTitle=product.title,
        passScoreThreshold=req.passScoreThreshold,
        includeRepairLoop=req.includeRepairLoop,
        results=results,
        winnerLabel=winnerLabel,
    )
    totalBenchMs = int((time.perf_counter() - benchStart) * 1000)

    evalRow = EvalBenchmarkRun(
        name=runName,
        productId=product.id,
        productTitle=product.title,
        accountId=account.id,
        status="completed",
        includeRepairLoop=1 if req.includeRepairLoop else 0,
        passScoreThreshold=req.passScoreThreshold,
        candidateCount=len(results),
        winnerLabel=winnerLabel,
        results=results,
        markdownReport=mdReport,
        totalDurationMs=totalBenchMs,
    )
    db.add(evalRow)
    db.commit()
    db.refresh(evalRow)
    return evalRow


def listEvalBenchmarkRuns(db: Session, limit: int = 20) -> list[EvalBenchmarkRun]:
    """列出历史多模型 Eval 对比报告"""
    return list(
        db.scalars(select(EvalBenchmarkRun).order_by(desc(EvalBenchmarkRun.createdAt)).limit(limit)).all()
    )


def _percentile(values: list[int], pct: float) -> int:
    """计算整数列表的近似百分位数（用于 P50 / P95 耗时统计）"""
    if not values:
        return 0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(math.ceil((pct / 100.0) * len(ordered))) - 1))
    return int(ordered[idx])


def _stdDev(values: list[float]) -> float:
    """计算样本标准差以衡量模型跨商品评分稳定性"""
    if len(values) <= 1:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((x - mean) ** 2 for x in values) / len(values)
    return round(math.sqrt(variance), 2)


def _buildSuiteMarkdownReport(
    suiteName: str,
    productTitles: list[str],
    passScoreThreshold: float,
    includeRepairLoop: bool,
    aggregated: list[dict],
    winnerLabel: str,
) -> str:
    """生成多商品批量 Eval Suite 跨商品汇总 Markdown 报告"""
    lines = [
        f"# MerchFlow Multi-Product Eval Suite 汇总报告 — {suiteName}",
        "",
        f"- **评测基准集**：共 **{len(productTitles)}** 款商品（{' / '.join(productTitles)}）",
        f"- **质检体系**：7 维确定性 + 多模态视觉 Verifier（阈值 `{passScoreThreshold}/100`）",
        f"- **自愈模式**：{'开启 Generate → Verify → Repair' if includeRepairLoop else '仅测首轮 Pass@1'}",
        f"- **跨商品综合冠军**：**{winnerLabel}**",
        "",
        "| 排名 | 候选组合 | 跨商品 Pass@1 | 自愈后通过率 | 均分 ± 标准差 | P50 耗时 | P95 耗时 | 总预估成本 | 平均单条成本 |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for item in aggregated:
        lines.append(
            f"| #{item['rank']} | {item['label']} | {item['passAt1Rate']}% | {item['finalPassRate']}% "
            f"| **{item['finalScore']}** ± {item['scoreStdDev']} "
            f"| {item['p50LatencyMs'] / 1000:.2f}s | {item['p95LatencyMs'] / 1000:.2f}s "
            f"| ¥{item['totalEstimatedCostCny']:.5f} | ¥{item['estimatedCostCny']:.5f} |"
        )
    lines.append("")
    lines.append(f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · MerchFlow V3.0 Eval Suite 真机批测")
    return "\n".join(lines)


async def runEvalSuite(db: Session, req: EvalSuiteRequest) -> EvalBenchmarkRun:
    """升级 ②：多商品批量 Eval Suite — 对多款不同类目商品批量执行模型矩阵并聚合 P50/P95/方差指标"""
    suiteStart = time.perf_counter()

    products: list[Product] = []
    if req.productIds:
        for pid in req.productIds:
            p = db.get(Product, pid)
            if p:
                products.append(p)
    else:
        products = list(
            db.scalars(select(Product).order_by(desc(Product.aiScore)).limit(req.maxProducts)).all()
        )
    if not products:
        raise ValueError("未找到可用的评测商品，请先在选品池添加商品")

    account = (
        db.get(AccountProfile, req.accountId)
        if req.accountId
        else db.scalars(select(AccountProfile).where(AccountProfile.enabled == 1).limit(1)).first()
    ) or db.scalars(select(AccountProfile).limit(1)).first()
    if not account:
        raise ValueError("账号矩阵为空，请先创建带货账号")

    candidates = list(req.candidates)
    if not candidates:
        presets = getEvalPresets(db)["defaultCandidates"][:3]
        candidates = [EvalCandidateSpec(**item) for item in presets]

    suiteName = (req.name or "").strip() or f"多商品批量基准 ({len(products)}品 × {len(candidates)}组)"
    existingHashes = {h for h in db.scalars(select(VideoVariant.combinationHash)).all() if h}

    # 按 candidateIdx 收集每款商品的实测样本
    perCandidateSamples: dict[int, list[dict]] = {i: [] for i in range(len(candidates))}

    for pIdx, product in enumerate(products):
        clips = list(
            db.scalars(select(ClipBucketAsset).where(ClipBucketAsset.productId == product.id)).all()
        )
        clipsByBucket: dict[str, list[ClipBucketAsset]] = {b: [] for b in BUCKET_ORDER}
        for c in clips:
            clipsByBucket.setdefault(c.bucketType, []).append(c)

        for cIdx, spec in enumerate(candidates):
            candStart = time.perf_counter()
            scenes, caption, hashtags, llmUsedLabel, scriptMs, estTokens, note = await _generateCandidateScript(
                db=db,
                spec=spec,
                product=product,
                account=account,
                seedIdx=pIdx * 7 + cIdx,
            )
            complianceHits = _countComplianceHits(scenes, caption)
            pickedClips, comboHash = _pickUniqueBucketClips(
                clipsByBucket=clipsByBucket,
                usedHashes=existingHashes,
                accountId=f"suite_{product.id}_{cIdx}_{uuid.uuid4().hex[:4]}",
                variantIdx=pIdx * 10 + cIdx,
            )
            clipIds: list[str] = []
            for sIdx, sc in enumerate(scenes):
                cObj = pickedClips[sIdx] if sIdx < len(pickedClips) else None
                sc["clipId"] = cObj.id if cObj else None
                sc["transitionOut"] = TRANSITION_POOL[(pIdx + cIdx + sIdx) % len(TRANSITION_POOL)]
                if cObj:
                    clipIds.append(cObj.id)

            rng = random.Random(comboHash)
            perturb = {
                "speedFactor": round(rng.uniform(1.01, 1.05), 3),
                "zoomFactor": round(rng.uniform(1.03, 1.07), 3),
                "brightness": round(rng.uniform(0.0, 0.03), 3),
                "saturation": round(rng.uniform(1.02, 1.07), 2),
                "accentColor": "#EA580C",
            }
            trackCode = f"ES-{uuid.uuid4().hex[:4].upper()}"
            variant = VideoVariant(
                trackingCode=trackCode,
                productId=product.id,
                accountId=account.id,
                title=f"[Suite] {product.title[:12]} · {spec.label[:32]}",
                styleTag="Eval评测",
                templateId=spec.templateId,
                combinationHash=comboHash,
                clipIds=clipIds,
                perturbConfig=perturb,
                scenesDsl={"scenes": scenes},
                publishCaption=f"{caption} [{trackCode}]",
                publishHashtags=hashtags,
                renderStatus="queued",
                progress=5,
                currentStep="Eval Suite 批量评测初始化",
                logs=[f"[Suite] {product.title[:16]} × {spec.label}"],
                reviewStatus="discarded",
                reviewNote="Eval Suite 跨商品批量基准样片",
            )
            db.add(variant)
            db.commit()
            db.refresh(variant)

            harnessRun = await runHarnessClosedLoop(
                db=db,
                variantId=variant.id,
                maxRepairRounds=req.maxRepairRounds if req.includeRepairLoop else 0,
                passScoreThreshold=req.passScoreThreshold,
                fastPreview=req.fastPreview,
                bgmTone="upbeat",
                triggerSource="evalSuite",
                forceRerenderFirst=True,
                ttsProviderOverride=spec.ttsProviderId,
                ttsModelOverride=spec.ttsModel,
                ttsVoiceOverride=spec.ttsVoice,
            )
            db.refresh(variant)

            trace = list(harnessRun.trace or [])
            renderMs = sum(int(step.get("renderMs") or 0) for step in trace)
            verifyMs = sum(int(step.get("verifyMs") or 0) for step in trace)
            totalMs = int((time.perf_counter() - candStart) * 1000)

            ttsChars = sum(len(str(s.get("narration") or "")) for s in scenes)
            llmCost = (estTokens / 1000.0) * LLM_COST_PER_1K_TOKENS_CNY.get(spec.llmProviderId, 0.003) if estTokens > 0 else 0.0
            ttsCost = (ttsChars / 1000.0) * TTS_COST_PER_1K_CHARS_CNY.get(spec.ttsProviderId, 0.0)
            estCostCny = round(llmCost + ttsCost, 5)
            qc = dict(variant.qcReport or {})

            perCandidateSamples[cIdx].append(
                {
                    "productId": product.id,
                    "productTitle": product.title,
                    "llmUsedLabel": llmUsedLabel,
                    "ttsUsedLabel": f"{spec.ttsProviderId}/{spec.ttsVoice or 'default'}",
                    "passAt1": bool(trace and trace[0].get("passed")),
                    "passFinal": harnessRun.finalStatus in {"passed", "repaired"},
                    "initialScore": harnessRun.initialScore,
                    "finalScore": harnessRun.finalScore,
                    "repairAttempts": max(0, harnessRun.attemptCount - 1),
                    "scriptLatencyMs": scriptMs,
                    "renderLatencyMs": renderMs,
                    "verifyLatencyMs": verifyMs,
                    "totalLatencyMs": totalMs,
                    "estimatedCostCny": estCostCny,
                    "complianceIssuesFound": complianceHits,
                    "outputDurationSec": float(qc.get("durationSec") or 0.0),
                    "fileSizeKb": float(qc.get("fileSizeKb") or 0.0),
                    "sampleVideoUrl": variant.videoUrl,
                    "sampleCoverUrl": variant.coverUrl,
                    "variantId": variant.id,
                    "note": note,
                }
            )

    # 按候选组合聚合跨商品统计指标
    aggregated: list[dict] = []
    for cIdx, spec in enumerate(candidates):
        samples = perCandidateSamples[cIdx]
        n = max(len(samples), 1)
        pass1Cnt = sum(1 for s in samples if s["passAt1"])
        passFinalCnt = sum(1 for s in samples if s["passFinal"])
        finalScores = [float(s["finalScore"]) for s in samples]
        initScores = [float(s["initialScore"]) for s in samples]
        latencies = [int(s["totalLatencyMs"]) for s in samples]
        totalCost = round(sum(float(s["estimatedCostCny"]) for s in samples), 5)

        avgInit = round(sum(initScores) / n, 1)
        avgFinal = round(sum(finalScores) / n, 1)
        passAt1Rate = round((pass1Cnt / n) * 100.0, 1)
        finalPassRate = round((passFinalCnt / n) * 100.0, 1)
        p50 = _percentile(latencies, 50)
        p95 = _percentile(latencies, 95)
        avgLat = int(sum(latencies) / n)
        stdDev = _stdDev(finalScores)
        bestSample = max(samples, key=lambda x: x["finalScore"])

        aggregated.append(
            {
                "rank": 0,
                "isSuite": True,
                "sampleCount": len(samples),
                "label": spec.label,
                "llmProviderId": spec.llmProviderId,
                "llmUsedLabel": bestSample["llmUsedLabel"],
                "ttsProviderId": spec.ttsProviderId,
                "ttsUsedLabel": bestSample["ttsUsedLabel"],
                "templateId": spec.templateId,
                "status": "passed" if pass1Cnt == len(samples) else ("repaired" if passFinalCnt == len(samples) else "failed"),
                "passAt1": pass1Cnt == len(samples),
                "passFinal": passFinalCnt == len(samples),
                "passAt1Rate": passAt1Rate,
                "finalPassRate": finalPassRate,
                "initialScore": avgInit,
                "finalScore": avgFinal,
                "scoreStdDev": stdDev,
                "repairAttempts": sum(int(s["repairAttempts"]) for s in samples),
                "scriptLatencyMs": int(sum(int(s["scriptLatencyMs"]) for s in samples) / n),
                "renderLatencyMs": int(sum(int(s["renderLatencyMs"]) for s in samples) / n),
                "verifyLatencyMs": int(sum(int(s["verifyLatencyMs"]) for s in samples) / n),
                "totalLatencyMs": avgLat,
                "p50LatencyMs": p50,
                "p95LatencyMs": p95,
                "estimatedCostCny": round(totalCost / n, 5),
                "totalEstimatedCostCny": totalCost,
                "costBasis": f"{len(samples)} 款商品总计 ¥{totalCost:.5f}，单条均值 ¥{totalCost / n:.5f}",
                "complianceIssuesFound": sum(int(s["complianceIssuesFound"]) for s in samples),
                "outputDurationSec": bestSample["outputDurationSec"],
                "fileSizeKb": bestSample["fileSizeKb"],
                "sampleVideoUrl": bestSample["sampleVideoUrl"],
                "sampleCoverUrl": bestSample["sampleCoverUrl"],
                "variantId": bestSample["variantId"],
                "perProductBreakdown": [
                    {
                        "productId": s["productId"],
                        "productTitle": s["productTitle"],
                        "passAt1": s["passAt1"],
                        "finalScore": s["finalScore"],
                        "totalLatencyMs": s["totalLatencyMs"],
                        "sampleVideoUrl": s["sampleVideoUrl"],
                    }
                    for s in samples
                ],
                "note": f"跨 {len(samples)} 款商品实测：Pass@1 {passAt1Rate}% · P50 {p50 / 1000:.2f}s / P95 {p95 / 1000:.2f}s · 波动 ±{stdDev}",
            }
        )

    aggregated.sort(
        key=lambda r: (
            float(r["finalPassRate"]),
            float(r["passAt1Rate"]),
            float(r["finalScore"]),
            -float(r["scoreStdDev"]),
            -int(r["p50LatencyMs"]),
        ),
        reverse=True,
    )
    for rankIdx, item in enumerate(aggregated, start=1):
        item["rank"] = rankIdx

    winnerLabel = aggregated[0]["label"] if aggregated else "-"
    prodTitles = [p.title[:16] for p in products]
    mdReport = _buildSuiteMarkdownReport(
        suiteName=suiteName,
        productTitles=prodTitles,
        passScoreThreshold=req.passScoreThreshold,
        includeRepairLoop=req.includeRepairLoop,
        aggregated=aggregated,
        winnerLabel=winnerLabel,
    )
    totalSuiteMs = int((time.perf_counter() - suiteStart) * 1000)

    suiteRow = EvalBenchmarkRun(
        name=suiteName,
        productId=",".join(p.id for p in products),
        productTitle=f"多商品基准集 ({len(products)}款)：{' / '.join(prodTitles[:3])}",
        accountId=account.id,
        status="completed",
        includeRepairLoop=1 if req.includeRepairLoop else 0,
        passScoreThreshold=req.passScoreThreshold,
        candidateCount=len(aggregated),
        winnerLabel=winnerLabel,
        results=aggregated,
        markdownReport=mdReport,
        totalDurationMs=totalSuiteMs,
    )
    db.add(suiteRow)
    db.commit()
    db.refresh(suiteRow)
    return suiteRow
