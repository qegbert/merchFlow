"""模块 B1：MerchFlow 标准 MCP Server（JSON-RPC 2.0，兼容 stdio 与 Streamable HTTP）

严格遵循 Model Context Protocol (MCP) 规范：
- 协议方法：initialize / notifications/initialized / ping / tools/list / tools/call / resources/list / resources/read
- 支持两种运行方式：
  1. `merchflow mcp`（标准 stdio 模式，可直接配置进 Claude Code / Cursor / Antigravity / Cline）
  2. `POST /api/harness/mcp`（HTTP JSON-RPC 2.0 模式，供远程 Agent 或 Web 控制台在线调试）
- 共暴露 12 个高内聚电商带货 Agent 工具与 3 个只读资源，全部直连 MerchFlow 真实引擎与 SQLite 数据库。
"""

import asyncio
import json
from pathlib import Path
import sys
from typing import Any

from app.core.config import settings
from app.core.database import SessionLocal, initDatabase
from app.harness.evalHarness import (
    getEvalPresets,
    listEvalBenchmarkRuns,
    runEvalBenchmark,
    runEvalSuite,
)
from app.harness.repairLoop import getHarnessOverview, runHarnessClosedLoop, runHarnessVerifyOnly
from app.models.entities import AccountProfile, Product, VideoVariant
from app.models.harnessSchemas import EvalCandidateSpec, EvalRunRequest, EvalSuiteRequest
from app.models.schemas import ProductCreateRequest
from app.models.v2Schemas import (
    MatrixBatchGenerateRequest,
    ScheduleAutoFillRequest,
    VideoReviewRequest,
)
from app.providers.asrProvider import breakdownReferenceVideoWithAsr
from app.providers.characterSwapProvider import generateCharacterSwapClip
from app.providers.llmProvider import resolveActiveLlmConfig
from app.providers.ttsProvider import resolveTtsProviderConfig
from app.providers.videoProvider import resolveActiveVideoProvider
from app.services.accountMatrix import listAccounts, seedInitialAccounts
from app.services.bucketStudio import (
    autoSplitLongVideoToBuckets,
    generateMatrixVariants,
    listBucketClips,
)
from app.services.productPool import createProduct, listProducts, seedInitialProducts
from app.services.reviewAndSchedule import (
    autoFillScheduleSlots,
    exportScheduleBundles,
    getOpsCockpitOverview,
    listVideoVariants,
    reviewVideoVariant,
)
from app.services.trendDiscovery import runTrendDiscovery


MCP_SERVER_NAME = "merchflow-harness"
MCP_SERVER_VERSION = "0.3.0"
MCP_PROTOCOL_VERSION = "2024-11-05"


MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "merchflow_overview",
        "description": "获取 MerchFlow 今日作战台、Harness 质检通过率、当前激活的文本/语音/视频模型及 FFmpeg 能力总览。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "merchflow_list_products",
        "description": "列出选品池中的带货商品（含价格、佣金率、店铺评分、AI 综合选品分与核心卖点）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "minScore": {"type": "number", "description": "可选：按最低 AI 选品分过滤（0-100）"},
                "limit": {"type": "integer", "description": "返回最大条数，默认 20", "default": 20},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_create_product",
        "description": "向选品池创建一款新带货商品并自动计算 AI 综合选品分。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "商品标题（必填）"},
                "category": {"type": "string", "description": "类目，如 居家百货/个护小家电", "default": "居家百货"},
                "price": {"type": "number", "description": "售价（人民币，必填）"},
                "commissionRate": {"type": "number", "description": "佣金率（百分比，如 25.0）", "default": 20.0},
                "shopRating": {"type": "number", "description": "店铺评分（1-5）", "default": 4.85},
                "returnRate": {"type": "number", "description": "退货率（百分比）", "default": 4.5},
                "sellingPoints": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "核心卖点列表",
                },
            },
            "required": ["title", "price"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_list_accounts",
        "description": "列出账号矩阵及每个账号的人设提示词、绑定语音引擎/音色、默认版式与每日黄金发布时段。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "merchflow_list_clips",
        "description": "查看指定商品的 5 槽位分桶镜头库存（hook / painPoint / demo / detail / cta）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "productId": {"type": "string", "description": "商品 ID（必填）"},
            },
            "required": ["productId"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_auto_split_video",
        "description": "对本地长实拍视频文件执行 FFmpeg 自动场景切镜拆条，并自动归入商品的 5 槽位分桶镜头库。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "productId": {"type": "string", "description": "目标商品 ID（必填）"},
                "videoPath": {"type": "string", "description": "本地 MP4/MOV 视频绝对路径（必填）"},
                "maxClips": {"type": "integer", "description": "最多拆条数量（默认 6）", "default": 6},
            },
            "required": ["productId", "videoPath"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_generate_matrix",
        "description": "执行端到端矩阵去重混剪 + Harness 自动质检与自愈闭环（Generate → Render → Verify → Repair），同步等待完成后返回成片与质检结果。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "productId": {"type": "string", "description": "商品 ID（不传则自动选选品分最高商品）"},
                "accountIds": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "目标账号 ID 列表（不传则自动选首个启用账号）",
                },
                "countPerAccount": {"type": "integer", "description": "每个账号生成条数（默认 1，最大 5）", "default": 1},
                "templateOverride": {
                    "type": "string",
                    "enum": ["accountDefault", "hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"],
                    "default": "accountDefault",
                },
                "fastPreview": {"type": "boolean", "description": "是否 540p 快速出片（false 为 1080p）", "default": True},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_verify_variant",
        "description": "对指定成片执行 6 维确定性工程 Verifier 质检（媒体完整性/音画同步/黑帧死帧/响度/广告法合规/矩阵防重）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "variantId": {"type": "string", "description": "视频变体 ID（必填）"},
                "passScoreThreshold": {"type": "number", "description": "质检通过分数阈值（默认 80）", "default": 80.0},
            },
            "required": ["variantId"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_repair_variant",
        "description": "对未达标或被打回的成片触发 Harness 自动诊断与失败自愈重渲闭环，支持传入运营人工批注（humanFeedback）定向改写。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "variantId": {"type": "string", "description": "视频变体 ID（必填）"},
                "maxRepairRounds": {"type": "integer", "description": "最大自动修复轮数（默认 2）", "default": 2},
                "passScoreThreshold": {"type": "number", "description": "通过分数阈值（默认 80）", "default": 80.0},
                "humanFeedback": {"type": "string", "description": "可选：运营审片打回意见（如 前3秒钩子弱/口播节奏偏慢/镜头不贴合）", "default": ""},
                "fastPreview": {"type": "boolean", "default": True},
            },
            "required": ["variantId"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_review_variant",
        "description": "提交成片审片决策（approved 过审入排期池 / rejected 打回 / discarded 淘汰）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "variantId": {"type": "string", "description": "视频变体 ID（必填）"},
                "reviewStatus": {
                    "type": "string",
                    "enum": ["pending", "approved", "rejected", "discarded"],
                    "description": "审片状态（必填）",
                },
                "reviewNote": {"type": "string", "description": "审片备注或打回原因", "default": ""},
            },
            "required": ["variantId", "reviewStatus"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_schedule_and_export",
        "description": "将已过审成片按账号黄金时段与 24h 防撞车规则自动错峰填槽，并可选打包导出发布目录。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "排期天数（默认 7）", "default": 7},
                "exportBundles": {"type": "boolean", "description": "是否同时导出 MP4+封面+文案发布包", "default": True},
                "publishDate": {"type": "string", "description": "可选：仅导出指定日期 YYYY-MM-DD"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_run_eval",
        "description": "运行多模型端到端自动化评测对比（Eval Harness），输出各组合的耗时、成本、Pass@1、6 维质检分与 Markdown 报告。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "评测任务名称", "default": ""},
                "productId": {"type": "string", "description": "评测商品 ID（不传则自动选择最优商品）"},
                "includeRepairLoop": {"type": "boolean", "description": "是否开启自愈闭环测试 Pass@K", "default": True},
                "candidates": {
                    "type": "array",
                    "description": "可选候选组合列表（为空时自动使用系统推荐对照组合）",
                    "items": {
                        "type": "object",
                        "properties": {
                            "label": {"type": "string"},
                            "llmProviderId": {"type": "string"},
                            "ttsProviderId": {"type": "string"},
                            "templateId": {"type": "string"},
                        },
                        "required": ["label"],
                    },
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_run_eval_suite",
        "description": "运行多商品批量 Eval 基准集评测，跨多款不同类目商品聚合计算 Pass@1、自愈率、P50/P95 耗时、评分标准差与总成本。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "default": ""},
                "productIds": {"type": "array", "items": {"type": "string"}, "description": "评测商品 ID 列表（空则自动选取高分多款商品）"},
                "maxProducts": {"type": "integer", "default": 3},
                "includeRepairLoop": {"type": "boolean", "default": True},
                "candidates": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "label": {"type": "string"},
                            "llmProviderId": {"type": "string"},
                            "ttsProviderId": {"type": "string"},
                            "templateId": {"type": "string"},
                        },
                        "required": ["label"],
                    },
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_breakdown_video",
        "description": "对本地参考爆款视频执行 FFmpeg 抽音轨 → ASR 语音转文字 → 4 段爆款结构拆解，并可选同步切镜归入 5 桶镜头库。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "productId": {"type": "string", "description": "商品 ID（必填）"},
                "videoPath": {"type": "string", "description": "本地参考爆款视频绝对路径（必填）"},
                "fallbackTranscript": {"type": "string", "description": "可选补充口播文案", "default": ""},
                "alsoSplitToBuckets": {"type": "boolean", "default": True},
            },
            "required": ["productId", "videoPath"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_character_swap",
        "description": "执行视频角色替换或账号专属主播对口型复刻（支持阿里云百炼 Wan-Animate / 可灵 / Fal.ai / 本地 ComfyUI SAM2 锁商品 / 本地主播开场复刻），自动生成 MP4 归入商品 5 桶镜头库。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "productId": {"type": "string", "description": "商品 ID（必填）"},
                "accountId": {"type": "string", "description": "已上传主播形象图的账号 ID（必填）"},
                "bucketType": {"type": "string", "enum": ["hook", "painPoint", "demo", "detail", "cta"], "default": "hook"},
                "mode": {"type": "string", "enum": ["lipSync", "characterSwap"], "default": "lipSync"},
                "sourceClipId": {"type": "string", "description": "可选：参考视频镜头 ID"},
                "narration": {"type": "string", "default": ""},
                "providerId": {"type": "string", "description": "可选：指定引擎 ID"},
            },
            "required": ["productId", "accountId"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_discover_trends",
        "description": "运行 AI 联网搜索爆品趋势与消费者痛点交叉统计 Agent（支持博查/Tavily/Serper 或粘贴公开语料），输出高频候选爆品、吐槽痛点钩子与来源链接。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "default": "居家百货"},
                "keyword": {"type": "string", "description": "调研关键词（必填）"},
                "priceMin": {"type": "number", "default": 15.0},
                "priceMax": {"type": "number", "default": 99.0},
                "manualCorpus": {"type": "string", "description": "可选：公开调研文本语料", "default": ""},
            },
            "required": ["keyword"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merchflow_list_custom_tools",
        "description": "列出用户在「配置与工具中心」自由注册并允许暴露给 MCP Agent 的全部自定义外部工具（Webhook / 飞书钉钉通知 / 自建 HTTP API）。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "merchflow_invoke_custom_tool",
        "description": "按 toolKey 或工具 ID 调用用户自由配置的自定义外部工具，支持传入模板变量与 dryRun 演练模式。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "toolKey": {"type": "string", "description": "自定义工具 toolKey 或 ID（必填）"},
                "variables": {
                    "type": "object",
                    "description": "可选：注入到工具模板中的键值对变量",
                    "additionalProperties": True,
                },
                "dryRun": {"type": "boolean", "description": "为 true 时仅预览渲染结果不发送真实请求", "default": False},
            },
            "required": ["toolKey"],
            "additionalProperties": False,
        },
    },
]


MCP_RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "merchflow://cockpit",
        "name": "今日运营作战台与 Harness 总览",
        "description": "实时聚合待审片数、排期缺口、Harness Pass@1 率与近期自愈记录",
        "mimeType": "application/json",
    },
    {
        "uri": "merchflow://accounts",
        "name": "账号矩阵配置清单",
        "description": "全部带货账号的人设、绑定语音引擎与黄金时段设置",
        "mimeType": "application/json",
    },
    {
        "uri": "merchflow://eval/latest",
        "name": "最新多模型 Eval 对比报告 (Markdown)",
        "description": "最近一次多模型自动化评测生成的 Markdown 对比表格",
        "mimeType": "text/markdown",
    },
]


def _ensureBootstrapDb() -> None:
    """独立进程运行（如 CLI / stdio MCP）时确保目录、建表与基础演示数据已初始化"""
    settings.ensureDirectories()
    initDatabase()
    with SessionLocal() as db:
        seedInitialProducts(db)
        seedInitialAccounts(db)


async def executeMcpTool(toolName: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """统一执行任意 MCP 工具并返回纯结构化字典（同时供 stdio MCP、HTTP MCP 与 CLI 复用）"""
    args = arguments or {}
    _ensureBootstrapDb()

    with SessionLocal() as db:
        if toolName == "merchflow_overview":
            cockpit = getOpsCockpitOverview(db).model_dump()
            harness = getHarnessOverview(db, mcpToolCount=len(MCP_TOOLS))
            harness["recentRuns"] = [
                {
                    "id": r.id,
                    "videoVariantId": r.videoVariantId,
                    "finalStatus": r.finalStatus,
                    "initialScore": r.initialScore,
                    "finalScore": r.finalScore,
                    "attemptCount": r.attemptCount,
                    "summary": r.summary,
                }
                for r in harness["recentRuns"][:5]
            ]
            activeLlm = resolveActiveLlmConfig(db=db)
            activeTts = resolveTtsProviderConfig(db=db)
            activeVideo = resolveActiveVideoProvider(db=db)
            return {
                "app": settings.appName,
                "version": MCP_SERVER_VERSION,
                "models": {
                    "llm": f"{activeLlm.providerId}/{activeLlm.model}" if activeLlm else "local-rule",
                    "tts": f"{activeTts.providerId}/{activeTts.model}/{activeTts.voice}" if activeTts else "local/offline",
                    "video": f"{activeVideo.providerId}/{activeVideo.model}" if activeVideo else "not-configured",
                },
                "cockpit": cockpit,
                "harness": harness,
            }

        if toolName == "merchflow_list_products":
            minScore = float(args.get("minScore", 0.0))
            limit = int(args.get("limit", 20))
            rows = [p for p in listProducts(db) if float(p.aiScore or 0.0) >= minScore][:limit]
            return {
                "count": len(rows),
                "products": [
                    {
                        "id": p.id,
                        "title": p.title,
                        "category": p.category,
                        "price": p.price,
                        "commissionRate": p.commissionRate,
                        "shopRating": p.shopRating,
                        "aiScore": p.aiScore,
                        "sellingPoints": p.sellingPoints,
                    }
                    for p in rows
                ],
            }

        if toolName == "merchflow_create_product":
            req = ProductCreateRequest(
                title=str(args["title"]),
                category=str(args.get("category", "居家百货")),
                price=float(args["price"]),
                commissionRate=float(args.get("commissionRate", 20.0)),
                shopRating=float(args.get("shopRating", 4.85)),
                returnRate=float(args.get("returnRate", 4.5)),
                sellingPoints=list(args.get("sellingPoints") or []),
            )
            p = createProduct(db, req)
            return {
                "created": True,
                "product": {
                    "id": p.id,
                    "title": p.title,
                    "price": p.price,
                    "aiScore": p.aiScore,
                },
            }

        if toolName == "merchflow_list_accounts":
            accs = listAccounts(db)
            return {
                "count": len(accs),
                "accounts": [
                    {
                        "id": a.id,
                        "name": a.name,
                        "niche": a.niche,
                        "ttsProviderId": a.ttsProviderId,
                        "ttsVoice": a.ttsVoice,
                        "defaultTemplate": a.defaultTemplate,
                        "dailyTarget": a.dailyTarget,
                        "timeSlots": a.timeSlots,
                        "enabled": bool(a.enabled),
                    }
                    for a in accs
                ],
            }

        if toolName == "merchflow_list_clips":
            productId = str(args["productId"])
            clips = listBucketClips(db, productId)
            byBucket: dict[str, int] = {}
            for c in clips:
                byBucket[c.bucketType] = byBucket.get(c.bucketType, 0) + 1
            return {
                "productId": productId,
                "totalClips": len(clips),
                "bucketCounts": byBucket,
                "clips": [
                    {
                        "id": c.id,
                        "bucketType": c.bucketType,
                        "assetType": c.assetType,
                        "fileName": c.fileName,
                        "durationSec": c.durationSec,
                        "resolution": c.resolution,
                        "usedCount": c.usedCount,
                    }
                    for c in clips
                ],
            }

        if toolName == "merchflow_auto_split_video":
            productId = str(args["productId"])
            videoPath = Path(str(args["videoPath"])).expanduser()
            if not videoPath.exists() or not videoPath.is_file():
                raise ValueError(f"视频文件不存在: {videoPath}")
            maxClips = int(args.get("maxClips", 6))
            clips = autoSplitLongVideoToBuckets(
                db=db,
                productId=productId,
                originalFilename=videoPath.name,
                videoBytes=videoPath.read_bytes(),
                maxClips=maxClips,
            )
            return {
                "productId": productId,
                "createdCount": len(clips),
                "clips": [
                    {"id": c.id, "bucketType": c.bucketType, "fileName": c.fileName, "durationSec": c.durationSec}
                    for c in clips
                ],
            }

        if toolName == "merchflow_generate_matrix":
            productId = args.get("productId")
            if not productId:
                topProd = listProducts(db)
                if not topProd:
                    raise ValueError("商品池为空")
                productId = topProd[0].id

            accountIds = args.get("accountIds")
            if not accountIds:
                accs = [a for a in listAccounts(db) if a.enabled] or listAccounts(db)
                if not accs:
                    raise ValueError("账号矩阵为空")
                accountIds = [accs[0].id]

            req = MatrixBatchGenerateRequest(
                productId=str(productId),
                accountIds=[str(aid) for aid in accountIds],
                countPerAccount=min(5, max(1, int(args.get("countPerAccount", 1)))),
                templateOverride=args.get("templateOverride", "accountDefault"),
                fastPreview=bool(args.get("fastPreview", True)),
            )
            variants = await generateMatrixVariants(db, req, waitForCompletion=True)
            return {
                "generatedCount": len(variants),
                "variants": [
                    {
                        "id": v.id,
                        "trackingCode": v.trackingCode,
                        "title": v.title,
                        "renderStatus": v.renderStatus,
                        "harnessStatus": v.harnessStatus,
                        "harnessScore": v.harnessScore,
                        "repairAttempts": v.repairAttempts,
                        "videoUrl": v.videoUrl,
                        "durationMs": v.durationMs,
                    }
                    for v in variants
                ],
            }

        if toolName == "merchflow_verify_variant":
            variantId = str(args["variantId"])
            threshold = float(args.get("passScoreThreshold", 80.0))
            return await runHarnessVerifyOnly(db, variantId, passScoreThreshold=threshold)

        if toolName == "merchflow_repair_variant":
            variantId = str(args["variantId"])
            fb = str(args.get("humanFeedback", ""))
            runRow = await runHarnessClosedLoop(
                db=db,
                variantId=variantId,
                maxRepairRounds=int(args.get("maxRepairRounds", 2)),
                passScoreThreshold=float(args.get("passScoreThreshold", 80.0)),
                fastPreview=bool(args.get("fastPreview", True)),
                triggerSource="mcpDirected" if fb.strip() else "mcpAgent",
                humanFeedback=fb,
            )
            return {
                "harnessRunId": runRow.id,
                "videoVariantId": runRow.videoVariantId,
                "finalStatus": runRow.finalStatus,
                "initialScore": runRow.initialScore,
                "finalScore": runRow.finalScore,
                "attemptCount": runRow.attemptCount,
                "repaired": bool(runRow.repaired),
                "totalDurationMs": runRow.totalDurationMs,
                "summary": runRow.summary,
                "trace": runRow.trace,
            }

        if toolName == "merchflow_review_variant":
            variantId = str(args["variantId"])
            row = reviewVideoVariant(
                db,
                variantId,
                VideoReviewRequest(
                    reviewStatus=args["reviewStatus"],
                    reviewNote=str(args.get("reviewNote", "")),
                ),
            )
            if not row:
                raise ValueError(f"视频不存在: {variantId}")
            return {
                "id": row.id,
                "trackingCode": row.trackingCode,
                "reviewStatus": row.reviewStatus,
                "reviewNote": row.reviewNote,
            }

        if toolName == "merchflow_schedule_and_export":
            slots = autoFillScheduleSlots(db, ScheduleAutoFillRequest(days=int(args.get("days", 7))))
            exportRes = None
            if bool(args.get("exportBundles", True)):
                exportRes = exportScheduleBundles(db, publishDate=args.get("publishDate")).model_dump()
            return {
                "scheduledCount": len(slots),
                "slots": [
                    {
                        "id": s.id,
                        "accountId": s.accountId,
                        "videoVariantId": s.videoVariantId,
                        "publishDate": s.publishDate,
                        "timeSlot": s.timeSlot,
                    }
                    for s in slots
                ],
                "export": exportRes,
            }

        if toolName == "merchflow_run_eval":
            rawCands = args.get("candidates") or []
            parsedCands = [
                EvalCandidateSpec(
                    label=str(c["label"]),
                    llmProviderId=str(c.get("llmProviderId", "local")),
                    llmModel=c.get("llmModel"),
                    ttsProviderId=str(c.get("ttsProviderId", "local")),
                    ttsModel=c.get("ttsModel"),
                    ttsVoice=c.get("ttsVoice"),
                    templateId=c.get("templateId", "hookTopBarV2"),
                )
                for c in rawCands
            ]
            evalReq = EvalRunRequest(
                name=str(args.get("name", "")),
                productId=args.get("productId"),
                includeRepairLoop=bool(args.get("includeRepairLoop", True)),
                candidates=parsedCands,
            )
            row = await runEvalBenchmark(db, evalReq)
            return {
                "evalRunId": row.id,
                "name": row.name,
                "productTitle": row.productTitle,
                "winnerLabel": row.winnerLabel,
                "candidateCount": row.candidateCount,
                "totalDurationMs": row.totalDurationMs,
                "results": row.results,
                "markdownReport": row.markdownReport,
            }

        if toolName == "merchflow_run_eval_suite":
            rawCands = args.get("candidates") or []
            parsedCands = [
                EvalCandidateSpec(
                    label=str(c["label"]),
                    llmProviderId=str(c.get("llmProviderId", "local")),
                    llmModel=c.get("llmModel"),
                    ttsProviderId=str(c.get("ttsProviderId", "local")),
                    ttsModel=c.get("ttsModel"),
                    ttsVoice=c.get("ttsVoice"),
                    templateId=c.get("templateId", "hookTopBarV2"),
                )
                for c in rawCands
            ]
            suiteReq = EvalSuiteRequest(
                name=str(args.get("name", "")),
                productIds=[str(x) for x in (args.get("productIds") or [])],
                maxProducts=int(args.get("maxProducts", 3)),
                includeRepairLoop=bool(args.get("includeRepairLoop", True)),
                candidates=parsedCands,
            )
            row = await runEvalSuite(db, suiteReq)
            return {
                "evalRunId": row.id,
                "name": row.name,
                "productTitle": row.productTitle,
                "winnerLabel": row.winnerLabel,
                "candidateCount": row.candidateCount,
                "totalDurationMs": row.totalDurationMs,
                "results": row.results,
                "markdownReport": row.markdownReport,
            }

        if toolName == "merchflow_breakdown_video":
            productId = str(args["productId"])
            videoPath = Path(str(args["videoPath"])).expanduser()
            if not videoPath.exists() or not videoPath.is_file():
                raise ValueError(f"视频文件不存在: {videoPath}")
            return await breakdownReferenceVideoWithAsr(
                db=db,
                productId=productId,
                originalFilename=videoPath.name,
                mediaBytes=videoPath.read_bytes(),
                fallbackTranscript=str(args.get("fallbackTranscript", "")),
                alsoSplitToBuckets=bool(args.get("alsoSplitToBuckets", True)),
            )

        if toolName == "merchflow_character_swap":
            res = await generateCharacterSwapClip(
                db=db,
                productId=str(args["productId"]),
                accountId=str(args["accountId"]),
                bucketType=str(args.get("bucketType", "hook")),
                mode=str(args.get("mode", "lipSync")),
                sourceClipId=args.get("sourceClipId"),
                narration=str(args.get("narration", "")),
                providerId=args.get("providerId"),
            )
            clip = res["clip"]
            return {
                "ok": res["ok"],
                "providerUsed": res["providerUsed"],
                "modelUsed": res["modelUsed"],
                "clipId": clip.id,
                "bucketType": clip.bucketType,
                "durationSec": clip.durationSec,
                "message": res["message"],
            }

        if toolName == "merchflow_discover_trends":
            row = await runTrendDiscovery(
                db=db,
                category=str(args.get("category", "居家百货")),
                keyword=str(args["keyword"]),
                priceMin=float(args.get("priceMin", 15.0)),
                priceMax=float(args.get("priceMax", 99.0)),
                manualCorpus=str(args.get("manualCorpus", "")),
            )
            return {
                "runId": row.id,
                "searchEngineUsed": row.searchEngineUsed,
                "sourceCount": row.sourceCount,
                "summary": row.summary,
                "candidates": row.candidates,
                "painPointStats": row.painPointStats,
                "titlePatterns": row.titlePatterns,
            }

        if toolName == "merchflow_list_custom_tools":
            from app.services.toolSettingsService import listCustomTools

            tools = listCustomTools(db, onlyEnabled=True, onlyMcpExposed=True)
            return {
                "count": len(tools),
                "tools": [
                    {
                        "id": t.id,
                        "toolKey": t.toolKey,
                        "name": t.name,
                        "category": t.category,
                        "description": t.description,
                        "method": t.method,
                        "triggerEvents": t.triggerEvents,
                    }
                    for t in tools
                ],
            }

        if toolName == "merchflow_invoke_custom_tool":
            from app.models.toolConfigSchemas import CustomToolInvokeRequest
            from app.services.toolSettingsService import invokeCustomTool

            res = await invokeCustomTool(
                db,
                str(args["toolKey"]),
                CustomToolInvokeRequest(
                    variables=dict(args.get("variables") or {}),
                    dryRun=bool(args.get("dryRun", False)),
                ),
            )
            return res.model_dump()

        raise ValueError(f"未知的 MCP 工具名: {toolName}")


def _readMcpResource(uri: str) -> dict[str, Any]:
    """读取 MCP 只读资源"""
    _ensureBootstrapDb()
    with SessionLocal() as db:
        if uri == "merchflow://cockpit":
            data = {
                "cockpit": getOpsCockpitOverview(db).model_dump(),
                "harness": {
                    k: v
                    for k, v in getHarnessOverview(db, mcpToolCount=len(MCP_TOOLS)).items()
                    if k != "recentRuns"
                },
            }
            return {
                "contents": [
                    {"uri": uri, "mimeType": "application/json", "text": json.dumps(data, ensure_ascii=False, indent=2)}
                ]
            }
        if uri == "merchflow://accounts":
            accs = [
                {
                    "id": a.id,
                    "name": a.name,
                    "niche": a.niche,
                    "ttsProviderId": a.ttsProviderId,
                    "ttsVoice": a.ttsVoice,
                    "defaultTemplate": a.defaultTemplate,
                    "timeSlots": a.timeSlots,
                }
                for a in listAccounts(db)
            ]
            return {
                "contents": [
                    {"uri": uri, "mimeType": "application/json", "text": json.dumps(accs, ensure_ascii=False, indent=2)}
                ]
            }
        if uri == "merchflow://eval/latest":
            runs = listEvalBenchmarkRuns(db, limit=1)
            md = runs[0].markdownReport if runs else "# 尚无 Eval 评测记录\n请调用 `merchflow_run_eval` 工具运行多模型对比评测。"
            return {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": md}]}
        raise ValueError(f"未找到 MCP Resource: {uri}")


async def handleMcpJsonRpc(payload: dict[str, Any]) -> dict[str, Any] | None:
    """处理单条标准 JSON-RPC 2.0 MCP 消息（兼容 stdio 与 HTTP 双传输）"""
    reqId = payload.get("id")
    method = str(payload.get("method") or "")
    params = payload.get("params") or {}

    # 通知消息（无 id）无需响应
    if method.startswith("notifications/") and reqId is None:
        return None

    try:
        if method == "initialize":
            clientVersion = str(params.get("protocolVersion") or MCP_PROTOCOL_VERSION)
            return {
                "jsonrpc": "2.0",
                "id": reqId,
                "result": {
                    "protocolVersion": clientVersion,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": MCP_SERVER_NAME,
                        "version": MCP_SERVER_VERSION,
                    },
                    "instructions": (
                        "MerchFlow Commerce Video Agent Harness MCP Server。"
                        "支持选品管理、5 桶切镜、矩阵防重混剪、6 维确定性质检与失败自愈重渲、错峰排期导出及多模型 Eval 对比评测。"
                    ),
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": reqId, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": reqId, "result": {"tools": MCP_TOOLS}}

        if method == "tools/call":
            toolName = str(params.get("name") or "")
            toolArgs = params.get("arguments") or {}
            try:
                resultObj = await executeMcpTool(toolName, toolArgs)
                return {
                    "jsonrpc": "2.0",
                    "id": reqId,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(resultObj, ensure_ascii=False, indent=2),
                            }
                        ],
                        "structuredContent": resultObj,
                        "isError": False,
                    },
                }
            except Exception as toolErr:
                return {
                    "jsonrpc": "2.0",
                    "id": reqId,
                    "result": {
                        "content": [{"type": "text", "text": f"工具执行失败: {toolErr}"}],
                        "isError": True,
                    },
                }

        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": reqId, "result": {"resources": MCP_RESOURCES}}

        if method == "resources/read":
            uri = str(params.get("uri") or "")
            return {"jsonrpc": "2.0", "id": reqId, "result": _readMcpResource(uri)}

        return {
            "jsonrpc": "2.0",
            "id": reqId,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": reqId,
            "error": {"code": -32603, "message": str(exc)},
        }


def getMcpClientConfigTemplates() -> dict[str, Any]:
    """生成可直接粘贴进 Claude Code / Cursor / Antigravity 的 MCP 客户端配置"""
    backendDir = Path(__file__).resolve().parents[2]
    venvPython = backendDir / ".venv" / "bin" / "python"
    pythonCmd = str(venvPython) if venvPython.exists() else sys.executable
    return {
        "serverName": MCP_SERVER_NAME,
        "protocolVersion": MCP_PROTOCOL_VERSION,
        "httpEndpoint": "http://127.0.0.1:8000/api/harness/mcp",
        "stdioCommand": f"{pythonCmd} -m app.harness.cli mcp",
        "claudeOrCursorConfig": {
            "mcpServers": {
                "merchflow": {
                    "command": pythonCmd,
                    "args": ["-m", "app.harness.cli", "mcp"],
                    "cwd": str(backendDir),
                }
            }
        },
        "cliExamples": [
            "merchflow status --json",
            "merchflow discover --keyword '夏季降温神器' --category '居家百货'",
            "merchflow products list",
            "merchflow clips breakdown --product <id> --video ./viral.mp4",
            "merchflow generate --count 1",
            "merchflow verify <variantId>",
            "merchflow repair <variantId> --feedback '前3秒钩子弱，节奏偏慢'",
            "merchflow eval suite --max-products 3",
            "merchflow mcp",
        ],
    }


def serveStdioMcp() -> None:
    """以标准 MCP stdio 换行分隔 JSON-RPC 2.0 协议循环提供服务"""
    _ensureBootstrapDb()
    for rawLine in sys.stdin:
        line = rawLine.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            errResp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(errResp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        resp = asyncio.run(handleMcpJsonRpc(payload))
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
